import json
from pathlib import Path

import pandas as pd
import pytest

from menu.metrics import (classify, contribution_margin, food_cost_pct, food_cost_per_portion, price_change_impact,
                          removal_impact)


def test_food_cost_per_portion_uses_that_months_cost():
    recipes = pd.DataFrame({"item_id": ["A", "A"], "ingredient": ["beef", "bread"], "qty_per_portion": [0.2, 1.0]})
    costs = pd.DataFrame({"month_start": pd.to_datetime(["2025-01-01", "2025-01-01", "2025-02-01", "2025-02-01"]),
                          "ingredient": ["beef", "bread", "beef", "bread"], "unit_cost": [10.0, 0.5, 12.0, 0.5]})
    fc = food_cost_per_portion(recipes, costs).set_index("month_start").food_cost
    assert fc.iloc[0] == pytest.approx(2.5) and fc.iloc[1] == pytest.approx(2.9)


def test_food_cost_pct_and_cm():
    assert food_cost_pct(3.0, 10.0) == pytest.approx(0.30)
    assert contribution_margin(1000.0, 300.0) == 700.0


def _menu():
    # 4 items, equal share would be 25%, so the popularity line is 17.5%
    return pd.DataFrame({"g": "x", "item": ["star", "plow", "puzzle", "dog"],
                         "units": [400, 400, 100, 100], "cm_total": [4000.0, 2000.0, 1500.0, 300.0]})


def test_classification_quadrants():
    c = classify(_menu(), ["g"]).set_index("item")
    assert c.popularity_threshold.iloc[0] == pytest.approx(0.175)
    # weighted average CM = 7800 / 1000 = 7.8
    assert c.cm_threshold.iloc[0] == pytest.approx(7.8)
    assert c.menu_class.to_dict() == {"star": "Star", "plow": "Plowhorse", "puzzle": "Puzzle", "dog": "Dog"}


def test_classification_is_within_each_group():
    two = pd.concat([_menu(), _menu().assign(g="y", units=[100, 100, 400, 400])])
    c = classify(two, ["g"]).set_index(["g", "item"])
    assert c.loc[("x", "star"), "menu_class"] == "Star"
    assert c.loc[("y", "star"), "menu_class"] != "Star"
    assert c.groupby("g").mix_share.sum().tolist() == pytest.approx([1.0, 1.0])


def test_price_change_impact():
    # inelastic demand: a price rise always adds margin
    assert price_change_impact(1000, 10, 4, 0.10, -0.5) > 0
    # zero change, zero impact
    assert price_change_impact(1000, 10, 4, 0.0, -1.5) == pytest.approx(0)
    # very elastic demand on a fat margin: the lost units cost more than the higher price brings in
    assert price_change_impact(1000, 10, 1, 0.10, -3.0) < 0
    # the same elasticity on a thin margin still pays: each lost unit was barely profitable
    assert price_change_impact(1000, 10, 9, 0.10, -3.0) > 0
    # exact value: units 1000*(1.1^-1) = 909.09; (11 - 4) * 909.09 - 6000 = 363.6
    assert price_change_impact(1000, 10, 4, 0.10, -1.0) == pytest.approx(363.636, abs=0.01)


def test_removal_impact():
    assert removal_impact(100, 2.0, 0.5, 6.0) == pytest.approx(100)
    assert removal_impact(100, 5.0, 0.5, 6.0) == pytest.approx(-200)


MARTS = Path(__file__).resolve().parents[1] / "data" / "marts"
RAW = Path(__file__).resolve().parents[1] / "data" / "raw"
needs = pytest.mark.skipif(not (MARTS / "summary.json").exists(), reason="run make marts first")


@needs
def test_elasticity_estimates_are_plausible():
    # one price move per item gives noisy item-level estimates, so the checks are on sign, width and the
    # category averages the action list relies on
    el = pd.read_parquet(MARTS / "elasticity_estimates.parquet")
    assert len(el) == 20
    assert (el.elasticity < 0).mean() >= 0.9
    assert (el.ci_high - el.ci_low).median() < 1.0
    cat = el.groupby("category").elasticity.mean()
    assert cat["Mains"] == pytest.approx(-1.12, abs=0.05)
    assert cat["Desserts"] < cat["Mains"] < cat["Sides"]


@needs
def test_combo_cannibalisation_estimate():
    s = json.loads((MARTS / "summary.json").read_text())["combo"]
    assert s["estimated_cannibalised_share"] == pytest.approx(0.598, abs=0.01)
    assert s["net_cm_impact"] > 0


@needs
def test_lunch_promo_uplift_and_loss():
    s = json.loads((MARTS / "summary.json").read_text())["lunch_promo"]
    assert s["weekday_volume_uplift_pct"] == pytest.approx(0.052, abs=0.005)
    assert s["net_margin_impact"] < 0


@needs
def test_beef_dishes_lose_margin_after_the_cost_rise():
    fc = pd.read_parquet(MARTS / "food_cost_monthly.parquet")
    items = pd.read_parquet(MARTS / "dim_item.parquet")
    beef = fc[fc.item_id.isin(items[items.main_ingredient == "beef"].item_id)]
    before = beef[beef.month_start < "2025-07-01"].food_cost_unit.mean()
    after = beef[beef.month_start >= "2025-07-01"].food_cost_unit.mean()
    assert after / before - 1 > 0.10


@needs
def test_fact_reconciles_to_raw_pos():
    fact = pd.read_parquet(MARTS / "fact_sales_daily.parquet")
    pos = pd.read_parquet(RAW / "pos_item_sales.parquet")
    combos = pd.read_parquet(RAW / "pos_combo_sales.parquet")
    combo_price = pd.read_parquet(RAW / "combos.parquet").combo_price.iat[0]
    assert fact.standalone_units.sum() == pos.qty.sum()
    assert fact.net_sales.sum() == pytest.approx(pos.gross_sales.sum() - pos.discount_amount.sum()
                                                 + combos.combo_qty.sum() * combo_price, rel=1e-9)
