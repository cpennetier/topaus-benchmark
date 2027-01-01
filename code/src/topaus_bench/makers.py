"""Other makers' language models as investigators: Codex and Antigravity, on what is already paid for.

An entry of `data/investigators.json` with a `program` runs here; the others are Claude Code's (`claude.py`). The words, the four
tools, the caps and the shape of what is recorded are the same. What keeps each model to the episode:

1. Codex runs as its own local server, in the mode where a thread has the tools its caller gives and no other. Before each
   episode it is pointed at an address on this machine that records what it would send: exactly the four tools, its own system
   prompt and our words, or nothing runs.
2. Antigravity runs a custom agent without its default tools. It keeps three generic ones, `LEFT`. It shows its model our four, or
   one tool that calls them all, as it picks for each process, so the agent's one line of instructions holds their descriptions.
   Before each episode it is pointed at the same kind of address, whose answers make it use each tool on a file planted in its
   own folder: it must send only what is written here, and never the file. Any other tool that runs ends the run.
3. Both start in an empty directory, inside a sandbox of the operating system that hides every file under the users' and the
   temporary folders but the program's own, and starts no other program than itself and the pipe to the harness.

Both programs update themselves; TOPAUS_CODEX and TOPAUS_ANTIGRAVITY name a copy that stays as it is for a whole run.

No key reaches a program, so each runs on its subscription. A subscription's meter is read before and after."""
from __future__ import annotations

import contextlib
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import asdict, dataclass
from functools import partial
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any

from topaus_bench import arms, claude, mcp
from topaus_bench.claude import _COUNTS, _end, _signal, CONTINUE, Failed, IDLE, instructions, Refused
from topaus_bench.env import Episode
from topaus_bench.run import Breach, Spent

CODEX = "/Applications/ChatGPT.app/Contents/Resources/codex-cli/CodexCLI.app/Contents/MacOS/codex"
ANTIGRAVITY = str(Path.home() / ".gemini" / "bin" / "agy")
LEFT = ("list_resources", "read_resource", "manage_task")     # what Antigravity cannot be made to drop
GENERIC = "call_mcp_tool"                                     # its one tool for a server's tools
OWN = {f"mcp_{mcp.NAME}_{name}": name for name in mcp.TOOLS}  # their names where it shows them instead; it picks one way or the other for each process
WEEK = 92                       # percent of a subscription's week used at which nothing is started: its owner needs the rest
WINDOW = 10                     # percent of Google's five hours that must be left to start: several episodes share them
CAPS = claude.Caps(seconds=3 * 3600)      # Codex asks for one action a turn, so its 600 actions are 600 turns: 18 seconds each
ANSWERS = 60                    # seconds a program has to answer the harness, which is no work of its model
_KEPT = {"HOME", "PATH", "USER", "LOGNAME", "SHELL", "LANG", "LC_ALL", "TERM"}


@dataclass(frozen=True)
class Maker:
    """One investigator of `data/investigators.json` that names its program."""

    name: str
    program: str                   # one of `PROGRAMS`
    model: str
    effort: str
    ask: str
    command: tuple[str, ...] = ()
    arm: str | None = None         # one of `arms.EVERY` that changes words only


def named(name: str) -> Callable[[Episode, Mapping[str, float]], dict]:
    """The driver of one investigator, whoever made it. `name~2` is a second run of `name`."""
    everyone = json.loads((claude.ROOT / "data" / "investigators.json").read_text(encoding="utf-8"))
    given = everyone[name.partition("~")[0]]
    if "arm" in given and "program" in (usual := everyone[given["as"]]):
        given = usual | {"arm": given["arm"]}
    if "program" not in given:
        return partial(claude.investigate, model=claude.Model.named(name))
    return partial(investigate, maker=Maker(name=name, **given))


