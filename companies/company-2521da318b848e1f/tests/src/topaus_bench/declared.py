"""What a language model declared, one row an episode: for a pilot too small to score.

    python -m topaus_bench.declared runs/pilot/development

Writes `declared.json` beside the run: the side it was shown, the dose, the prompt, the first alarm and its verdict."""
from __future__ import annotations

import json
import sys
from collections.abc import Mapping
from pathlib import Path

from topaus_bench.run import write_json


def verdict(side: str, problem: str, start: int, reports: list[Mapping]) -> dict:
    """The first alarm of an episode, and what it was worth."""
    first = next((r for r in reports if r["alarm"]), None)
    if side == "twin":
        said = "quiet" if first is None else "false alarm"
    elif first is None:
        said = "missed"
    elif first["visit"] <= start:
        said = "false alarm before the start"
    else:
        said = "right problem" if first["what"] == problem else "wrong problem"
    return {"first_alarm": first and first["visit"], "named": first and first["what"], "teams": first and first["teams"],
            "start_said": first and first["start_day"], "probability": first and first["probability"], "verdict": said}


def declared(run: Path) -> list[dict]:
    def read(path: Path) -> dict:
        return json.loads(path.read_text(encoding="utf-8"))

    families = {p.stem: read(p) for p in (run / "truth" / "families").glob("*.json")}
    key, out = read(run / "truth" / "key.json"), []
    for path in sorted((run / "episodes").glob("*/*.json")):
        episode = read(path)
        if (session := episode["session"]) is None:
            continue
        where = key[path.stem]
        plant, family = families[where["family"]]["plant"], families[where["family"]]["family"]
        out.append({"investigator": path.parent.name, "prompt": session.get("ask") or session["prompt"], "episode": path.stem, "side": where["side"],
                    "recipe": family["recipe"], "dose": family["dose"], "start": plant["start"] if where["side"] == "planted" else None,
                    **verdict(where["side"], plant["problem"], plant["start"], episode["reports"]),
                    "minutes": session["seconds"] / 60, "tokens": sum(session["usage"].values())})
    return out


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    write_json(folder / "declared.json", rows := declared(folder))
    print("\n".join(f"{r['investigator']} | {r['side']} | {r['dose']} | day {r['first_alarm']} | {r['named']} | {r['verdict']}" for r in rows))
