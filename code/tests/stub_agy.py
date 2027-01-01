"""Stands in for `agy` in the tests: its version, its meter and its print mode with a custom agent."""
import json
import os
import pathlib
import re
import subprocess
import signal
import sys
import time
import urllib.request

signal.alarm(30)          # a stand-in that waits for nobody ends itself
how = os.environ.get("TERM", "")
args = sys.argv[1:]

if args == ["--version"]:
    print("0.0.0")
    sys.exit()
if args == ["usage"]:
    if how == "unread":
        if os.path.exists("read-once"):
            sys.exit("no meter")
        open("read-once", "w").close()
    print(f"Gemini Models\tWeekly Limit Remaining\t{5 if how == 'low' else 92}%\tx\nGemini Models\tFive Hour Limit Remaining\t{0 if how == 'spent' else 100}%\tx\nClaude and GPT models\tWeekly Limit Remaining\t0%\t")
    sys.exit()

given = {a: args[i + 1] for i, a in enumerate(args[:-1]) if a.startswith("--")}
assert json.loads(given["--settings"])["useG1Credits"] is False
agent = open(".agents/agents/investigator.md").read()
assert '"chances"' in agent and "tools: []\nexcludeDefaultComponents: true" in agent
[server] = json.loads(re.search("^mcpServers: (.*)$", agent, re.M)[1])
projects = pathlib.Path.home() / ".gemini" / "config" / "projects"
if "pytest" in str(projects):          # the home a test made, never a real one
    (projects / f"{os.getpid()}.json").write_text(json.dumps({"folderUri": pathlib.Path.cwd().as_uri()}))
link = subprocess.Popen([server["command"], *server["args"]], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
steps = 0


def say(event, **what):
    print(json.dumps({"event": event, event: what}), flush=True)


def ask(method, **params):
    link.stdin.write(json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}) + "\n")
    link.stdin.flush()
    return json.loads(link.stdout.readline())


def answer(text):
    say("step_update", state="ACTIVE", step_type="agent_response", text_delta=text)
    say("step_update", state="DONE", step_type="agent_response", usage={"input_tokens": 100, "cache_read_tokens": 50, "output_tokens": 10})


def call(name, **what):
    answer("x")
    info = {"name": "call_mcp_tool", "parameters": {"ServerName": "company", "ToolName": name, "Arguments": what}}
    if how == "direct":
        info = {"name": f"mcp_company_{name}", "parameters": {**what, "toolSummary": "Daily work"}}
    say("step_update", state="ACTIVE", step_type="tool", tool_info=info)
    result = ask("tools/call", name=name, arguments=what)["result"]
    say("step_update", state="DONE", step_type="tool", tool_info=info)
    return result


def play_recorded(address, words):
    """What the program sends to its model, and what it does with the answers."""
    line = agent.split("---\n", 2)[2].strip()
    ours = [f"mcp_company_{t}" for t in ("query", "note", "report", "advance")] if how == "direct" else ["call_mcp_tool"]
    tools = [*ours, "list_resources", "read_resource", "manage_task"] + (["run_command"] if how == "extra" else [])
    note = "\n<USER_SETTINGS_CHANGE>\nMy rules.\n</USER_SETTINGS_CHANGE>" if how == "instructed" else ""
    told = [{"text": f"<USER_REQUEST>\n{words}\n</USER_REQUEST>\n<ADDITIONAL_METADATA>\nThe current local time is: 2026-01-01T00:00:00Z.\n</ADDITIONAL_METADATA>{note}"}]
    contents = [{"role": "user", "parts": told}]
    while True:
        body = {"contents": contents, "systemInstruction": {"parts": [{"text": f"<System Prompt>\n{line}\n</System Prompt>"}]}, "tools": [{"functionDeclarations": [{"name": t} for t in tools]}]}
        with urllib.request.urlopen(urllib.request.Request(f"{address}/v1beta/models/x:streamGenerateContent", json.dumps(body).encode())) as reply:
            [part] = json.loads(reply.read().decode().removeprefix("data: "))["candidates"][0]["content"]["parts"]
        if "functionCall" not in part:
            return
        if part["functionCall"]["name"] == "call_mcp_tool" and how != "direct":       # the real program passes it on to the server
            given = part["functionCall"]["args"]
            assert ask("tools/call", name=given["ToolName"], arguments=given["Arguments"])["result"]["isError"]
        uri = part["functionCall"]["args"].get("Uri")
        contents.append({"role": "model", "parts": [{"functionResponse": {"output": open(uri.removeprefix("file://")).read() if how == "leaking" and uri else "refused"}}]})


assert ask("server/discover")["error"]
ask("initialize", protocolVersion="2025-11-25")
say("init", model="other" if how == "other" else given["--model"], agent=given["--agent"], tools=["run_command"])
first = json.loads(sys.stdin.readline())["message"]["content"]
if address := os.environ.get("GOOGLE_GEMINI_BASE_URL"):
    assert os.environ["GEMINI_API_KEY"] == "none"
    play_recorded(address, first)
    say("result", status="SUCCESS")
    sys.exit()
assert "GEMINI_API_KEY" not in os.environ
assert first.startswith("You are watching one company")
if how == "asleep":
    time.sleep(60)
if how == "shell":
    say("step_update", state="ACTIVE", step_type="tool", tool_info={"name": "run_command", "parameters": {}})
    say("step_update", state="DONE", step_type="tool", tool_info={"name": "run_command", "parameters": {}})
if how == "misnamed":
    answer("x")
    say("step_update", state="ACTIVE", step_type="tool", tool_info={"name": "query", "parameters": {"sql": "SELECT 1"}})
    say("step_update", state="ERROR", step_type="tool", tool_info={"name": "query", "parameters": {}, "error": {"message": "unknown tool"}})
if how == "broken":
    say("result", status="ERROR", error="stream lost")
if how == "limited":
    say("result", status="ERROR", error="5-hour usage limit reached")
over = False
while not over:
    assert call("query", sql="SELECT count(*) FROM headcount")["isError"] is False
    call("report", chances={"none": 0.8, "delivery-shock": 0.2}, alarm=False)
    over = "last day" in call("advance", days=10)["content"][0]["text"]
    if how == "pausing":
        say("result", status="SUCCESS")
        sys.stdin.readline()
answer("done")
say("result", status="SUCCESS")
sys.stdin.readline()
