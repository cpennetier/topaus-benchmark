"""Stands in for Claude Code in the tests of a forecast: one query, one report that is refused, and one that is not. Without tools it is the reader."""
import json
import os
import re
import subprocess
import sys

how, args = os.environ.get("TERM", ""), sys.argv[1:]


def say(**event):
    print(json.dumps(event), flush=True)


if args == ["--version"]:
    print("0.0.0 (stub)")
    sys.exit()
if "status" in args:
    print(json.dumps({"loggedIn": True, "authMethod": "claude.ai", "apiProvider": "firstParty", "subscriptionType": "max"}))
    sys.exit()
given = {a: args[i + 1] for i, a in enumerate(args[:-1]) if a.startswith("--")}
opening = None
if "--mcp-config" not in given:
    say(type="system", subtype="init", tools=["Bash"] if how == "extra" else [], mcp_servers=[], model=given["--model"], apiKeySource="none")
    opening = json.loads(sys.stdin.readline())["message"]["content"]
    asked = {q: re.findall(r"`([^`]+)`", rest) for q, rest in re.findall(r"^- `(\w+)`: .* Answers: (.*)$", opening, re.M)}
    say(type="result", is_error=how == "broken", result="Here: " + json.dumps({q: {a: 1 / len(offered) for a in offered} for q, offered in asked.items()}), usage={"input_tokens": 5, "output_tokens": 2})
    sys.exit()
server = json.load(open(given["--mcp-config"]))["mcpServers"]["company"]
link, count = subprocess.Popen([server["command"], *server["args"]], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True), 0


def ask(method, **params):
    global count
    count += 1
    link.stdin.write(json.dumps({"jsonrpc": "2.0", "id": count, "method": method, "params": params}) + "\n")
    link.stdin.flush()
    return json.loads(link.stdout.readline())["result"]


def call(name, **given_):
    say(type="assistant", message={"id": f"m{count}", "model": given["--model"], "usage": {"input_tokens": 100, "output_tokens": 10},
                                   "content": [{"type": "tool_use", "name": f"mcp__company__{name}", "input": given_}]})
    return ask("tools/call", name=name, arguments=given_)


tools = ask("tools/list")["tools"]
say(type="system", subtype="init", tools=[f"mcp__company__{t['name']}" for t in tools], mcp_servers=[{"name": "company", "status": "connected"}], model=given["--model"], apiKeySource="none")
opening = json.loads(sys.stdin.readline())["message"]["content"]
assert opening.startswith("You advise the management") and "Your notebook" not in opening and "{" not in opening.split("Today is day")[0].replace("{low", "")
assert call("query", sql="SELECT count(*) FROM headcount")["isError"] is False
if how != "silent":
    schema = next(t for t in tools if t["name"] == "report")["inputSchema"]["properties"]["forecast"]["properties"]
    flat = {o: {h: {"low": -9, "middle": -5, "high": 0} for h in of["properties"]} for o, of in schema.items()}
    assert call("report", forecast=flat, explanation="")["isError"] is True
    assert "finished" in call("report", forecast=flat, explanation="Work falls by a tenth.")["content"][0]["text"]
    say(type="result", is_error=False, result="done", usage={"input_tokens": 7, "output_tokens": 3})
else:
    say(type="result", is_error=False, result="?", usage={"input_tokens": 7, "output_tokens": 3})
    while sys.stdin.readline():
        say(type="result", is_error=False, result="?", usage={"input_tokens": 1, "output_tokens": 1})
