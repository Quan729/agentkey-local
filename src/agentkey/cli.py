"""Project-scoped launch without a shell or a project-controlled search for executables."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import subprocess
import sys

from . import Problem
from .library import Library, group
from .projects import identify
from .settings import SERVICES


def environment(target, token):
    keep = ("SystemRoot", "WINDIR", "SystemDrive", "ComSpec", "TEMP", "TMP", "USERPROFILE",
            "LOCALAPPDATA", "APPDATA", "PROGRAMDATA", "PATH", "PATHEXT", "PROGRAMFILES",
            "ProgramFiles(x86)", "NUMBER_OF_PROCESSORS", "PROCESSOR_ARCHITECTURE")
    child = {k: os.environ[k] for k in keep if k in os.environ}
    spec = SERVICES[target.service]
    child.update(AGENTKEY_SERVICE=target.service, AGENTKEY_MODEL=target.model,
                 AGENTKEY_PROTOCOL=target.protocol)
    if target.ca:
        child.update(AGENTKEY_CA_FILE=target.ca, AGENTKEY_CA_SHA256=target.fingerprint)
    child[spec.token_var] = token
    child[spec.base_var] = target.base
    return child


def forward(reader, writer, pattern):
    """Retain enough bytes to catch a literal token split over two reads."""
    buf = b""
    while True:
        block = reader.read1(32768)
        buf += block
        while (start := buf.find(pattern)) >= 0:
            writer.write(buf[:start] + b"<hidden>")
            buf = buf[start + len(pattern):]
        count = max(0, len(buf) - len(pattern) + 1) if block else len(buf)
        writer.write(buf[:count])
        writer.flush()
        if not block:
            return
        buf = buf[count:]


def execute(library, project, service, alias, command):
    if not command:
        raise Problem("After -- give an absolute path to a trusted executable.")
    path = Path(command[0])
    if (not path.is_absolute() or path.drive.startswith("\\") or not path.is_file()
            or path.suffix.lower() != ".exe" or path.resolve().suffix.lower() != ".exe"):
        raise Problem("Choose a trusted local executable by its full .exe path.")
    target, key = library.unlock(project, service, alias)
    with subprocess.Popen(command, executable=str(path), env=environment(target, key),
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE) as proc:
        with ThreadPoolExecutor(max_workers=2) as pool:
            streams = [(proc.stdout, sys.stdout.buffer), (proc.stderr, sys.stderr.buffer)]
            jobs = [pool.submit(forward, source, dest, key.encode("ascii")) for source, dest in streams]
            for job in jobs:
                job.result()
        return proc.wait()


class Arguments(argparse.ArgumentParser):
    def error(self, message):
        raise Problem("Invalid arguments. See agentkey --help. Never put a key on the command line.")


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    parser = Arguments(prog="agentkey", allow_abbrev=False,
                       description="Manage local credentials or launch one trusted program.")
    subs = parser.add_subparsers(dest="action", required=True)
    subs.add_parser("gui", help="Open the desktop manager")
    subs.add_parser("where", help="Check the current approved project")
    for verb, summary in (("list", "List aliases for one service"), ("run", "Launch one executable")):
        options = subs.add_parser(verb, help=summary, allow_abbrev=False)
        options.add_argument("service", choices=SERVICES)
        if verb == "run":
            options.add_argument("--alias", help="Use this saved alias instead of the default")
            options.epilog = "Append -- followed by a trusted absolute .exe path and its arguments."
    try:
        cut = args.index("--") if "--" in args else len(args)
        choice = parser.parse_args(args[:cut])
        if (choice.action == "run") != (cut < len(args)):
            parser.error("")
        if choice.action == "gui":
            from .desktop import launch
            return launch()
        shelf = Library()
        code = identify(shelf.projects)
        project = shelf.projects[code]
        if choice.action == "where":
            print(project["root"])
        elif choice.action == "list":
            section = group(project, choice.service)
            for name in sorted(section["items"]):
                print("*" if name == section["default"] else "-", name)
            if not section["items"]:
                print("No saved aliases.")
        else:
            return execute(shelf, code, choice.service, choice.alias, args[cut + 1:])
        return 0
    except KeyboardInterrupt:
        return 130
    except Problem as exc:
        print(exc, file=sys.stderr)
    except Exception:
        print("Operation failed. Check the local library and program path.", file=sys.stderr)
    return 2
