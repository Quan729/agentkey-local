"""An optional, billable request. Keep the model response out of logs."""
import sys

from agentkey import Problem
from agentkey.client import complete

if sys.argv[1:] != ["--send"]:
    raise SystemExit("Pass --send only after reviewing the destination, model and cost.")
try:
    complete("Answer only OK.", max_tokens=64)
except Problem as exc:
    raise SystemExit(str(exc)) from None
print("Received model text.")
