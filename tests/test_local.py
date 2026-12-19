"""Windows integration tests. All data live in a disposable test directory."""
import contextlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import os
from pathlib import Path
import secrets
import shutil
import ssl
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

import agentkey
from agentkey import Problem, client, projects, windows
from agentkey.cli import environment, forward
from agentkey.library import Library
from agentkey.settings import SERVICES, Target, clean_base


def token():
    return secrets.token_hex(20)


def service(code="gateway", mode="responses", base="https://gateway.example/v1", ca=""):
    return Target.make(code, mode, base, "sample-v2", ca)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        server = self.server
        server.calls.append((self.path, self.headers, body))
        server.entered.set()
        server.release.wait(3)
        self.send_response(server.status)
        if server.redirect:
            self.send_header("Location", server.redirect)
        if server.error:
            data = server.error
        elif "messages" in body:
            data = json.dumps({"choices": [{"message": {"content": "OK"}}]})
        elif "contents" in body:
            data = json.dumps({"candidates": [{"content": {"parts": [{"text": "OK"}]}}]})
        else:
            self.send_header("Content-Type", "text/event-stream")
            data = ('data: {"type":"response.output_text.delta","delta":"OK"}\n\n'
                    'data: {"type":"response.completed","response":{"status":"completed"}}\n\n')
        self.end_headers()
        self.wfile.write(data.encode())


def loopback(case):
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    case.addCleanup(server.server_close)
    server.url = f"http://127.0.0.1:{server.server_port}"
    server.calls, server.error, server.redirect, server.status = [], "", "", 200
    server.entered, server.release = threading.Event(), threading.Event()
    server.release.set()
    threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True).start()
    case.addCleanup(server.shutdown)
    case.addCleanup(server.release.set)
    return server


class Routing(unittest.TestCase):
    def test_base_validation(self):
        self.assertEqual(clean_base("https://TEAM.Example:8443/v1/"), "https://team.example:8443/v1")
        for bad in ["http://gateway.example", "https://u:p@gateway.example",
                    "https://a/../b", "https://a/%2e", "https://a?token=x", "https://a:0",
                    "https://a\\b", "https://a#x", "https://a//b", "https://a/chat/completions"]:
            with self.assertRaises(Problem):
                clean_base(bad)
        with self.assertRaises(Problem):
            service("gemini", "responses")

    def test_all_protocols_and_exact_auth(self):
        server = loopback(self)
        for code, mode, path in [
                ("openai", "responses", "/responses"), ("openai", "chat", "/chat/completions"),
                ("gateway", "responses", "/responses"), ("gateway", "chat", "/chat/completions"),
                ("deepseek", "chat", "/chat/completions"),
                ("gemini", "generate", "/v1beta/models/sample-v2:generateContent")]:
            with self.subTest(service=code, mode=mode):
                value = token()
                config = service(code, mode, server.url + "/team")
                with patch.dict(os.environ, environment(config, value), clear=True):
                    self.assertEqual(client.complete("Hello", max_tokens=40), "OK")
                route, headers, payload = server.calls[-1]
                self.assertEqual(route, "/team" + path)
                if code == "gemini":
                    self.assertTrue(headers.get_all("x-goog-api-key") == [value])
                    self.assertNotIn("Authorization", headers)
                    self.assertEqual(payload["contents"][0]["parts"][0]["text"], "Hello")
                else:
                    self.assertTrue(headers.get_all("Authorization") == ["Bearer " + value])
                    self.assertNotIn("x-goog-api-key", headers)
                    self.assertEqual(payload["model"], "sample-v2")
                    self.assertEqual("messages" in payload, mode == "chat")
                    self.assertEqual("input" in payload, mode == "responses")
                self.assertNotIn(value, route + str(payload))
        self.assertEqual(len(server.calls), 6)

    def test_redirect_denied_no_error_body_no_retry(self):
        server = loopback(self)
        other = loopback(self)
        server.redirect = other.url + "/capture"
        key = token()
        server.error = json.dumps({"error": {"message": key}})
        for state in (301, 302, 303, 307, 308, 400, 401, 429, 503, 200):
            server.status = state
            count = len(server.calls)
            with self.assertRaises(Problem) as caught:
                client.request(service(base=server.url), key, "test", 64)
            self.assertTrue(key not in str(caught.exception))
            self.assertEqual(len(server.calls), count + 1)
            self.assertFalse(other.calls)

    def test_redact_stream_boundaries(self):
        value = token().encode()
        source = unittest.mock.Mock()
        source.read1.side_effect = [b"a" + value[:3], value[3:] + value, b"b", b""]
        dest = io.BytesIO()
        forward(source, dest, value)
        self.assertTrue(dest.getvalue() == b"a<hidden><hidden>b")

    def test_no_environment_fallback(self):
        env = environment(service(), token())
        del env["GATEWAY_API_KEY"]
        env["OPENAI_API_KEY"] = token()
        with patch.dict(os.environ, env, clear=True), self.assertRaises(Problem):
            client.complete("test")


