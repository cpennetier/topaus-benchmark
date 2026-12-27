"""A language model as investigator: Claude Code, headless, on a personal subscription.

Ported from the November harness. Its words come as the first message. The model has the episode's four tools and nothing else:

1. The command line removes every built-in tool, setting, hook, skill, plugin and memory.
2. It starts in an empty directory with no instruction file above it, and without any API key or address
   from this process's environment. It must be signed in to a personal Pro or Max plan: no paid API.
3. Its first event must list exactly the episode's tools; anything more stops it.
4. Tokens and time are capped here, the calls it may make in `mcp.py`, and the whole process group is ended at the first cap. The last
   answer then stands to the end of the watch.

Where several versions are installed, TOPAUS_CLAUDE names the command line to use. Every episode records its version."""
from __future__ import annotations

import json
import os
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any

from topaus_bench import arms, mcp
from topaus_bench.design import PROBLEMS
from topaus_bench.env import FARTHEST, Episode, Pace
from topaus_bench.env import Refused as EpisodeRefused

ROOT = Path(__file__).resolve().parents[2]
INSTRUCTIONS = ("CLAUDE.md", "CLAUDE.local.md", "AGENTS.md", ".claude")
MANAGED = (Path("/Library/Application Support/ClaudeCode"), Path("/etc/claude-code"),
           Path("/Library/Managed Preferences/com.anthropic.claudecode.plist"))


def tool_names(tools: Sequence[str]) -> tuple[str, ...]:
    """An episode's tools as the command line names them."""
    return tuple(f"mcp__{mcp.NAME}__{name}" for name in tools)


TOOL_NAMES = tool_names(mcp.TOOLS)
# Parts that newer versions of the command line always load. They bring no tool, skill or command: the first event proves it.
OWN_PLUGINS = frozenset(f"cc-plugin-{name}@builtin" for name in ("privacy", "flag-gate", "flag", "verbs"))
CONTINUE = "The watch is not over. Go on: report if you have not, then advance."
IDLE = 3        # answers in a row without a new report before the episode counts as stopped
_KEPT = {"HOME", "PATH", "USER", "LOGNAME", "SHELL", "LANG", "LC_ALL", "TMPDIR", "TERM", "CLAUDE_CONFIG_DIR"}
_COUNTS = ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens")


class Refused(RuntimeError):
    """The model would not run alone with the episode. Nothing is recorded."""


class Failed(RuntimeError):
    """The model's process failed on its own (sign-in, limits, network). Nothing is recorded; run again."""


@dataclass(frozen=True)
class Caps:
    """Per episode, for a process that has gone wrong. They stand far enough away not to end an episode that is going well; the
    limit a model is told of is `env.Budget.actions`."""

    tokens: int = 150_000_000       # what a conversation of 600 turns, one action in each, would read
    seconds: float = 3600


@dataclass(frozen=True)
class Model:
    """One investigator of `data/investigators.json`."""

    name: str
    model: str
    effort: str
    ask: str                       # one of `env.ASKS`
    command: tuple[str, ...] = ("claude",)
    calls: Model | None = None     # a larger model, asked on the days this one would raise an alarm
    arm: str | None = None         # one of `arms.EVERY`: what is changed for an experiment

    @classmethod
    def named(cls, name: str) -> Model:
        """`name~2` is a second run of `name`, to see how far a model repeats itself."""
        given = json.loads((ROOT / "data" / "investigators.json").read_text(encoding="utf-8"))[name.partition("~")[0]]
        if "arm" in given:
            return replace(cls.named(given["as"]), name=name, arm=given["arm"])
        if "watches" in given:
            return replace(cls.named(given["watches"]), name=name, calls=cls.named(given["calls"]))
        return cls(name, given["model"], given["effort"], given["ask"], (os.environ.get("TOPAUS_CLAUDE", "claude"),))


