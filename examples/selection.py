"""Offline check. Never print the key, the base URL or the environment."""
import os

from agentkey.settings import SERVICES

service = os.environ.get("AGENTKEY_SERVICE")
if service not in SERVICES:
    raise SystemExit("Run this example through agentkey run.")
spec = SERVICES[service]
if not os.environ.get(spec.token_var) or not os.environ.get(spec.base_var):
    raise SystemExit("Incomplete selection.")
print("Ready", service, os.environ["AGENTKEY_PROTOCOL"], os.environ["AGENTKEY_MODEL"])
