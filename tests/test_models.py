import copy
import json
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import build_models as b  # noqa: E402
from engine import DRIVERS, simulate  # noqa: E402


@pytest.fixture
def models():
    return json.loads((ROOT / "site" / "data" / "models.json").read_text(encoding="utf-8"))


def run(models, **changes):
    shocks = dict.fromkeys(DRIVERS, 0) | changes
    return simulate(models["start"], models["npl"]["research"]["coef"], models["loans"]["coef"], shocks)


def test_published_models_match_the_data_and_code(models):
    assert models["fingerprint"] == b.fingerprint(), "run scripts/build_models.py"


def test_no_shock_changes_nothing(models):
    r = run(models)
    assert np.allclose(r["npl_pct"], models["start"]["npl_pct"])
    assert np.allclose(r["car_pct"], r["base_car_pct"])


@pytest.mark.parametrize("shock", [{"gdp": -3}, {"unemployment": 2}, {"opr": 1}])
def test_bad_news_raises_bad_loans_and_lowers_capital(models, shock):
    r = run(models, **shock)
    assert max(r["npl_pct"]) > models["start"]["npl_pct"]
    assert r["car_pct"][-1] < r["base_car_pct"][-1]


def test_bigger_shocks_do_more(models):
    small, large = (max(run(models, gdp=g)["npl_pct"]) for g in (-2, -6))
    assert large > small


def test_a_sharp_change_is_held_for_review(models):
    b.check_against_published(models, models)
    moved = copy.deepcopy(models)
    moved["npl"]["research"]["coef"]["gdp"] *= 3
    with pytest.raises(b.NeedsReview, match="NPL ratio"):
        b.check_against_published(moved, models)
    worse = copy.deepcopy(models)
    worse["backtest"]["scores"][0]["model"] *= 2
    with pytest.raises(b.NeedsReview, match="forecast error"):
        b.check_against_published(worse, models)


def test_both_settings_for_bad_loans_are_tested_on_the_past(models):
    test = models["backtest"]
    assert all("research" in s for s in test["scores"] if s["variable"] == "npl")
    assert len(test["one_year"]["npl_research"]) == len(test["one_year"]["target"])
    worse = copy.deepcopy(models)
    worse["backtest"]["scores"][0]["research"] *= 2
    with pytest.raises(b.NeedsReview, match="research"):
        b.check_against_published(worse, models)


def test_quick_fit_recovers_known_effects():
    import pandas as pd
    rng = np.random.default_rng(1)
    x = pd.DataFrame(rng.normal(size=(400, 2)), columns=["a", "c"])
    x.insert(0, "y", 2 * x["a"] - x["c"] + rng.normal(scale=0.1, size=400))
    beta = b.fit_quick(x, {"a": (0, 10), "c": (0, 10)})
    assert np.allclose(beta, [2, -1], atol=0.03)


def test_the_published_site_leaves_out_bank_rakyat():
    for path in (ROOT / "site").rglob("*"):
        if path.suffix in (".html", ".js", ".mjs", ".css", ".json"):
            assert "rakyat" not in path.read_text(encoding="utf-8").lower(), path