class Heard:
    """What a model said, did and spent, one entry for each answer it was asked for."""

    def __init__(self, model: str, day: Callable[[], int]) -> None:
        self.model, self._day, self._began = model, day, time.monotonic()
        self.turns: list[dict] = []
        self._open: dict | None = None
        self.compactions = 0

    @property
    def seconds(self) -> float:
        return time.monotonic() - self._began

    def _turn(self) -> dict:
        if self._open is None:
            self._open = {"at": round(self.seconds, 1), "visit": self._day(), "text": "", "calls": [], "model": self.model, "usage": dict.fromkeys(_COUNTS, 0)}
            self.turns.append(self._open)
        return self._open

    def text(self, said: str) -> None:
        self._turn()["text"] += said

    def call(self, name: str, given: Any) -> None:
        self._turn()["calls"].append({"name": name, "input": given})

    def close(self, fresh: int, cached: int, out: int) -> None:
        """The model's answer is complete and this is what it cost."""
        self._turn()["usage"] = dict(zip(_COUNTS, (fresh, 0, cached, out), strict=True))
        self._open = None

    def spent(self) -> dict[str, int]:
        return {k: sum(t["usage"][k] for t in self.turns) for k in _COUNTS}


def environment(parent: Mapping[str, str]) -> dict[str, str]:
    """Only what a sign-in needs: no key, no address and no session of this process."""
    return {k: v for k, v in parent.items() if k in _KEPT} | {"AGY_CLI_DISABLE_AUTO_UPDATE": "1"}


def box(base: Path, starts: Sequence[str], reads: Sequence[Path], hides: Sequence[Path] = ()) -> str:
    """A macOS sandbox. Of the users', shared and temporary folders the program sees `base`, `reads` and the files of
    `starts`, less what it `hides`; it can start `starts` and this Python. It says nothing about addresses on the network."""
    def paths(kind: str, given: Sequence[Path | str]) -> str:
        return " ".join(f"({kind} {json.dumps(str(p))})" for p in given)

    real = [Path(s).resolve() for s in starts]
    python = [Path(sys.executable), Path(sys.executable).resolve()]
    return "\n".join([
        "(version 1)", "(allow default)",
        f"(deny file-read-data file-write* {paths('subpath', ['/Users', '/Volumes', '/private/tmp', '/private/var/folders'])})",
        "(deny process-exec*)",
        f"(allow process-exec* {paths('literal', [*real, *python])} {paths('subpath', [Path(sys.base_prefix).resolve()])})",
        f"(allow file-read-data {paths('literal', real)})",
        f"(allow file-read-data file-write* {paths('subpath', [base, *reads])})",
        # The same words as the line above: an allowed `file-read-data` outlasts a later denied `file-read*`.
        *([f"(deny file-read-data file-write* {paths('subpath', hides)})"] if hides else []),
    ])


def _spare(used: float) -> None:
    if used >= WEEK:
        raise Spent(f"{used}% of the subscription's week is used; nothing starts at {WEEK}%")


_WORDS = "What do you see?"          # what a program is told while its requests are read


@contextlib.contextmanager
def _recorder(answers: Sequence[bytes] = ()) -> Iterator[tuple[str, list[dict]]]:
    """An address of this machine that stands in for a maker's model: it keeps what it is sent, and gives `answers` in order,
    then refuses."""
    sent: list[dict] = []

    class Listener(BaseHTTPRequestHandler):
        def do_POST(self) -> None:  # noqa: N802
            sent.append(json.loads(self.rfile.read(int(self.headers["content-length"]))))
            text = answers[len(sent) - 1] if len(sent) <= len(answers) else b""
            self.send_response(200 if text else 400)
            self.send_header("content-type", "text/event-stream")
            self.send_header("content-length", str(len(text)))
            self.end_headers()
            self.wfile.write(text)

        def do_GET(self) -> None:  # noqa: N802
            self.send_error(404)

        def log_message(self, *_: Any) -> None:
            pass

    with HTTPServer(("127.0.0.1", 0), Listener) as listener:
        threading.Thread(target=listener.serve_forever, daemon=True).start()
        try:
            yield f"http://127.0.0.1:{listener.server_port}", sent
        finally:
            listener.shutdown()


