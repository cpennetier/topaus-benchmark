"""Fresh companies are drawn by a rule: the same mix as before, in the design's order, and none that was met."""
import hashlib
import json
from collections import Counter
from pathlib import Path

import pytest

from topaus_bench.design import Release
from topaus_bench.fresh import BUILT, cell, draw, everyone, pool

ROOT = Path(__file__).parents[1]
ALL = everyone(Release.read(ROOT / "releases" / "panel.json"))
MET = json.loads((ROOT / "data" / "practice-companies.json").read_text())["companies"]
KINDS = {s[0].company: cell(s) for s in ALL}


def test_the_same_mix_and_nobody_met_before():
    fits = {s[0].company: True for s in pool(ALL, set(MET))}
    chosen = draw(ALL, set(MET), fits)
    assert len(ALL) == 150 and len(fits) == 105 and len(chosen) == len(set(chosen)) == 44 and not set(chosen) & (set(MET) | BUILT)
    assert Counter(KINDS[c] for c in chosen) == Counter(KINDS[c] for c in MET) and sum(KINDS[c][1] is None for c in chosen) == 30
    # In the design's order, and the first of each cell.
    order = [s[0].company for s in ALL]
    assert [order.index(c) for c in chosen] == sorted(order.index(c) for c in chosen)
    firsts = [c for c in order if c in fits and KINDS[c] == ("mature-product@1", None)][:6]
    assert [c for c in chosen if KINDS[c] == ("mature-product@1", None)] == firsts


def test_one_that_may_not_be_met_gives_its_place_to_the_next_and_then_to_the_kind():
    fits = {s[0].company: True for s in pool(ALL, set(MET))}
    wanted = ("mature-product@1", "market-turns-cold")
    for company in fits:
        if KINDS[company] == wanted:
            fits[company] = False
    chosen = draw(ALL, set(MET), fits)
    counts = Counter(KINDS[c] for c in chosen)
    assert len(chosen) == 44 and counts[wanted] == 0 and sum(n for (kind, problem), n in counts.items() if kind == wanted[0] and problem) == 3
    with pytest.raises(ValueError, match="no company is left"):
        draw(ALL, set(MET), {c: ok and KINDS[c][1] is not None for c, ok in fits.items()})


def test_the_companies_drawn_are_the_ones_of_the_protocol():
    text = (ROOT / "data" / "confirmation-companies.json").read_bytes()
    chosen = json.loads(text)["companies"]
    assert f"`data/confirmation-companies.json`, SHA-256 `{hashlib.sha256(text).hexdigest()}`" in (ROOT / "PROTOCOL.md").read_text()
    assert len(set(chosen)) == 44 and not set(chosen) & (set(MET) | BUILT) and set(chosen) <= KINDS.keys()
    assert Counter(KINDS[c][0] for c in chosen) == Counter(KINDS[c][0] for c in MET) and sum(KINDS[c][1] is None for c in chosen) == 30
