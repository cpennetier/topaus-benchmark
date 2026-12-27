"""Companies drawn beside this program, by a lab made by hand for the tests."""
import json
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from topaus_bench import populations
from topaus_bench.design import Release, families
from topaus_bench.populations import Populations
from topaus_bench.source import EngineFamilies

RELEASES = Path(__file__).parents[1] / "releases"
LAB = '''
import statistics          # it imports the standard `numbers`, a name this package has too

class Kind:
    def __init__(self, data):
        self.digest = data["digest"]
        self.mode = data["mode"]

    def draw(self, seed):
        recipe = {"founding": {"units": 1 + seed % 3}, "seed": seed}
        return seed % 2, {"recipe": recipe, "laws": ["selling", "ai", "costs"], "aiSwitch": {"mode": self.mode}}

population = Kind
'''


@pytest.fixture
def lab(tmp_path):
    (tmp_path / "lab" / "regions").mkdir(parents=True)
    (tmp_path / "lab" / "regions" / "deliver.py").write_text(LAB)
    folder = tmp_path / "lab" / "results" / "regions"
    folder.mkdir(parents=True)
    for kind, mode in (("small", "spend"), ("works", "colleague")):
        (folder / f"{kind}.json").write_text(json.dumps({"digest": f"d-{kind}", "mode": mode, "sample": [{"seed": "7"}]}))
    return tmp_path


def test_a_company_is_drawn_once_with_its_own_settings(lab):
    with Populations({"small": "d-small"}, lab, Path(sys.executable)) as drawn:
        company = drawn.company("small", 2**64 - 1)
        assert company.recipe["seed"] == 2**64 - 1 and company is drawn.company("small", 2**64 - 1)
        assert (company.laws, company.anchor, drawn.units("small", 4)) == (("selling", "costs"), 1, 2)
        # The engine is asked for the drawn settings, under the company's own number.
        asked = []

        class Asked:
            def json(self, method, path, body):
                asked.append(body)
                return {}
        source = EngineFamilies(Asked(), drawn)
        source._open("small", 5, 90, None)
        assert asked == [{"recipe": {"founding": {"units": 3}, "seed": 5}, "laws": ["selling", "costs"], "draw": "5", "days": 90, "plant": None}]
        assert source.anchor("small", 5) == 1 and EngineFamilies(Asked()).anchor("small", 5) is None
    assert not list(lab.rglob("__pycache__"))                  # the checkout stays as it was


def test_another_population_a_published_seed_and_a_working_ai_are_refused(lab):
    with pytest.raises(ValueError, match="other populations"), Populations({"small": "d-older"}, lab, Path(sys.executable)):
        pass
    with Populations({"small": "d-small", "works": "d-works"}, lab, Path(sys.executable)) as drawn:
        with pytest.raises(ValueError, match="works"):
            drawn.company("works", 1)
        with pytest.raises(RuntimeError, match="drew no company"):
            drawn.company("small", 7)


def test_populations_need_the_lab(monkeypatch, lab):
    monkeypatch.delenv("TOPAUS_LAB_PYTHON", raising=False)
    with populations.companies(object(), None, None) as plain:
        assert plain.drawn is None
    with pytest.raises(RuntimeError, match="TOPAUS_LAB_PYTHON"), populations.companies(object(), {"small": "d-small"}, lab):
        pass
    monkeypatch.setenv("TOPAUS_LAB_PYTHON", sys.executable)
    with populations.companies(object(), {"small": "d-small"}, lab) as source:
        assert source.drawn.units("small", 1) == 2


def test_the_calibrated_survey_reads_the_units_of_each_company():
    release = Release.read(RELEASES / "calibrated-survey.json")
    assert set(release.recipes.values()) == {None} and set(release.populations) == set(release.recipes)
    assert release.possible("series-a-product@1") == ("delivery-shock", "service-shock")
    assert len(release.possible("series-b-product@1")) == 7 and len(release.possible("mature-product@1")) == 9
    with pytest.raises(ValueError, match="their own number"):
        next(families(release, "development", b"k"))
    found = list(families(release, "development", b"k", lambda recipe, draw: 1 + draw % 3))
    assert all(f.units == 1 + f.draw % 3 and (f.plant.unit is None or f.plant.unit < f.units) for f in found)
    assert {f.units for f in found} == {1, 2, 3}
    for wrong in ({"populations": None}, {"recipes": {**release.recipes, "series-a-product@1": 1}}, {"populations": {"series-a-product@1": "x"}}):
        with pytest.raises(ValueError, match="either every recipe"):
            replace(release, **wrong)