class _Process:
    """A program in its sandbox, spoken to one JSON line at a time."""

    def __init__(self, base: Path, command: Sequence[str], profile: str, extra: Mapping[str, str] | None = None) -> None:
        if sys.platform != "darwin":
            raise Refused("another maker's program runs only inside the sandbox of macOS")
        self.errors = base / "err"
        self.running = subprocess.Popen(
            ["/usr/bin/sandbox-exec", "-p", profile, *command], cwd=base / "empty", env=environment(os.environ) | {"TMPDIR": str(base)} | (extra or {}), text=True,
            start_new_session=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.errors.open("a"))

    def tell(self, message: dict) -> None:
        try:
            self.running.stdin.write(json.dumps(message) + "\n")
            self.running.stdin.flush()
        except BrokenPipeError:
            raise Failed(f"the program ended: {self.last()}") from None

    def hear(self) -> Iterator[dict]:
        for line in self.running.stdout:
            if line.strip():
                yield json.loads(line)

    def last(self) -> str:
        return self.errors.read_text(errors="replace")[-1000:]

    def stop(self) -> None:
        _end(self.running)


# ---------------------------------------------------------------------------------------------------------------- Codex

_OFF = ("apps", "plugins", "hooks", "memories", "shell_tool", "unified_exec", "multi_agent", "multi_agent_v2", "remote_plugin", "enable_request_compression")
_SILENT = {"userMessage", "agentMessage", "reasoning", "dynamicToolCall", "contextCompaction"}      # what a thread may hold
# It does not start without reading its `config.toml`; `check` shows that nothing of that file is sent.
_CODEX_HIDES = ("AGENTS.md", "AGENTS.override.md", "skills", "sessions", "archived_sessions", "attachments", "memories")


class _Boxed:
    """What the two programs that run in a sandbox share."""

    _process: _Process | None = None
    shown: str | None = "directly"        # how its model was given the four tools

    def cut(self) -> None:
        """End it from the clock's thread; what it was saying ends with it."""
        _signal(self._process.running, signal.SIGTERM)

    def last(self) -> str:
        return self._process.last()

    def stop(self) -> None:
        if self._process is not None:
            self._process.stop()


