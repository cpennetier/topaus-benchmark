"""The smallest agent there is: every 30 days it reads one figure and says that nothing has changed. No model, no package.

It is an example of the four tools, and a baseline: it never alarms, so it is right about every quiet company and finds nothing."""
import json
import os
import urllib.request

URL = os.environ.get("TOPAUS_COMPANY", "http://company:8000/mcp")


def ask(method: str, params: dict) -> dict:
    """One message of the Model Context Protocol, over HTTP."""
    message = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    request = urllib.request.Request(URL, json.dumps(message).encode(), {"content-type": "application/json"})
    with urllib.request.urlopen(request, timeout=120) as reply:
        return json.load(reply)["result"]


def call(tool: str, **given: object) -> str:
    result = ask("tools/call", {"name": tool, "arguments": given})
    if result["isError"]:
        raise SystemExit(f"{tool}: {result['content'][0]['text']}")
    return result["content"][0]["text"]


# The answers possible in this kind of company are in the description of `report`.
report = next(tool for tool in ask("tools/list", {})["tools"] if tool["name"] == "report")
answers = report["inputSchema"]["properties"]["chances"]["required"]
quiet = {answer: float(answer == "none") for answer in answers}

while True:
    print(call("query", sql="SELECT max(day), sum(failed), sum(done) FROM activity").splitlines()[1])
    call("report", chances=quiet, alarm=False)
    said = call("advance", days=30)
    if not said.startswith("Today is day"):
        break
print(said)
