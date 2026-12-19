"""Service-specific settings and validated request destinations."""
from dataclasses import dataclass
from hashlib import sha256
import ipaddress
from pathlib import Path
import re
import ssl
from urllib.parse import urlsplit

from . import Problem


@dataclass(frozen=True)
class Service:
    title: str
    protocols: tuple[str, ...]
    origin: str
    model: str
    token_var: str
    base_var: str


SERVICES = {
    "openai": Service("OpenAI", ("responses", "chat"), "https://api.openai.com/v1",
                      "gpt-4.1-mini", "OPENAI_API_KEY", "OPENAI_BASE_URL"),
    "gemini": Service("Gemini", ("generate",), "https://generativelanguage.googleapis.com",
                      "gemini-2.5-flash", "GEMINI_API_KEY", "GOOGLE_GEMINI_BASE_URL"),
    "deepseek": Service("DeepSeek", ("chat",), "https://api.deepseek.com",
                        "deepseek-flash", "DEEPSEEK_API_KEY", "DEEPSEEK_BASE_URL"),
    "gateway": Service("Compatible gateway", ("responses", "chat"), "", "",
                       "GATEWAY_API_KEY", "GATEWAY_BASE_URL"),
}


def clean_base(raw):
    invalid = Problem("Use an HTTPS base URL without credentials, query, fragment or API method.")
    text = raw.strip().removesuffix("/")
    if len(text) > 512 or not re.fullmatch(r"[!-~]+", text) or any(c in text for c in "@?#%\\"):
        raise invalid
    try:
        url = urlsplit(text)
        host = url.hostname or ""
        port = url.port
        if ":" in host:
            domain = f"[{ipaddress.IPv6Address(host)}]"
        else:
            domain = host
            for label in host.split("."):
                if not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label):
                    raise invalid
    except ValueError:
        raise invalid from None
    netloc = domain if port is None else f"{domain}:{port}"
    local = url.scheme == "http" and host in ("127.0.0.1", "::1")
    if (url.scheme != "https" and not local) or port == 0 or netloc != url.netloc.lower():
        raise invalid
    if url.path and any(piece in (".", "..") or not re.fullmatch(r"[\w.~\-]+", piece)
                        for piece in url.path.split("/")[1:]):
        raise invalid
    if url.path.endswith(("/responses", "/chat/completions", ":generateContent")):
        raise invalid
    return f"{url.scheme}://{netloc}{url.path}"


def trust(file):
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    if not file:
        context.load_default_certs()
        return context, ""
    try:
        path = Path(file)
        if (not path.is_absolute() or not re.fullmatch("[a-zA-Z]:", path.drive)
                or path.suffix.lower() not in {".crt", ".pem", ".cer"}
                or not path.is_file() or path.stat().st_size > 1024 * 1024):
            raise ValueError
        data = path.read_bytes()
        if b"PRIVATE KEY" in data:
            raise ValueError
        context.load_verify_locations(cadata=data.decode("ascii"))
        if not context.get_ca_certs():
            raise ValueError
        return context, sha256(data).hexdigest()
    except (OSError, ValueError):
        raise Problem("Choose a local PEM file containing public CA certificates only.") from None


@dataclass(frozen=True)
class Target:
    service: str
    protocol: str
    base: str
    model: str
    ca: str = ""
    fingerprint: str = ""

    @classmethod
    def make(cls, service, protocol, base, model, ca=""):
        base = clean_base(base)
        if service not in SERVICES or protocol not in SERVICES[service].protocols:
            raise Problem("Unsupported service or request protocol.")
        model = model.strip()
        pattern = r"[A-Za-z0-9][\w.-]{0,126}" if service == "gemini" else r"[A-Za-z0-9][\w./:-]{0,126}"
        if not re.fullmatch(pattern, model, re.ASCII) or model.lower().startswith(("sk-", "aiza")):
            raise Problem("Enter a model ID without spaces or credentials.")
        if ca and not base.startswith("https://"):
            raise Problem("A custom CA requires HTTPS.")
        digest = trust(ca)[1] if ca else ""
        return cls(service, protocol, base, model, ca, digest)

    def verify(self):
        if self != Target.make(self.service, self.protocol, self.base, self.model, self.ca):
            raise Problem("The address or CA changed. Verify it and save a new key.")

    @property
    def endpoint(self):
        return self.base + {
            "responses": "/responses",
            "chat": "/chat/completions",
            "generate": f"/v1beta/models/{self.model}:generateContent",
        }[self.protocol]

    def binding(self):
        # Model changes do not change the trusted server or its authentication scheme.
        return (self.service, self.protocol, self.base, self.ca, self.fingerprint)