def instructions(ask: str, shares: Mapping[str, float], days: Sequence[int], arm: str | None = None, pace: Pace = Pace()) -> str:
    """The words an investigator is given, the same for every maker's command line: `prompts/watch.md`, the problems the
    release plants in this kind of company with how common each is, and the part for one way of asking."""
    said = [f"- `{name}`" + (f" (about {5 * round(20 * share)}% of the changes)" if len(shares) > 1 and (arm is None or arms.EVERY[arm].shares) else "") + f": {PROBLEMS[name].told}"
            for name, share in shares.items()]
    opening = "One kind of change is possible:" if len(said) == 1 else "These kinds of change are possible, one at a time:"
    report, judged = (ROOT / "prompts" / f"{ask}.md").read_text(encoding="utf-8").split("---\n")
    words = arms.reworded((ROOT / "prompts" / "watch.md").read_text(encoding="utf-8"), arm, pace)
    for mark, number in (("{first}", days[0]), ("{last}", days[-1]), ("{farthest}", FARTHEST), ("{actions}", pace.budget(days).actions)):
        words = words.replace(mark, str(number))
    for mark, text in (("{changes}", "\n".join([opening, "", *said])), ("{report}", report.strip()), ("{judged}", judged.strip())):
        words = words.replace(mark, text)
    return words.strip()


def environment(parent: Mapping[str, str]) -> dict[str, str]:
    """Only what a sign-in needs. A key, a proxy or a session of this process never reaches the model."""
    return {k: v for k, v in parent.items() if k in _KEPT} | {
        "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1", "CLAUDE_CODE_DISABLE_CLAUDE_MDS": "1",
        "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1", "DISABLE_AUTOUPDATER": "1",
    }


def arguments(model: Model, config: Path | None, tools: Sequence[str] = TOOL_NAMES) -> list[str]:
    """Without a `config` the model has no tool at all."""
    settings = {"disableAllHooks": True, "disableClaudeAiConnectors": True, "disableRemoteControl": True, "autoMemoryEnabled": False,
                "enabledPlugins": {"cc-plugin-agents-md@builtin": False, "cc-plugin-plugin-authoring@builtin": False}}
    return ["-p", "--model", model.model, "--effort", model.effort,
            "--input-format", "stream-json", "--output-format", "stream-json", "--verbose", "--tools", "",
            *(() if config is None else ("--allowedTools", ",".join(tools), "--mcp-config", str(config))), "--strict-mcp-config", "--setting-sources", "", "--settings", json.dumps(settings),
            "--disable-slash-commands", "--no-session-persistence", "--permission-prompts", "none", "--no-chrome"]


def init_problems(event: Mapping[str, Any], model: str, tools: Sequence[str] = TOOL_NAMES) -> list[str]:
    """What the process says it loaded beyond the episode's tools."""
    out = []
    if (event.get("type"), event.get("subtype")) != ("system", "init"):
        return [f"the first event is {event.get('type')} {event.get('subtype')}, not init"]
    if sorted(event.get("tools") or []) != sorted(tools):
        out.append(f"tools: {event.get('tools')}")
    servers = event.get("mcp_servers") or []
    if [(s.get("name"), s.get("status")) for s in servers] != ([(mcp.NAME, "connected")] if tools else []):
        out.append(f"servers: {servers}")
    out += [f"{name}: {event[name]}" for name in ("slash_commands", "skills", "memory_paths") if event.get(name)]
    if strange := [p for p in event.get("plugins") or [] if p.get("path") != "builtin" or p.get("source") not in OWN_PLUGINS]:
        out.append(f"plugins: {strange}")
    if event.get("apiKeySource") not in (None, "none"):
        out.append(f"it uses the key of {event['apiKeySource']}")
    if not str(event.get("model", "")).startswith(model):
        out.append(f"it runs {event.get('model')}, not {model}")
    return out


