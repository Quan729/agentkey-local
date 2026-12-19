"""Small, one-request client for the desktop check and explicitly authorized scripts."""
from contextlib import closing
import http.client as http
import json
import os
import ssl
from time import monotonic
from urllib.parse import urlsplit

from . import Problem
from .settings import SERVICES, Target, trust

CHECK_TEXT = "Answer only OK."
LIMIT = 2_000_000


def _payload(target, prompt, budget):
    if target.protocol == "generate":
        return {"contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {"maxOutputTokens": budget}}
    if target.protocol == "responses":
        return {"model": target.model, "input": prompt, "max_output_tokens": budget,
                "store": False, "stream": True}
    body = {"model": target.model, "messages": [{"role": "user", "content": prompt}],
            "stream": False}
    if target.service == "deepseek":
        body["thinking"] = {"type": "disabled"}
    body["max_completion_tokens" if target.service == "openai" else "max_tokens"] = budget
    return body


def _output(data):
    if data.get("error") or data.get("status") != "completed":
        raise ValueError
    return "".join(part["text"] for item in data.get("output", [])
                   for part in item.get("content", []) if part.get("type") == "output_text")


def _events(response):
    total, chunks = 0, []
    deadline = monotonic() + 45
    while total < LIMIT:
        line = response.readline(LIMIT + 1 - total)
        total += len(line)
        if not line or total > LIMIT:
            break
        if monotonic() > deadline:
            raise TimeoutError
        if not line.startswith(b"data:"):
            continue
        data = json.loads(line[5:])
        kind = data["type"]
        if kind == "response.output_text.delta":
            chunks.append(data["delta"])
        elif kind == "response.completed":
            return _output(data["response"]) or "".join(chunks)
        elif kind in {"error", "response.failed", "response.incomplete"}:
            break
    raise ValueError


def _decode(response, mode):
    if mode == "responses" and response.headers.get_content_type() == "text/event-stream":
        return _events(response)
    raw = response.read(LIMIT + 1)
    if len(raw) > LIMIT:
        raise ValueError
    result = json.loads(raw)
    if result.get("error"):
        raise ValueError
    if mode == "generate":
        return "".join(p.get("text", "") for p in result["candidates"][0]["content"]["parts"]
                       if not p.get("thought"))
    if mode == "responses":
        return _output(result)
    return result["choices"][0]["message"]["content"]


def request(target, key, prompt, budget):
    """No redirects, proxies, retries or error-body forwarding."""
    try:
        target.verify()
        dest = urlsplit(target.endpoint)
        headers = {"Content-Type": "application/json"}
        if target.protocol == "generate":
            headers["x-goog-api-key"] = key
        else:
            headers["Authorization"] = f"Bearer {key}"
        if dest.scheme == "https":
            context, actual = trust(target.ca)
            if actual != target.fingerprint:
                raise Problem("The CA file changed. Verify it before use.")
            channel = http.HTTPSConnection(dest.hostname, dest.port, timeout=30, context=context)
        else:
            channel = http.HTTPConnection(dest.hostname, dest.port, timeout=30)
        with closing(channel):
            content = json.dumps(_payload(target, prompt, budget)).encode()
            channel.request("POST", dest.path, body=content, headers=headers)
            with channel.getresponse() as reply:
                if 300 <= reply.status < 400:
                    raise Problem("Redirect blocked. Check the destination.")
                if reply.status != 200:
                    raise Problem(f"HTTP {reply.status}. Check authorization, quota and model settings.")
                answer = _decode(reply, target.protocol)
        if not isinstance(answer, str) or not answer.strip():
            raise ValueError
        return answer
    except Problem:
        raise
    except ssl.SSLError:
        raise Problem("TLS check failed. Verify the server name, certificate and clock.") from None
    except TimeoutError:
        raise Problem("Timed out. Check usage before sending again.") from None
    except (OSError, http.HTTPException):
        raise Problem("Connection failed or closed. Check the destination.") from None
    except Exception:
        raise Problem("Invalid or incomplete response for this protocol.") from None


def complete(prompt: str, *, max_tokens=256):
    """Run inside a child launched with 'agentkey run'. Returns untrusted model text."""
    env = os.environ
    try:
        service = env["AGENTKEY_SERVICE"]
        spec = SERVICES[service]
        target = Target(service, env["AGENTKEY_PROTOCOL"], env[spec.base_var], env["AGENTKEY_MODEL"],
                        env.get("AGENTKEY_CA_FILE", ""), env.get("AGENTKEY_CA_SHA256", ""))
        key = env[spec.token_var]
    except KeyError:
        raise Problem("Missing selection. Launch the program with agentkey run.") from None
    return request(target, key, prompt, max_tokens)