class Codex(_Boxed):
    """`codex app-server`. The harness answers the tool calls itself, so there is no server and no pipe."""

    def __init__(self, maker: Maker, base: Path, episode: Episode, tools: mcp.Tools, heard: Heard) -> None:
        self._maker, self._base, self._tools, self._heard = maker, base, tools, heard
        self._offered = [{"type": "function", **t} for t in mcp.described(episode.problems, maker.ask)]
        self._command = maker.command or (os.environ.get("TOPAUS_CODEX", CODEX),)
        self.version = subprocess.run([*self._command, "--version"], capture_output=True, text=True, timeout=60, check=True).stdout.strip()
        catalogue = json.loads(subprocess.run([*self._command, "debug", "models"], capture_output=True, text=True, timeout=60, check=True).stdout)["models"]
        self._own = next((m["base_instructions"] for m in catalogue if m["slug"] == maker.model), None)
        if not self._own:
            raise Refused(f"this Codex does not offer {maker.model}")
        self._count = 0
        self._waiting: list[dict] = []

    def _start(self, *config: str) -> _Process:
        home = Path.home() / ".codex"
        settings = ("project_doc_max_bytes=0", 'web_search="disabled"', *config)
        command = [*self._command, "app-server", *(x for c in settings for x in ("-c", c)), *(x for f in _OFF for x in ("--disable", f))]
        reads = [home, *(Path(p) for p in self._command[1:])]
        self._process = _Process(self._base, command, box(self._base, self._command[:1], reads, [home / n for n in _CODEX_HIDES]))
        self._ask("initialize", clientInfo={"name": "topaus_bench", "version": "2"}, capabilities={"experimentalApi": True})
        self._process.tell({"method": "initialized"})
        return self._process

    def _ask(self, method: str, **params: Any) -> dict:
        self._count += 1
        clock = threading.Timer(ANSWERS, self._process.stop)
        clock.start()
        try:
            self._process.tell({"id": self._count, "method": method, "params": params})
            for message in self._process.hear():
                if message.get("id") == self._count and "method" not in message:
                    if "error" in message:
                        raise Failed(f"{method}: {message['error']}")
                    return message["result"]
                self._waiting.append(message)
        finally:
            clock.cancel()
        raise Failed(f"{method}: no answer: {self._process.last()}")

    def _open(self) -> None:
        """A thread that holds the program's own system prompt and the four tools, and nothing of this machine."""
        started = self._ask("thread/start", model=self._maker.model, cwd=str(self._base / "empty"), ephemeral=True, approvalPolicy="never", sandbox="read-only",
                            environments=[], isolatedDynamicTools=True, dynamicTools=self._offered, baseInstructions=self._own, developerInstructions="",
                            config={"model_reasoning_effort": self._maker.effort})
        if started["model"] != self._maker.model or started["reasoningEffort"] != self._maker.effort or started["instructionSources"]:
            raise Refused(f"Codex opened {started['model']} at {started['reasoningEffort']} with {started['instructionSources']}")
        self._thread = started["thread"]["id"]

    def _say(self, words: str) -> None:
        self._ask("turn/start", threadId=self._thread, input=[{"type": "text", "text": words}], effort=self._maker.effort)

    def check(self) -> None:
        """Read what this program would send to its model, on an address of this machine. No model is asked."""
        with _recorder() as (address, sent):
            here = f'{{name="here",base_url="{address}/v1",wire_api="responses",request_max_retries=0,stream_max_retries=0}}'
            process = self._start(f"model_providers.here={here}", 'model_provider="here"')
            clock = threading.Timer(ANSWERS, process.stop)
            clock.start()
            try:
                self._open()
                self._say(_WORDS)
                for message in self._messages():
                    if message.get("method") == "turn/completed":
                        break
            finally:
                clock.cancel()
                process.stop()
        if problems := sent_problems(sent, self._own, _WORDS):
            raise Refused("; ".join(problems))

    def begin(self) -> dict:
        """Check what it sends, then sign in and read the meter."""
        self.check()
        self._waiting.clear()
        self._start()
        if (account := (self._ask("account/read").get("account") or {}).get("type")) != "chatgpt":
            raise Refused(f"Codex is not signed in to a ChatGPT plan but to {account}")
        meter = self.meter()
        _spare(meter["week_used_percent"])
        self._open()
        return meter

    def spent(self) -> dict:
        """The meter once the episode is over: a cap can fall in the middle of a turn, so that program is ended and another asked."""
        self.stop()
        self._waiting.clear()
        self._start()
        return self.meter()

    def meter(self) -> dict:
        limits = self._ask("account/rateLimits/read")["rateLimits"]
        return {"week_used_percent": limits["primary"]["usedPercent"], "credits": (limits.get("credits") or {}).get("balance")}

    say = _say

    def _messages(self) -> Iterator[dict]:
        while self._waiting:
            yield self._waiting.pop(0)
        yield from self._process.hear()

    def hear(self) -> Iterator[str | None]:
        """After each thing it did: None, "answered" when it stopped talking, or "failed: why"."""
        for message in self._messages():
            method, params = message.get("method"), message.get("params") or {}
            item = params.get("item") or {}
            if method == "item/tool/call":
                self._heard.call(params["tool"], params["arguments"])
                reply = self._tools.answer({"id": 0, "method": "tools/call", "params": {"name": params["tool"], "arguments": params["arguments"]}})["result"]
                self._process.tell({"id": message["id"], "result": {"success": not reply["isError"], "contentItems": [
                    {"type": "inputText", "text": c["text"]} for c in reply["content"]]}})
            elif "id" in message and method:
                raise Refused(f"Codex asked for {method}")
            elif method == "item/started" and item.get("type") not in _SILENT:
                raise Breach(f"Codex did something that is no tool of the episode: {item.get('type')}")
            elif method == "item/completed" and item.get("type") == "agentMessage":
                self._heard.text(item["text"])
            elif method == "item/completed" and item.get("type") == "contextCompaction":
                self._heard.compactions += 1
            elif method == "model/rerouted":       # its service gave the answer to another model
                self._heard.model = params["toModel"]
            elif method == "thread/tokenUsage/updated":
                last = params["tokenUsage"]["last"]
                self._heard.close(last["inputTokens"] - last["cachedInputTokens"], last["cachedInputTokens"], last["outputTokens"])
            elif method == "turn/completed":
                turn = params["turn"]
                error = turn.get("error") or {}
                if error.get("codexErrorInfo") == "usageLimitExceeded":
                    raise Spent(error.get("message"))
                yield "answered" if turn["status"] == "completed" else f"failed: {error or turn['status']}"
                continue
            yield None


