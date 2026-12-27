"""Stands in for Claude Code in the tests: it speaks the same stream and calls the tools it is given."""
import json
import os
import subprocess
import sys
import time

how = os.environ.get("TERM", "")          # the one harmless variable the harness passes on
args = sys.argv[1:]


def say(**event):
    print(json.dumps(event), flush=True)


if args == ["--version"]:
    print("0.0.0 (stub)")
elif "status" in args:
    print(json.dumps({"loggedIn": True, "authMethod": "claude.ai", "apiProvider": "firstParty",
                      "subscriptionType": "team" if how == "team" else "max"}))
else:
    given = {a: args[i + 1] for i, a in enumerate(args[:-1]) if a.startswith("--")}
    server = json.load(open(given["--mcp-config"]))["mcpServers"]["company"]
    link = subprocess.Popen([server["command"], *server["args"]], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    count = 0

    def ask(method, **params):
        global count
        count += 1
        link.stdin.write(json.dumps({"jsonrpc": "2.0", "id": count, "method": method, "params": params}) + "\n")
        link.stdin.flush()
        return json.loads(link.stdout.readline())["result"]

    def call(name, **given_):
        say(type="assistant", message={"id": f"m{count}", "model": given["--model"], "usage": {"input_tokens": 100, "output_tokens": 10},
                                       "content": [{"type": "text", "text": "x"}, {"type": "tool_use", "name": f"mcp__company__{name}", "input": given_}]})
        return ask("tools/call", name=name, arguments=given_)

    ask("initialize", protocolVersion="2025-06-18")
    offered = ask("tools/list")["tools"]
    asked = next(t["inputSchema"]["properties"].get("chances", {}).get("properties", {}) for t in offered if t["name"] == "report")
    nothing = dict.fromkeys(asked, 0)           # every problem of this company
    tools = [f"mcp__company__{t['name']}" for t in offered] + (["Bash"] if how == "extra" else [])
    say(type="system", subtype="ui_invalidate", event="ui.render")
    say(type="system", subtype="init", tools=tools, mcp_servers=[{"name": "company", "status": "connected"}], model=given["--model"], apiKeySource="none")
    opening = json.loads(sys.stdin.readline())["message"]["content"]
    assert opening.startswith("You are watching one company") and "Today is day" in opening and "actions" in opening and not [k for k in os.environ if "KEY" in k or "BASE_URL" in k], sorted(os.environ)
    if how == "broken":
        say(type="result", is_error=True, result="usage limit reached")
        sys.exit(1)
    if how == "asleep":
        time.sleep(60)
    over = False
    while not over:
        assert call("query", sql="SELECT count(*) FROM headcount")["isError"] is False
        call("note", text="seen")
        assert call("report", chances={**nothing, "none": 2, "delivery-shock": 0}, alarm=False)["isError"] is True
        if how == "calls" and given["--model"] == "stub-1":          # it would raise an alarm every day, and hears what the larger one says
            assert "the report that counts" in call("report", chances={"none": 0.1, "delivery-shock": 0.9}, alarm=True)["content"][0]["text"]
            assert "already" in call("report", chances={"none": 0.1, "delivery-shock": 0.9}, alarm=True)["content"][0]["text"]
        else:
            call("report", chances={**nothing, "none": 0.8, "delivery-shock": 0.2}, alarm=False)
        over = "last day" in call("advance", days=10)["content"][0]["text"]
        if how in ("pausing", "lazy"):
            say(type="result", is_error=False, result="?", usage={"input_tokens": 7, "output_tokens": 3})
            while (told := sys.stdin.readline()) and how == "lazy":
                say(type="result", is_error=False, result="?", usage={"input_tokens": 1, "output_tokens": 1})
            if not told:
                sys.exit()
    say(type="result", is_error=False, result="done", usage={"input_tokens": 7, "output_tokens": 3})
