"""What an experiment changes for an investigator, one thing at a time: a tool less, facts less, a pace that is given, or words more.

Everything else stays as `prompts/watch.md` and the four tools say. An arm that no longer finds the words it replaces stops,
so the words can be edited without an arm going quietly wrong."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from topaus_bench.env import TOOLS, Pace

PACE = 30
PROMPTS = Path(__file__).resolve().parents[2] / "prompts"
BEFORE = "On each day you look:\n"        # added words stand just before this line of `prompts/watch.md`


@dataclass(frozen=True)
class Arm:
    words: tuple[tuple[str, str], ...]        # what is said instead of what
    tools: tuple[str, ...] = TOOLS
    pace: Pace = Pace()
    shares: bool = True                       # whether the words say how common each problem is
    adds: tuple[str, ...] = ()                # files of `prompts/` said beside the usual words, of which none is changed


def paced(pace: Pace) -> tuple[tuple[str, str], ...]:
    """What the words say of a pace that is not left free."""
    if pace.free:
        return ()
    if pace.least < pace.most:
        return (("You choose the days on which you look.", f"You choose the days on which you look, from {pace.least} to {pace.most} days apart."),
                ("from 1 to {farthest}.", f"from {pace.least} to {pace.most}."))
    step = "1 day" if pace.most == 1 else f"{pace.most} days"
    return (("You choose the days on which you look.", "You look every day." if pace.most == 1 else f"You look every {step}."),
            ("`advance` by as many days as you want to let pass, from 1 to {farthest}.", f"`advance` by {step}, the only step there is."),
            ("Looking often finds a change sooner and costs work: you have {actions} actions", "You have {actions} actions"))


ARMS = {
    "no-notebook": Arm(((
        "2. Keep what you will need later with `note`. The notebook is yours alone and stays from day to day;\n   each note replaces the last.",
        "2. There is no notebook. What you have read and said in this conversation is all you keep."),),
        tools=tuple(t for t in TOOLS if t != "note")),
    # The usual words tell the base rates: how many companies are quiet, how common each problem is and when one may begin.
    "no-base-rates": Arm((
        ("In about half\nof the companies you could be given, nothing of the kind ever happens.", "In some\nof the companies you could be given, nothing of the kind ever happens."),
        ("there is only one, and it begins between day 120 and day 450.", "there is only one.")), shares=False),
    "fixed-pace": Arm(paced(Pace(PACE, PACE)), pace=Pace(PACE, PACE)),
}


# Versions of the words for the experiment of 25 December 2026 (PROTOCOL.md, section 10). They are apart from `ARMS`, which `ablations.py` runs whole.
VERSIONS = {"all-three": Arm((), adds=("method", "normal", "examples"))}
# The words of the third run without the three task parameters (PROTOCOL.md, section 10, 30 December 2026): its days of beginning, its least strength and its length are left out.
WITHHELD = {"no-parameters": Arm(((
    "becomes at least one and a half times\nworse, and it stays so for about half a year. If there is one, there is only one, and it begins between day 120 and day 450.",
    "becomes\nworse. If there is one, there is only one."),))}
EVERY = ARMS | VERSIONS | WITHHELD


def reworded(words: str, arm: str | None, pace: Pace = Pace()) -> str:
    """The words of the watch, as an arm or a given pace says them."""
    added = "".join((PROMPTS / f"{name}.md").read_text(encoding="utf-8") + "\n" for name in EVERY[arm].adds) if arm else ""
    for old, new in (*(EVERY[arm].words if arm else ()), *paced(pace), *(((BEFORE, added + BEFORE),) if added else ())):
        if words.count(old) != 1:
            raise ValueError(f"{arm or pace}: the words it replaces are in the prompt {words.count(old)} times: {old}")
        words = words.replace(old, new)
    return words