@unittest.skipUnless(sys.platform == "win32", "Windows desktop and DPAPI required")
class Windows(unittest.TestCase):
    def setUp(self):
        self.temp = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.db = self.temp / "private" / "test.db"
        self.enterContext(patch.object(windows, "database_path", return_value=self.db))
        self.folder = self.temp / "sample project"
        self.folder.mkdir()
        self.other = self.temp / "elsewhere"
        self.other.mkdir()
        self.lib = Library()
        self.id = self.lib.approve(self.folder)

    def test_encrypted_metadata_version_conflict_and_binding(self):
        key = token()
        old = Library()
        self.lib.save(self.id, service(), "hidden-label", key)
        with self.assertRaises(Problem):
            old.forget(self.id)
        data = self.db.read_bytes()
        for string in (key, "hidden-label", str(self.folder), "gateway.example"):
            self.assertTrue(string.encode() not in data)
        current = Library()
        self.assertTrue(current.unlock(self.id, "gateway", None)[1] == key)
        items = current.projects[self.id]["profiles"]["gateway"]["items"]
        items["hidden-label"]["target"]["base"] = "https://changed.example"
        with self.assertRaises(Problem):
            current.unlock(self.id, "gateway", None)
        self.lib.forget(self.id)
        self.assertEqual(Library().projects, {})
        with self.assertRaises(Problem):
            current.unlock(self.id, "gateway", None)

    def test_defaults_move_rename_delete_no_service_or_project_fallback(self):
        first, second = token(), token()
        other = self.lib.approve(self.other)
        for code, spec in SERVICES.items():
            target = service(code, spec.protocols[0])
            self.lib.save(self.id, target, "alpha", first)
            self.lib.save(self.id, target, "beta", second, primary=True)
            self.assertTrue(self.lib.unlock(self.id, code, None)[1] == second)
            self.assertTrue(self.lib.unlock(self.id, code, "alpha")[1] == first)
            self.lib.save(self.id, target, "next", "", editing="beta")
            self.assertEqual(self.lib.select(self.id, code)[0], "next")
            self.lib.delete(self.id, code, "next")
            with self.assertRaises(Problem):
                self.lib.select(self.id, code)
            with self.assertRaises(Problem):
                self.lib.select(other, code, "alpha")
        self.lib.save(self.id, service(), "exclusive", token())
        with self.assertRaises(Problem):
            self.lib.select(self.id, "openai", "exclusive")

    def test_destination_and_ca_changes_require_reentry(self):
        self.lib.save(self.id, service(), "sample", token())
        cert = self.temp / "ca.pem"
        roots = ssl.create_default_context().get_ca_certs(binary_form=True)
        cert.write_text(ssl.DER_cert_to_PEM_cert(roots[0]))
        pinned = service(ca=str(cert))
        for candidate in (service(mode="chat"), service(base="https://new.example/v1"), pinned):
            with self.assertRaises(Problem):
                self.lib.save(self.id, candidate, "sample", "", editing="sample")
        self.lib.save(self.id, pinned, "sample", token(), editing="sample")
        cert.write_text(ssl.DER_cert_to_PEM_cert(roots[1]))
        with self.assertRaises(Problem):
            self.lib.unlock(self.id, "gateway", None)
        cert.write_text("invalid")
        with self.assertRaises(Problem):
            service(ca=str(cert))

    def test_nested_repo_replaced_folder_and_revocation(self):
        sub = self.folder / "nested"
        sub.mkdir()
        with contextlib.chdir(sub):
            self.assertEqual(projects.identify(self.lib.projects), self.id)
            (sub / ".git").mkdir()
            with self.assertRaises(Problem):
                projects.identify(self.lib.projects)
        self.folder.rename(self.temp / "old")
        self.folder.mkdir()
        with contextlib.chdir(self.folder), self.assertRaises(Problem):
            projects.identify(self.lib.projects)

    @unittest.skipUnless(shutil.which("git"), "Git required for worktree fixture")
    def test_real_and_forged_worktree(self):
        tree = self.temp / "linked"
        env = dict(environment(service(), token()), GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        for args in (["init"], ["-c", "user.name=Fixture", "-c", "user.email=fixture.invalid",
                                "commit", "--allow-empty", "-m", "example"],
                     ["worktree", "add", "--detach", str(tree)]):
            subprocess.run(["git", "-C", str(self.other), *args], env=env, check=True, capture_output=True)
        code = self.lib.approve(self.other)
        with contextlib.chdir(tree):
            self.assertEqual(projects.identify(self.lib.projects), code)
        fake = self.temp / "unapproved"
        fake.mkdir()
        shutil.copyfile(tree / ".git", fake / ".git")
        with contextlib.chdir(fake), self.assertRaises(Problem):
            projects.identify(self.lib.projects)

    def cli(self, cwd, *args):
        entry = (
            "import sys,pathlib\n"
            f"sys.path.insert(0,{str(Path(agentkey.__file__).parents[1])!r})\n"
            "from agentkey import cli,windows\n"
            f"windows.database_path=lambda:pathlib.Path({str(self.db)!r})\n"
            "raise SystemExit(cli.main())")
        variables = {k: token() for spec in SERVICES.values() for k in (spec.token_var, spec.base_var)}
        variables.update(HTTPS_PROXY="http://127.0.0.1:1", GOOGLE_API_KEY=token(),
                         SSL_CERT_FILE="invalid", AGENTKEY_CA_FILE="invalid", CUSTOM_SECRET=token())
        return subprocess.run([sys.executable, "-I", "-B", "-c", entry, *args], cwd=cwd,
                              env={**os.environ, **variables}, capture_output=True, timeout=15)

    def test_real_cli_and_child_environments(self):
        program = (
            "import os,sys\n"
            "e=os.environ\n"
            "key,url=sys.argv[1:3]\n"
            "assert sys.argv[3:]==['one two','x&y'] and e[key] not in str(sys.argv)\n"
            "assert e[url]=='https://gateway.example/v1' and e['AGENTKEY_MODEL']=='sample-v2'\n"
            "assert not {'HTTPS_PROXY','GOOGLE_API_KEY','SSL_CERT_FILE','AGENTKEY_CA_FILE','CUSTOM_SECRET'} & e.keys()\n"
            "assert {k for k in e if k.endswith(('_API_KEY','_BASE_URL'))}=={key,url}\n"
            "print(e[key]);print(e[key],file=sys.stderr);sys.exit(31)"
        )
        for code, spec in SERVICES.items():
            value = token()
            self.lib.save(self.id, service(code, spec.protocols[0]), "team", value)
            report = self.cli(self.folder, "list", code)
            self.assertEqual(report.stdout.strip(), b"* team")
            result = self.cli(self.folder, "run", code, "--alias", "team", "--", sys.executable,
                              "-I", "-c", program, spec.token_var, spec.base_var, "one two", "x&y")
            self.assertEqual(result.returncode, 31)
            for stream in (result.stdout, result.stderr):
                self.assertTrue(b"<hidden>" in stream and value.encode() not in stream)
        for args in (("run", "gateway", "--", "python.exe", "-V"),
                     ("run", "gateway", "--alias", "missing", "--", sys.executable, "-V"),
                     ("run", "gateway", "--", str(self.temp / "file.cmd"))):
            self.assertEqual(self.cli(self.folder, *args).returncode, 2)
        self.assertEqual(self.cli(self.other, "run", "gateway", "--", sys.executable, "-V").returncode, 2)
        invalid = self.cli(self.folder, "list", "openai", "--secret", value)
        self.assertTrue(invalid.returncode == 2 and value.encode() not in invalid.stderr)

    def test_end_to_end_child_client(self):
        server = loopback(self)
        value = token()
        self.lib.save(self.id, service(mode="chat", base=server.url), "selected", value)
        code = (f"import sys;sys.path.insert(0,{str(Path(agentkey.__file__).parents[1])!r});"
                "from agentkey.client import complete;print(complete('demo'))")
        child = self.cli(self.folder, "run", "gateway", "--", sys.executable, "-I", "-c", code)
        self.assertTrue(child.returncode == 0 and child.stdout.strip() == b"OK")
        self.assertEqual(len(server.calls), 1)
        self.assertTrue(server.calls[0][1]["Authorization"] == "Bearer " + value)

    def test_real_desktop_controls_test_confirmation_and_late_results(self):
        import tkinter as tk
        from agentkey.desktop import Editor

        server = loopback(self)
        root = tk.Tk()
        self.addCleanup(root.destroy)
        ui = Editor(root, chinese=True)
        root.update()
        self.assertTrue(root.winfo_viewable())
        self.assertEqual(ui.project, self.id)
        ui.fields["key"].set(token())
        ui.provider.current(3)
        ui.provider.event_generate("<<ComboboxSelected>>")
        root.update()
        self.assertFalse(ui.fields["key"].get())
        self.assertTrue(ui.test.instate(["disabled"]))
        ui.fields["key"].set(token())
        ui.fields["base"].set(server.url + "/v1")
        self.assertFalse(ui.fields["key"].get())
        ui.fields["model"].set("model-a")
        key = token()
        ui.fields["key"].set(key)
        with patch.object(ui, "confirm", return_value=True):
            ui.save.invoke()
        self.assertEqual(ui.editing, "main")
        self.assertFalse(ui.fields["key"].get())
        ui.fields["protocol"].set("chat")
        with patch.object(ui, "confirm") as prompt:
            ui.test.invoke()
            prompt.assert_not_called()
        ui.fields["protocol"].set("responses")
        with patch.object(ui, "confirm", return_value=False) as prompt:
            ui.test.invoke()
            self.assertIn(server.url + "/v1/responses", prompt.call_args.args[1])
            self.assertTrue(key not in prompt.call_args.args[1])
        self.assertFalse(server.calls)

        def finish():
            limit = time.monotonic() + 5
            while ui.busy and time.monotonic() < limit:
                root.update()
                time.sleep(0.01)
            self.assertFalse(ui.busy)

        with patch.object(ui, "confirm", return_value=True):
            server.release.clear()
            ui.test.invoke()
            ui.test.invoke()
            self.assertTrue(ui.busy and server.entered.wait(2))
            root.update()
            self.assertTrue(ui.test.instate(["disabled"]))
            server.release.set()
            finish()
            self.assertIn("model-a", ui.status.cget("text"))
            self.assertEqual(len(server.calls), 1)
            server.status, server.error = 401, key
            ui.test.invoke()
            finish()
            self.assertIn("401", ui.status.cget("text"))
            self.assertTrue(key not in ui.status.cget("text"))
            ui.test.invoke()
            ui.add.invoke()
            message = ui.status.cget("text")
            finish()
            self.assertEqual(ui.status.cget("text"), message)
            ui.forget.invoke()
            self.assertFalse(Library().projects)
            with patch("tkinter.filedialog.askdirectory", return_value=str(self.folder)):
                ui.register.invoke()
            self.assertEqual(len(Library().projects), 1)
