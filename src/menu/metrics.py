"""Metric definitions for menu engineering. Each one is pinned down by tests/test_metrics.py."""

import numpy as np
import pandas as pd

POPULARITY_FACTOR = 0.70  # Kasavana & Smith: an item is popular if its mix share >= 70% of an equal share


def food_cost_per_portion(recipes: pd.DataFrame, ingredient_costs: pd.DataFrame) -> pd.DataFrame:
    """Recipe cost per item and month: sum of ingredient quantity x that month's unit cost."""
    r = recipes.merge(ingredient_costs, on="ingredient")
    r["line_cost"] = r.qty_per_portion * r.unit_cost
    return r.groupby(["item_id", "month_start"], as_index=False).line_cost.sum().rename(columns={"line_cost": "food_cost"})


def food_cost_pct(food_cost: float | pd.Series, net_price: float | pd.Series):
    """Food cost as a share of the net (after-discount) selling price."""
    return food_cost / net_price


def contribution_margin(net_sales, food_cost_total):
    """Contribution margin: net sales minus food cost (labour and overheads are not item-level here)."""
    return net_sales - food_cost_total


def classify(df: pd.DataFrame, group: list[str]) -> pd.DataFrame:
    """
    Menu engineering matrix within each group (e.g. branch x category).
    Popularity: mix share >= 0.7 / number of items in the group.
    Profitability: unit CM >= the group's sales-weighted average unit CM.
    Needs columns units and cm_total. Returns the frame with mix_share, cm_unit, thresholds and menu_class.
    """
    out = df.copy()
    g = out.groupby(group)
    out["mix_share"] = out.units / g.units.transform("sum")
    out["n_items"] = g.units.transform("size")
    out["popularity_threshold"] = POPULARITY_FACTOR / out.n_items
    out["cm_unit"] = out.cm_total / out.units
    out["cm_threshold"] = g.cm_total.transform("sum") / g.units.transform("sum")
    popular = out.mix_share >= out.popularity_threshold
    profitable = out.cm_unit >= out.cm_threshold
    out["menu_class"] = np.select([popular & profitable, popular & ~profitable, ~popular & profitable],
                                  ["Star", "Plowhorse", "Puzzle"], "Dog")
    return out


def price_change_impact(units: float, price: float, unit_cost: float, pct: float, elasticity: float) -> float:
    """Change in contribution margin from moving price by pct, with constant-elasticity demand."""
    new_units = units * (1 + pct) ** elasticity
    return new_units * (price * (1 + pct) - unit_cost) - units * (price - unit_cost)


def removal_impact(units: float, cm_unit: float, recapture_share: float, recapture_cm_unit: float) -> float:
    """Change in margin from dropping an item when a share of its buyers switch to another item on the menu."""
    return units * (recapture_share * recapture_cm_unit - cm_unit)