def admit(model: Model, env: Mapping[str, str], work: Path) -> str:
    """The version of a Claude Code that may run here; refuses anything but a personal plan."""
    managed = [str(p) for p in MANAGED if p.exists()]
    above = [str(d / n) for d in (work, *work.parents) for n in INSTRUCTIONS if (d / n).exists()]
    if managed or above:
        raise Refused(f"instructions or managed settings would reach the model: {managed + above}")

    def ask(*args: str) -> str:
        return subprocess.run([*model.command, *args], cwd=work, env=dict(env), capture_output=True, text=True, timeout=60, check=True).stdout

    version = ask("--version").strip()
    status = json.loads(ask("--setting-sources", "", "auth", "status", "--json"))
    if (not status.get("loggedIn") or status.get("authMethod") != "claude.ai" or status.get("apiProvider") != "firstParty"
            or status.get("apiKeySource") or status.get("subscriptionType") not in ("pro", "max")):
        raise Refused("Claude Code is not signed in to a personal Pro or Max plan")
    return version


class _Session:
    """Reads the model's event stream and keeps what it said and spent."""

    def __init__(self, model: str, tools: Sequence[str]) -> None:
        self.model, self.tools, self.started = model, tools, False
        self.turns: dict[str, dict] = {}
        self.compactions = 0
        self.plugins: list[str] = []
        self._counted = 0        # turns already in a finished answer's usage
        self.results: list[dict] = []

    def hear(self, event: Mapping[str, Any], at: float, visit: int) -> None:
        """One event of the stream, some seconds into the episode, on a day it looks."""
        if not self.started:
            if (event.get("type"), event.get("subtype")) == ("system", "ui_invalidate"):
                return          # a request to draw the screen again, which newer versions send first; it says nothing and loads nothing
            if problems := init_problems(event, self.model, self.tools):
                raise Refused("; ".join(problems))
            self.started, self.plugins = True, sorted(p["source"] for p in event.get("plugins") or [])
        elif event.get("type") == "system" and event.get("subtype") == "compact_boundary":
            self.compactions += 1
        elif event.get("type") == "assistant":
            message = event["message"]
            turn = self.turns.setdefault(message["id"], {"at": round(at, 1), "visit": visit, "text": "", "calls": [], "model": message.get("model"), "usage": {}})
            for block in message.get("content") or []:
                if block.get("type") == "text":
                    turn["text"] += block["text"]
                elif block.get("type") == "tool_use":
                    turn["calls"].append({"name": block["name"].rsplit("__", 1)[-1], "input": block["input"]})
            turn["usage"] = {k: (message.get("usage") or {}).get(k) or 0 for k in _COUNTS}
        elif event.get("type") == "result":
            self.results.append(dict(event))
            self._counted = len(self.turns)

    def spent(self) -> dict[str, int]:
        """Tokens so far, from the finished answers and the turns of the one still running."""
        done = [r.get("usage") or {} for r in self.results]
        running = [t["usage"] for t in list(self.turns.values())[self._counted:]]
        return {k: sum(u.get(k) or 0 for u in (*done, *running)) for k in _COUNTS}


def investigate(episode: Episode, shares: Mapping[str, float], *, model: Model, caps: Caps = Caps()) -> dict:
    """Let the model take one episode to its end. Its words say which problems can occur in this kind of company, and how
    common each is (`shares`). A model that calls a larger one is given no other words, and is told what that one said."""
    episode.ask = model.ask
    if model.arm is not None:
        episode.tools, episode.pace = arms.EVERY[model.arm].tools, arms.EVERY[model.arm].pace
    opening = f"{instructions(model.ask, shares, episode.visits, model.arm)}\n\n{mcp.arrival(episode.reset()[0])}"
    if model.calls is None:
        return _sit(episode, opening, model, caps, mcp.Tools)
    tools: list[_Calling] = []

    def calling(at: Episode, over: Callable[[], None]) -> _Calling:
        tools.append(_Calling(at, over, shares, model.calls, caps))
        return tools[0]
    session = _sit(episode, opening, model, caps, calling)
    if tools[0].failure is not None:
        raise Failed("the called model failed") from tools[0].failure
    every = [session, *tools[0].sessions]
    return {**session, "calls": tools[0].sessions, "answered_by": sorted({m for s in every for m in s["answered_by"]}),
            "usage": {k: sum(s["usage"][k] for s in every) for k in _COUNTS}, "usage_alone": session["usage"]}


