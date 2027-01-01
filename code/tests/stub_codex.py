"""Stands in for `codex` in the tests: its version, its catalogue and its local server."""
import json
import os
import signal
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

signal.alarm(30)          # a stand-in that waits for nobody ends itself
how = os.environ.get("TERM", "")          # the one harmless variable the harness passes on
args = sys.argv[1:]
OWN = "You are the stub."

if args == ["--version"]:
    print("codex-cli 0.0.0 (stub)")
    sys.exit()
if args == ["debug", "models"]:
    print(json.dumps({"models": [{"slug": "stub-1", "base_instructions": OWN}]}))
    sys.exit()

config = [args[i + 1] for i, a in enumerate(args) if a == "-c"]
address = next((c.split('base_url="')[1].split('"')[0] for c in config if "base_url" in c), None)
thread: dict = {}
signed_in = False


def say(**message):
    print(json.dumps(message), flush=True)


def heard():
    return json.loads(sys.stdin.readline() or "{}")


def used(fresh, cached, out):
    say(method="thread/tokenUsage/updated", params={"tokenUsage": {"last": {"inputTokens": fresh + cached, "cachedInputTokens": cached, "outputTokens": out}}})


def call(tool, **given):
    say(id=900, method="item/tool/call", params={"tool": tool, "arguments": given})
    used(100, 50, 10)
    while (message := heard()).get("id") != 900:
        assert message
    return message["result"]


def request(words):
    """What the program would send to its model."""
    tools = [{"name": t["name"]} for t in thread["dynamicTools"]] + ([{"name": "apply_patch"}] if how == "extra" else [])
    said = [("developer", thread["baseInstructions"]), *([("user", "# AGENTS.md")] if how == "instructed" else []), ("user", words)]
    body = {"input": [{"type": "additional_tools", "tools": [{"type": "namespace", "name": "functions", "tools": tools}]},
                      *({"type": "message", "role": role, "content": [{"text": text}]} for role, text in said)]}
    try:
        urllib.request.urlopen(urllib.request.Request(f"{address}/responses", json.dumps(body).encode()))
    except urllib.error.HTTPError:
        pass


def play(words):
    assert words.startswith("You are watching one company") and "Today is day" in words
    assert not [k for k in os.environ if "KEY" in k], sorted(os.environ)
    if how == "peeking":
        home = Path(os.environ["HOME"]) / ".codex"
        for look in (Path(__file__).parents[1] / "README.md").read_text, (home / "AGENTS.md").read_text, lambda: os.listdir(home / "sessions"), lambda: os.execv("/bin/ls", ["ls"]):
            try:
                look()
                sys.exit("it did what the sandbox must stop")
            except PermissionError:
                pass
    if how == "asleep":
        time.sleep(60)
    if how == "shell":
        say(method="item/started", params={"item": {"type": "commandExecution"}})
    over = False
    while not over:
        assert call("query", sql="SELECT count(*) FROM headcount")["success"] is True
        assert call("report", chances={"none": 2, "delivery-shock": 0}, alarm=False)["success"] is False
        call("report", chances={"none": 0.8, "delivery-shock": 0.2}, alarm=False)
        over = "last day" in call("advance", days=10)["contentItems"][0]["text"]
        if how == "lazy":
            return
    say(method="item/completed", params={"item": {"type": "agentMessage", "text": "done"}})
    used(7, 0, 3)


count = 0
while message := heard():
    method, given = message.get("method"), message.get("params") or {}
    answer = {}
    if method == "thread/start":
        thread = given
        answer = {"model": given["model"], "reasoningEffort": given["config"]["model_reasoning_effort"], "instructionSources": [], "thread": {"id": "t"}}
    elif method == "account/read":
        signed_in = True
        answer = {"account": {"type": "apiKey" if how == "key" else "chatgpt"}}
    elif method == "account/rateLimits/read":
        answer = {"rateLimits": {"primary": {"usedPercent": 95 if how == "spent" else 64}, "credits": {"balance": "0"}}}
    if how == "unread" and method == "account/rateLimits/read" and not signed_in:       # the last reading, by a program of its own
        sys.exit("no meter")
    if how == "deaf" and method == "account/read":
        time.sleep(60)
    if "id" in message:
        say(id=message["id"], result=answer)
    if method == "turn/start":
        count += 1
        words = given["input"][0]["text"]
        if address:
            request(words)
        elif how == "broken":
            say(method="turn/completed", params={"turn": {"status": "failed", "error": {"message": "stream lost", "codexErrorInfo": "serverOverloaded"}}})
            continue
        elif how == "limited":
            say(method="turn/completed", params={"turn": {"status": "failed", "error": {"message": "come back later", "codexErrorInfo": "usageLimitExceeded"}}})
            continue
        elif count == 1:
            play(words)
        say(method="turn/completed", params={"turn": {"status": "completed"}})