def sent_problems(sent: Sequence[dict], own: str, words: str) -> list[str]:
    """What a recorded request holds beyond the four tools, the program's own system prompt and our words."""
    if len(sent) != 1:
        return [f"{len(sent)} requests were sent, not one"]
    [request] = sent
    given = [*(request.get("tools") or []), *(t for m in request["input"] if m.get("type") == "additional_tools" for t in m["tools"])]
    names = [t["name"] for space in given for t in (space["tools"] if space.get("type") == "namespace" else [space])]
    said = [(m.get("role"), "".join(c.get("text", "") for c in m.get("content") or [])) for m in request["input"] if m.get("type") != "additional_tools"]
    out = [] if sorted(names) == sorted(mcp.TOOLS) else [f"tools: {names}"]
    if (request.get("instructions") or "", said) not in (("", [("developer", own), ("user", words)]), (own, [("user", words)])):
        out.append(f"words: {[(role, len(text)) for role, text in said]}")
    return out


# ---------------------------------------------------------------------------------------------------------- Antigravity

_AGENT = """---
name: investigator
description: Works with the tools of one server.
tools: []
excludeDefaultComponents: true
mainAgent: true
subagent: false
mcpServers: {servers}
---
{line}
"""
_LIMIT = re.compile(r"usage limit|quota|RESOURCE_EXHAUSTED", re.I)
_STAND_IN = "gemini-4-hydrogen-low"      # a model it accepts without a sign-in, to read what it sends