CALLED = """{words}

Another, smaller model is watching this company and would raise an alarm today. You are called for today only: look, give your
report, which is the one that counts, and then `advance` by 1 to finish. Its notebook is below; it may be wrong.

{arrival}"""


class _Calling(mcp.Tools):
    """The tools of a small model that watches: a report that would raise an alarm goes to a larger model first, and that
    model's report of the same day is the one the episode keeps."""

    def __init__(self, episode: Episode, over: Callable[[], None], shares: Mapping[str, float], larger: Model, caps: Caps) -> None:
        super().__init__(episode, over)
        self._shares, self._larger, self._caps, self._until = shares, larger, caps, time.monotonic() + caps.seconds
        self.sessions: list[dict] = []
        self.failure: Exception | None = None

    def _call(self, name: Any, given: dict) -> tuple[str, bool]:
        try:
            # A second report of one day is refused by the episode; nobody is called for it.
            if name != "report" or self._episode.reported or not self._episode.read(given).alarm:
                return super()._call(name, given)
            report = self._ask()
        except EpisodeRefused as refusal:
            return str(refusal), True
        except Exception as error:      # nothing of this episode is kept, and the watching model must not go on
            self.failure = error
            self._over()
            return "The work is finished; stop here.", False
        if report is None:              # it ran out of turns or time before it reported
            return super()._call(name, given)
        text, bad = super()._call("report", report)
        return (text, bad) if bad else (f"A larger model was called today, and this is the report that counts: {json.dumps(report)}", False)

    def _ask(self) -> dict | None:
        """The larger model's report of today, from the same records and the same notebook."""
        watch, heard = self._episode, []
        once = Episode(watch.id, (watch.today,), lambda _: watch.record, watch.problems, watch.ask, watch.budget, watch.limits, heard.append)
        seen = {**once.reset()[0], "notebook": watch.notebook}
        once.notebook = watch.notebook
        opening = CALLED.format(words=instructions(watch.ask, self._shares, watch.visits), arrival=mcp.arrival(seen))
        left = replace(self._caps, seconds=max(self._until - time.monotonic(), 1.0))
        session = _sit(once, opening, self._larger, left, mcp.Tools)
        self.sessions.append({**session, "day": watch.today, "events": heard})
        return next((e["action"]["report"] for e in heard if e["action"]["type"] == "report"), None)


