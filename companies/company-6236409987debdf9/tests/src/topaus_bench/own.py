"""One run of one's own as a page: one file, that opens with a double click, with no engine and no network.

The company's figures, what the model said on each day it looked and what it had asked, then, only when the visitor asks, what was true and how the
benchmark scores the run. Every sentence about the company is `replay.py`'s and `story.py`'s, and the figures are the public page's own
script and styles. This module writes only what is said of the run itself: whose it is, its prompt, its score."""
from __future__ import annotations

import base64
import hashlib
import html
import json
import re
from collections.abc import Mapping
from pathlib import Path

from topaus_bench import replay, story
from topaus_bench.replay import SITE

SHEETS = ("vendor/identity/system/fonts.css", "vendor/identity/tokens/tokens.css", "vendor/identity/system/base.css", "vendor/identity/system/type.css",
          "vendor/identity/system/components.css", "site.css")
YES = {1: "yes", 0: "no"}


def scored(reward: Mapping) -> list[list[str]]:
    """How the benchmark scores the run of one company, from the scorer's own file, as facts of the reveal."""
    if reward["planted"]:
        seen = YES[reward["reward"]] if reward["readable"] else "not counted, because the yardstick program never saw this problem"
        words = f"Named in time: {seen}. Named before it ended: {YES[reward['named_before_it_ended']]}."
    else:
        words = f"Alarmed for nothing: {YES[reward['alarm_where_nothing_changed']]}."
    out = [["How the benchmark scores it", f"{words} One company settles little: the benchmark counts these over many."]]
    if "brier" in reward:
        out.append(["Its chances", f"{reward['brier']:.3f} on the Brier score, over every day of the watch: zero is perfect. Somebody who read nothing would have {reward['brier_of_the_base_rates']:.3f}."])
    return out


def _count(number: int, one: str) -> str:
    return f"{number:,} {one}{'' if number == 1 else 's'}"


def ran(company: Mapping, last: int, agent: str | None, session: Mapping | None) -> str:
    """Who ran it, whether it stayed to the end, and what it spent, where the run says so."""
    out = [f"Run by {agent}."] if agent else []
    left = story.left(company)
    if left is not None and company["reports"]:       # of one that never answered, the replay's own first sentence says when it stopped
        where = f"It stopped on day {left}, before the watch ended on day {last}" if left < last else f"It gave no answer on the last day, day {last}"
        out.append(f"{where}; its last answer stands from then on.")
    if session and session.get("usage"):
        used = session["usage"]
        read = sum(count for kind, count in used.items() if kind != "output_tokens")
        out.append(f"It took {_count(max(1, round(session['seconds'] / 60)), 'minute')}, read {_count(read, 'token')} and wrote {_count(used['output_tokens'], 'token')}.")
    return " ".join(out)


def promised(company: Mapping) -> str:
    """What the page will play, from what the run holds."""
    first = "Press Play: the company’s figures run first, and you make your own call."
    last = "What was true, and the score, come when you ask for them."
    if not company["reports"]:
        return f"{first} {last}"
    believed = "" if story.silent(company) else "what it believed, "
    return f"{first} Then this reader’s run plays, with {believed}when it called, and what it had asked before each answer. {last}"


def _sheets() -> str:
    """The page's styles as one text, the typefaces inside it."""
    def whole(sheet: Path) -> str:
        return re.sub(r"url\('([^']+\.woff2)'\)", lambda at: f"url(data:font/woff2;base64,{base64.b64encode((sheet.parent / at[1]).read_bytes()).decode()})",
                      sheet.read_text(encoding="utf-8"))
    return "\n".join(whole(SITE / name) for name in SHEETS)


def _allowed(text: str) -> str:
    """How a page's policy names one text it may use, and no other."""
    return f"'sha256-{base64.b64encode(hashlib.sha256(text.encode()).digest()).decode()}'"


def page(recording: Mapping, side: str, reward: Mapping, prompt: Mapping, agent: str | None = None, session: Mapping | None = None) -> str:
    """The whole page. `prompt` holds its `words`, one sentence, and the `sha256` of its full text.

    What was true is in the file, as it is in the task the visitor holds; the page shows none of it before it is asked."""
    replay.check_development(recording)
    company = recording["companies"][side]
    seen, truth = replay.view(recording, side), replay.truth(recording, side)
    truth["facts"] = [*truth["facts"], *scored(reward), ["The prompt", _sentence(prompt["words"])]]
    name = f"{seen['id']}.{seen['by']}.json"
    data = {"index.json": {"own": {"id": seen["id"], "by": seen["by"]}, "figure": "Fig."}, f"seen/{name}": seen, f"revealed/{name}": truth}
    files = "\n".join(f'<script type="application/json" id="data/{html.escape(path)}">{json.dumps(replay.unbroken_words(value), ensure_ascii=False).replace("<", chr(92) + "u003c")}</script>'
                      for path, value in data.items())
    front = (SITE / "own.html").read_text(encoding="utf-8")
    stage = re.search(r'<template id="stage">.*?</template>', (SITE / "index.html").read_text(encoding="utf-8"), re.DOTALL)[0]
    style, script = _sheets(), (SITE / "site.js").read_text(encoding="utf-8")
    filled = {
        "policy": f"default-src 'none'; script-src {_allowed(script)}; style-src {_allowed(style)}; font-src data:; img-src data:; base-uri 'none'; form-action 'none'",
        "name": html.escape(replay.named(recording["investigator"])), "company": html.escape(seen["id"]),
        "prompt": html.escape(_sentence(prompt["words"])), "digest": html.escape(prompt["sha256"] or "not known"),
        "promised": html.escape(promised(company)), "ran": html.escape(ran(company, recording["release"]["horizon"], agent, session)), "undrawn": html.escape(story.silent(company) or ""),
        "style": style, "script": script, "data": files, "stage": stage,
    }
    return re.sub(r"\{\{(\w+)\}\}", lambda m: filled[m[1]], front)


def _sentence(words: str) -> str:
    """The printed line of the prompt, as a sentence of the page."""
    return f"{words[0].upper()}{words[1:]}{'' if words.endswith('.') else '.'}"