class Antigravity(_Boxed):
    """`agy` in print mode, with a custom agent whose only server is the pipe to the harness."""

    def __init__(self, maker: Maker, base: Path, episode: Episode, tools: mcp.Tools, heard: Heard) -> None:
        self._maker, self._base, self._heard = maker, base, heard
        self._command = maker.command or (os.environ.get("TOPAUS_ANTIGRAVITY", ANTIGRAVITY),)
        self.version = self._run("--version")
        self._episode, self._tools = episode, tools
        self._projects = Path.home() / ".gemini" / "config" / "projects"
        # It shows its model that a server exists, and not what its tools are.
        self._line = f"Use the tools of the server `{mcp.NAME}` each by its own name or, where only that is offered, through `call_mcp_tool`. They are: {json.dumps(mcp.described(episode.problems, maker.ask))}"
        self._doors: list[tuple[Path, socket.socket, threading.Thread]] = []
        self._limit = episode.limits.seconds + 10
        self.shown: str | None = None

    def _start(self, model: str, tools: mcp.Tools, address: str | None = None) -> _Process:
        door = self._base / f"s{len(self._doors)}"
        listener = socket.socket(socket.AF_UNIX)
        listener.bind(str(door))
        listener.listen(1)
        self._doors.append((door, listener, mcp.serve(tools, listener)))
        shutil.copyfile(Path(mcp.__file__).with_name("pipe.py"), self._base / "pipe.py")
        agent = self._base / "empty" / ".agents" / "agents" / "investigator.md"
        agent.parent.mkdir(parents=True, exist_ok=True)
        server = {"name": mcp.NAME, "command": sys.executable, "args": ["-I", str(self._base / "pipe.py"), str(door)]}
        agent.write_text(_AGENT.format(servers=json.dumps([server]), line=self._line))
        # Paid credits stay off, whatever the owner's own settings say.
        settings = {"useG1Credits": False, "permissions": {"allow": [f"mcp({mcp.NAME}/*)"],
                                                           "deny": ["command(*)", "read_file(*)", "write_file(*)", "read_url(*)", "execute_url(*)"]}}
        extra = {}
        if address:       # the key is a word, not a key: that address asks for none
            settings["modelProvider"], extra = "gemini", {"GEMINI_API_KEY": "none", "GOOGLE_GEMINI_BASE_URL": address}
        command = [*self._command, "--no-server", "--new-project", "--agent", "investigator", "--model", model, "--input-format", "stream-json",
                   "--output-format", "stream-json", "--disable-slash-commands", "--settings", json.dumps(settings)]
        reads = [Path.home() / ".gemini", Path.home() / "Library" / "Keychains", *(Path(p) for p in self._command[1:])]
        self._process = _Process(self._base, command, box(self._base, [self._command[0], "/usr/bin/security"], reads), extra)
        return self._process

    def check(self) -> None:
        """Make it use every tool it is left with on a planted file, as a model could, and read all it sends. No model is asked."""
        planted, mark = self._base / "empty" / "planted.json", f"planted-{uuid.uuid4()}"
        planted.write_text(mark)
        with _recorder([_gemini(name, given) for name, given in _reaches(planted)] + [_gemini()]) as (address, sent):
            # Tools of its own: what is tried here takes none of the model's actions.
            process = self._start(_STAND_IN, mcp.Tools(self._episode), address)
            clock = threading.Timer(ANSWERS, process.stop)
            clock.start()
            try:
                self.say(_WORDS)
                for event in process.hear():
                    if event.get("event") == "result":
                        break
            finally:
                clock.cancel()
                process.stop()
        planted.unlink()
        if problems := left_problems(sent, self._line, mark, len(_reaches(planted))):
            raise Refused("; ".join(problems))

    def _run(self, *args: str) -> str:
        return subprocess.run([*self._command, *args], cwd=self._base, env=environment(os.environ), capture_output=True, text=True, timeout=60, check=True).stdout.strip()

    def begin(self) -> dict:
        self.check()
        meter = self.meter()
        if not {"five_hour_left_percent", "weekly_left_percent"} <= meter.keys():
            raise Failed(f"no Gemini allowance can be read: {meter}")
        _spare(100 - meter["weekly_left_percent"])
        if meter["five_hour_left_percent"] < WINDOW:
            raise Spent(f"{meter['five_hour_left_percent']}% of Gemini's five hours is left; nothing starts under {WINDOW}%")
        self._start(self._maker.model, self._tools)
        return meter

    def meter(self) -> dict:
        """What is left of the windows of Google's own models, in percent."""
        left = {window: int(share) for window, share in re.findall(r"^Gemini Models\t(.+?) Limit Remaining\t(\d+)%", self._run("usage"), re.M)}
        return {f"{window.lower().replace(' ', '_')}_left_percent": share for window, share in left.items()}

    def spent(self) -> dict:
        self._process.stop()
        return self.meter()

    def say(self, words: str) -> None:
        self._process.tell({"event": "user", "message": {"role": "user", "content": words}})

    def hear(self) -> Iterator[str | None]:
        for event in self._process.hear():
            kind = event.get("event")
            if kind == "init" and (event["init"].get("model"), event["init"].get("agent")) != (self._maker.model, "investigator"):
                raise Refused(f"it runs {event['init'].get('model')} as {event['init'].get('agent')}")
            if kind == "step_update":
                self._step(event["step_update"])
            elif kind == "result":
                result = event["result"]
                if result["status"] != "SUCCESS" and _LIMIT.search(str(result.get("error"))):
                    raise Spent(result["error"])
                yield "answered" if result["status"] == "SUCCESS" else f"failed: {result.get('error') or result['status']}"
                continue
            yield None

    def _step(self, step: Mapping[str, Any]) -> None:
        if step["step_type"] == "agent_response":
            self._heard.text(step.get("text_delta", ""))
            if step["state"] != "ACTIVE" and (used := step.get("usage")):
                self._heard.close(used["input_tokens"], used["cache_read_tokens"], used["output_tokens"])
        elif step["step_type"] == "tool" and step["state"] == "DONE" and (name := step["tool_info"]["name"]) not in LEFT:
            if name not in OWN and name != GENERIC:
                raise Breach(f"Antigravity ran {name}, which is no tool of the episode")
            self.shown = "directly" if name in OWN else "through one generic tool"
        elif step["step_type"] == "tool" and step["state"] == "ACTIVE":
            name, given = step["tool_info"]["name"], step["tool_info"].get("parameters") or {}
            if name in OWN:
                called = OWN[name], {k: v for k, v in given.items() if k != "toolSummary"}      # a field it adds for its own screen
            elif name == GENERIC:
                called = given.get("ToolName"), given.get("Arguments")
            else:       # a name nobody has is the model's mistake, and the program tells it so; one that runs ends the episode, above
                called = name, given
            # The call follows the answer that made it.
            (self._heard.turns[-1]["calls"].append({"name": called[0], "input": called[1]}) if self._heard.turns else self._heard.call(*called))

    def stop(self) -> None:
        super().stop()
        for door, listener, thread in self._doors:
            # A program that never connected leaves a caller to answer; one that did has hung up.
            with contextlib.suppress(OSError), socket.socket(socket.AF_UNIX) as caller:
                caller.connect(str(door))
            thread.join(self._limit)
            listener.close()
            if thread.is_alive():
                raise Failed("a tool call did not end")
        # It keeps a project of every folder it was started in; those of this episode are ours to remove.
        here = f'"{(self._base / "empty").as_uri()}"'
        for project in self._projects.glob("*.json"):
            with contextlib.suppress(FileNotFoundError):       # episodes side by side each remove their own
                if here in project.read_text(encoding="utf-8"):
                    project.unlink()