def ask_once(model: Model, text: str, seconds: float = 600) -> dict:
    """One question to a model that has no tool, and its answer."""
    began = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="tb-", dir="/tmp") as made:
        work = Path(made).resolve()
        env, session = environment(os.environ), _Session(model.model, ())
        version = admit(model, env, work)
        process = subprocess.Popen([*model.command, *arguments(model, None)], cwd=work, env=env, text=True, start_new_session=True,
                                   stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            said, err = process.communicate(json.dumps({"type": "user", "message": {"role": "user", "content": text}}) + "\n", timeout=seconds)
        except subprocess.TimeoutExpired:
            raise Failed(f"no answer after {seconds:g} seconds") from None
        finally:
            _end(process)
    for line in said.splitlines():
        if line.strip():
            session.hear(json.loads(line), time.monotonic() - began, 0)
    if not session.results or session.results[-1].get("is_error"):
        raise Failed(f"{session.results[-1].get('result') if session.results else 'no result'} {err[-2000:]}".strip())
    return {"text": str(session.results[-1].get("result") or ""), "model": model.model, "effort": model.effort, "claude_code": version,
            "seconds": round(time.monotonic() - began, 1), "usage": session.spent()}


def _sit(episode: Episode, opening: str, model: Model, caps: Caps, tools: Callable[[Episode, Callable[[], None]], mcp.Tools],
         go_on: str = CONTINUE) -> dict:
    """One model's process over an open episode, to its end."""
    # Sockets need a short path, and no instruction file may sit above the working directory.
    with tempfile.TemporaryDirectory(prefix="tb-", dir="/tmp") as made:
        base = Path(made).resolve()
        work = base / "empty"
        work.mkdir()
        env = environment(os.environ)
        version = admit(model, env, work)
        path = base / "s"
        config = base / "mcp.json"
        config.write_text(json.dumps({"mcpServers": {mcp.NAME: {
            "type": "stdio", "command": sys.executable, "args": ["-I", str(Path(mcp.__file__).with_name("pipe.py")), str(path)]}}}))
        with socket.socket(socket.AF_UNIX) as listener:
            listener.bind(str(path))
            listener.listen(1)
            finished = threading.Event()
            thread = mcp.serve(tools(episode, finished.set), listener)

            def hang_up() -> None:
                """Wait for the last tool call; a model that never connected leaves a caller to answer."""
                with socket.socket(socket.AF_UNIX) as caller:
                    caller.connect(str(path))
                thread.join(episode.limits.seconds + 10)
                if thread.is_alive():
                    raise Failed("a tool call did not end")

            return _run(episode, model, version, caps, work, env, arguments(model, config, tool_names(episode.tools)), opening, finished, hang_up, go_on)


def _run(episode: Episode, model: Model, version: str, caps: Caps, work: Path, env: dict[str, str],
         args: list[str], opening: str, finished: threading.Event, hang_up: Callable[[], None], go_on: str) -> dict:
    began = time.monotonic()
    session, ended = _Session(model.model, tool_names(episode.tools)), None
    idle = continues = reported = 0
    process = subprocess.Popen([*model.command, *args], cwd=work, env=env, text=True, start_new_session=True,
                               stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=(work.parent / "err").open("w"))
    clock = threading.Timer(caps.seconds, lambda: _signal(process, signal.SIGTERM))
    clock.daemon = True
    clock.start()
    try:
        _tell(process, opening)
        for line in process.stdout:
            if not line.strip():
                continue
            event = json.loads(line)
            session.hear(event, time.monotonic() - began, episode.today)
            if finished.is_set():
                process.stdin.close()     # no more to say; hear it out
                continue
            if sum(session.spent().values()) > caps.tokens:
                ended = "tokens"
            elif event.get("type") == "result":
                # It stopped talking before the last day. Say so, unless it keeps doing nothing.
                idle = idle + 1 if len(episode.reports) == reported else 0
                reported = len(episode.reports)
                if event.get("is_error") or idle >= IDLE:
                    break
                _tell(process, go_on)
                continues += 1
            if ended:
                break
    finally:
        clock.cancel()
        _end(process)
        hang_up()
    seconds = time.monotonic() - began
    if finished.is_set() and not episode.over:
        ended = "actions"
    if ended is None and not finished.is_set():
        if seconds >= caps.seconds:
            ended = "time"
        elif not session.started or not session.results or session.results[-1].get("is_error"):
            said = (work.parent / "err").read_text()[-2000:]
            raise Failed(f"{session.results[-1].get('result') if session.results else 'no result'} {said}".strip())
        else:
            ended = "stopped"
    left = 0 if episode.over else episode.abandon(ended)
    return {"investigator": model.name, "model": model.model, "answered_by": sorted({t["model"] for t in session.turns.values() if t["model"]}), "effort": model.effort, "ask": model.ask, **({} if model.arm is None else {"arm": model.arm}), "claude_code": version, "plugins": session.plugins,
            "caps": asdict(caps), "ended": ended or "finished", "days_unwatched": left, "seconds": round(seconds, 1),
            "usage": session.spent(), "compactions": session.compactions, "told_to_continue": continues, "turns": list(session.turns.values())}


def _tell(process: subprocess.Popen, text: str) -> None:
    process.stdin.write(json.dumps({"type": "user", "message": {"role": "user", "content": text}}) + "\n")
    process.stdin.flush()


def _signal(process: subprocess.Popen, number: int) -> None:
    try:
        os.killpg(process.pid, number)
    except (ProcessLookupError, PermissionError):
        pass


def _end(process: subprocess.Popen) -> None:
    """End the whole group: the model, and the pipe it started."""
    if process.poll() is None:
        _signal(process, signal.SIGTERM)
        try:
            process.wait(5)
        except subprocess.TimeoutExpired:
            pass
    _signal(process, signal.SIGKILL)
    process.wait()
