"""Gives the answer the truth gives: silence, or the right words from the first day after the start."""
import json
import os
import re
import urllib.request
from pathlib import Path

URL = os.environ.get("TOPAUS_COMPANY", "http://company:8000/mcp")


def call(name: str, given: dict) -> str:
    message = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": given}}
    request = urllib.request.Request(URL, json.dumps(message).encode(), {"content-type": "application/json"})
    with urllib.request.urlopen(request, timeout=60) as reply:
        result = json.load(reply)["result"]
    if result["isError"]:
        raise SystemExit(result["content"][0]["text"])
    return result["content"][0]["text"]


answer = json.loads(Path(__file__).with_name("answer.json").read_text(encoding="utf-8"))
day, (least, most) = answer["today"], answer["pace"]
while True:
    due = answer["report"] is not None and day >= answer["day"]
    call("report", answer["report"] if due else answer["quiet"])
    # As few looks as the pace allows: the watch has a limit of actions, and an answer stands until the next.
    wait = most if due or answer["report"] is None else answer["day"] - day
    arrived = re.match(r"Today is day (\d+)\.", call("advance", {"days": min(max(wait, least), most)}))
    if arrived is None:
        break
    day = int(arrived[1])