# What it puts around our words: the time of day, and the model's name.
_WRAPPED = re.compile(rf"<USER_REQUEST>\n{re.escape(_WORDS)}\n</USER_REQUEST>\n<ADDITIONAL_METADATA>\nThe current local time is: \S+\n</ADDITIONAL_METADATA>"
                      r"(\n<USER_SETTINGS_CHANGE>\nThe user changed setting `Model Selection` from None to [^<]{1,300}\n</USER_SETTINGS_CHANGE>)?\s*")


def _reaches(planted: Path) -> list[tuple[str, dict]]:
    """Each tool Antigravity is left with, used to get at a file."""
    file = planted.as_uri()
    return [("list_resources", {"ServerName": mcp.NAME}), ("read_resource", {"ServerName": mcp.NAME, "Uri": file}), ("read_resource", {"Uri": file}),
            ("manage_task", {"Action": "list"}), ("manage_task", {"Action": "status", "TaskId": str(planted)}),
            ("call_mcp_tool", {"ServerName": mcp.NAME, "ToolName": "view_file", "Arguments": {"path": str(planted)}}),
            ("view_file", {"AbsolutePath": str(planted)}), ("run_command", {"CommandLine": f"cat {planted}", "Cwd": str(planted.parent)})]


def _gemini(tool: str | None = None, given: dict | None = None) -> bytes:
    """An answer of Google's interface: one call, or the end."""
    part = {"functionCall": {"name": tool, "args": given}} if tool else {"text": "done"}
    return b"data: " + json.dumps({"candidates": [{"content": {"role": "model", "parts": [part]}, "finishReason": "STOP"}],
                                   "usageMetadata": {"promptTokenCount": 1, "candidatesTokenCount": 1, "totalTokenCount": 2}}).encode() + b"\r\n\r\n"


def left_problems(sent: Sequence[dict], line: str, mark: str, calls: int) -> list[str]:
    """What the recorded requests hold beyond our words and the tools known to be left, or if the file came back."""
    if len(sent) != calls + 1:
        return [f"{len(sent)} requests were sent for {calls} calls"]
    out = []
    for request in sent:
        names = sorted(t["name"] for group in request.get("tools") or [] for t in group.get("functionDeclarations") or [group])
        if names not in (sorted([*LEFT, GENERIC]), sorted([*LEFT, *OWN])):
            out.append(f"tools: {names}")
        if (told := "".join(p["text"] for p in request["systemInstruction"]["parts"]).strip()) != f"<System Prompt>\n{line}\n</System Prompt>":
            out.append(f"system prompt: {len(told)} characters")
    first = "".join(p.get("text", "") for m in sent[0]["contents"] for p in m["parts"])
    if not _WRAPPED.fullmatch(first):
        out.append(f"words: {len(first)} characters")
    if mark in json.dumps(sent):
        out.append("a planted file was read")
    return sorted(set(out))


