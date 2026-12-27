"""An episode as four tools for a language model, over the Model Context Protocol.

`Tools` answers the protocol inside the harness, which holds the episode. The model's own process only
runs `pipe.py`, a pipe to the harness's socket: it holds no company, no engine address and no truth."""
from __future__ import annotations

import contextlib
import json
import socket
import threading
from collections.abc import Callable, Sequence
from typing import Any

from topaus_bench.env import NONE, TOOLS, Episode, Pace, Refused

NAME = "company"
_VERSION = "2025-06-18"


def _tool(name: str, description: str, properties: dict, required: list[str]) -> dict:
    return {"name": name, "description": description,
            "inputSchema": {"type": "object", "properties": properties, "required": required, "additionalProperties": False}}


def _asked(problems: Sequence[str], ask: str) -> tuple[dict, list[str]]:
    """What a report must hold, for one way of asking."""
    if ask != "graded":
        answers = ["yes", "no"] if ask == "whether" else [NONE, *problems]
        return {"answer": {"type": "string", "enum": answers}}, ["answer"]
    chance = {"type": "number", "minimum": 0, "maximum": 1}
    answers = [NONE, *problems]
    return {
        "chances": {"type": "object", "properties": dict.fromkeys(answers, chance), "required": answers, "additionalProperties": False,
                    "description": "how likely each answer is today; they add up to 1"},
        "alarm": {"type": "boolean", "description": "whether you would alert the management today"},
    }, ["chances", "alarm"]


def described(problems: Sequence[str], ask: str, pace: Pace = Pace()) -> list[dict]:
    """The four tools, for a release that plants these problems and one way of asking."""
    asked, needed = _asked(problems, ask)
    return [
        _tool("query", "Run one read-only SQL statement (SQLite) over the records as they stand today. Returns tab-separated rows; long "
              "results are cut, so aggregate.", {"sql": {"type": "string"}}, ["sql"]),
        _tool("note", "Replace your notebook. It stays from day to day.", {"text": {"type": "string"}}, ["text"]),
        _tool("report", "Give today's one report. It cannot be changed, and it stands until your next one.", {
            **asked,
            "where": {"description": 'team numbers, or "company"',
                      "anyOf": [{"type": "array", "items": {"type": "integer"}, "minItems": 1}, {"type": "string", "enum": ["company"]}]},
            "start_day": {"type": "integer", "minimum": 0},
            "evidence": {"type": "array", "maxItems": 20, "items": {
                "type": "object", "properties": {"table": {"type": "string"}, "rows": {"type": "array", "items": {"type": "integer"}}},
                "required": ["table", "rows"], "additionalProperties": False}},
        }, needed),
        _tool("advance", f"Let some days pass, after your report: {f'from {pace.least} to {pace.most}' if pace.least < pace.most else f'always {pace.least}'}.",
              {"days": {"type": "integer", "minimum": pace.least, "maximum": pace.most}}, ["days"]),
    ]


class Tools:
    """The protocol's answers for one episode."""

    def __init__(self, episode: Episode, over: Callable[[], None] = lambda: None) -> None:
        self._episode, self._over, self._left = episode, over, episode.budget.actions

    def offered(self) -> list[dict]:
        """The tools this episode has."""
        e = self._episode
        return [t for t in described(e.problems, e.ask, e.pace) if t["name"] in e.tools]

    def answer(self, message: dict) -> dict | None:
        """One JSON-RPC message in, its reply out; a notification has none."""
        if "id" not in message:
            return None
        reply = {"jsonrpc": "2.0", "id": message["id"]}
        method, params = message.get("method"), message.get("params") or {}
        if method == "initialize":
            return reply | {"result": {"protocolVersion": params.get("protocolVersion", _VERSION),
                                       "capabilities": {"tools": {}}, "serverInfo": {"name": NAME, "version": "2"}}}
        if method == "ping":
            return reply | {"result": {}}
        if method == "tools/list":
            return reply | {"result": {"tools": self.offered()}}
        if method == "tools/call":
            if self._left == 0:
                self._over()
                text, bad = "No action is left. The watch ends here and your last answer stands; stop.", True
            else:
                self._left = None if self._left is None else self._left - 1
                text, bad = self._call(params.get("name"), params.get("arguments") or {})
            return reply | {"result": {"content": [{"type": "text", "text": text}], "isError": bad}}
        return reply | {"error": {"code": -32601, "message": f"unknown method {method}"}}

    def _call(self, name: Any, given: dict) -> tuple[str, bool]:
        if name not in self._episode.tools:
            return f"There is no tool {name}.", True
        action = {"type": name, "report": given} if name == "report" else {**given, "type": name}
        try:
            seen, _, _, over, _ = self._episode.step(action)
        except Refused as refusal:
            return str(refusal), True
        if over:
            self._over()
            return "That was the last day. The work is finished; stop here.", False
        if name == "query":
            left = "" if seen["queries_left"] is None else f"\n[{seen['queries_left']} queries left today]"
            return seen["text"] + left, not seen["ok"]
        if name == "advance":
            return again(seen) + ("" if self._left is None else f"\n[{self._left} actions left for the whole watch]"), False
        return json.dumps(seen), False


def arrival(seen: dict) -> str:
    """What an investigator is told on the first day it looks."""
    lines = [f"Today is day {seen['day']}. The records run from day 0 to day {seen['last_closed_day']}.", ""]
    for t in seen["tables"]:
        lines.append(f"{t['table']} ({t['rows']} rows): {t['row']} {t['source']}")
        lines += [f"  {name}: {why}" for name, why in t["columns"].items()]
        lines += [f"  codes of {name}: " + "; ".join(f"{k} {v}" for k, v in codes.items()) for name, codes in t["codes"].items()]
    lines += ["", "Every table also has `row`, its row number from 0, for evidence. In a join, say whose: `t.row`.", *_notebook(seen)]
    return "\n".join(lines)


def again(seen: dict) -> str:
    """What it is told on every later day: the tables are the same, only longer."""
    rows = ", ".join(f"{t['table']} {t['rows']}" for t in seen["tables"])
    return "\n".join([f"Today is day {seen['day']}. The records run from day 0 to day {seen['last_closed_day']}.", "", f"Rows by table: {rows}.", *_notebook(seen)])


def _notebook(seen: dict) -> list[str]:
    return [] if seen["notebook"] is None else ["", "Your notebook:", seen["notebook"] or "(empty)"]


def serve(tools: Tools, listener: socket.socket) -> threading.Thread:
    """Answer one connection in the background until it closes."""
    def loop() -> None:
        connection, _ = listener.accept()
        # The harness may end the model in the middle of a reply; the episode then closes without it.
        with contextlib.suppress(OSError), connection, connection.makefile("rw", encoding="utf-8") as stream:
            for line in stream:
                if (reply := tools.answer(json.loads(line))) is not None:
                    stream.write(json.dumps(reply, ensure_ascii=False) + "\n")
                    stream.flush()

    thread = threading.Thread(target=loop, daemon=True)
    thread.start()
    return thread