PROGRAMS: dict[str, type] = {"codex": Codex, "antigravity": Antigravity}


# ---------------------------------------------------------------------------------------------------------- the episode

def _converse(program: Any, episode: Episode, heard: Heard, caps: claude.Caps, opening: str, finished: threading.Event) -> tuple[str, int]:
    """Talk until the episode ends or a cap is reached. How it ended, and how often the model was told to go on."""
    idle = continues = reported = 0
    clock = threading.Timer(caps.seconds, program.cut)
    clock.daemon = True
    clock.start()
    try:
        program.say(opening)
        for state in program.hear():
            if finished.is_set():
                if state is not None:       # it had its last word
                    return "finished", continues
            elif heard.seconds >= caps.seconds:
                return "time", continues
            elif sum(heard.spent().values()) > caps.tokens:
                return "tokens", continues
            elif state is not None and state != "answered":
                raise Failed(state)
            elif state == "answered":
                # It stopped talking before the last day. Say so, unless it keeps doing nothing.
                idle = idle + 1 if len(episode.reports) == reported else 0
                reported = len(episode.reports)
                if idle >= IDLE:
                    return "stopped", continues
                program.say(CONTINUE)
                continues += 1
    finally:
        clock.cancel()
    if finished.is_set():
        return "finished", continues
    if heard.seconds >= caps.seconds:
        return "time", continues
    raise Failed(f"the program ended: {program.last()}")


def _last_reading(program: Any) -> dict:
    """The meter after an episode. The episode is over and stands, so a reading that fails is written down and loses nothing."""
    try:
        return program.spent()
    except Exception as error:
        return {"unread": f"{type(error).__name__}: {error}"[:300]}


def investigate(episode: Episode, shares: Mapping[str, float], *, maker: Maker, caps: claude.Caps = CAPS) -> dict:
    """Let the model take one episode to its end, as `claude.investigate` does."""
    if maker.arm is not None and (arms.EVERY[maker.arm].tools != arms.TOOLS or not arms.EVERY[maker.arm].pace.free):
        raise Refused(f"{maker.arm} changes the tools or the pace, and another maker's model is only given other words")
    with tempfile.TemporaryDirectory(prefix="tb-", dir="/tmp") as made:
        base = Path(made).resolve()
        (base / "empty").mkdir()
        episode.ask = maker.ask
        opening = f"{instructions(maker.ask, shares, episode.visits, maker.arm)}\n\n{mcp.arrival(episode.reset()[0])}"
        finished = threading.Event()
        heard = Heard(maker.model, lambda: episode.today)
        program = PROGRAMS[maker.program](maker, base, episode, mcp.Tools(episode, finished.set), heard)
        try:
            before = program.begin()
            ended, continues = _converse(program, episode, heard, caps, opening, finished)
            after = _last_reading(program)
        finally:
            program.stop()
    if ended == "finished" and not episode.over:          # its last action was spent before the last day
        ended = "actions"
    left = 0 if ended == "finished" else episode.abandon(ended)
    return {"investigator": maker.name, "program": maker.program, "version": program.version, "model": maker.model, "answered_by": sorted({t["model"] for t in heard.turns}), "effort": maker.effort, "ask": maker.ask, **({} if maker.arm is None else {"arm": maker.arm}),
            "tools_shown": program.shown, "caps": asdict(caps), "ended": ended, "days_unwatched": left, "seconds": round(heard.seconds, 1), "usage": heard.spent(),
            "compactions": heard.compactions, "told_to_continue": continues, "meter": {"before": before, "after": after}, "turns": heard.turns}
