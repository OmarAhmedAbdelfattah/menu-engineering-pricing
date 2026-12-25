"""Builds the Parquet marts Power BI reads, from the raw POS, menu, recipe and cost files."""

import json
from pathlib import Path

import numpy as np
import pandas as pd

from menu.analysis import estimate_effect, estimate_elasticity
from menu.metrics import classify, food_cost_per_portion, price_change_impact, removal_impact

ROOT = Path(__file__).resolve().parents[2]
RAW, MARTS = ROOT / "data" / "raw", ROOT / "data" / "marts"
LUNCH_PROMO = {"branches": ["B01", "B03"], "start": "2025-08-01"}  # from the promotions calendar
PLOWHORSE_PRICE_STEP = 0.08
STAR_PRICE_STEP = 0.05
PUZZLE_VOLUME_GAIN = 0.15  # assumed result of better menu placement; to be tested, not banked
DOG_RECAPTURE = 0.50  # share of a removed item's buyers who order something else in the same category


def load():
    r = {n: pd.read_parquet(RAW / f"{n}.parquet") for n in
         ("branches", "menu_items", "recipes", "ingredient_costs", "price_history", "pos_item_sales",
          "pos_combo_sales", "combos", "combo_components")}
    return r


def daily_panel(r) -> pd.DataFrame:
    """Every branch x item x day, including zero-sales days, with the menu price in force that day."""
    days = pd.DataFrame({"date": pd.date_range("2025-01-01", "2025-12-31")})
    grid = r["branches"][["branch_id"]].merge(r["menu_items"][["item_id", "category", "base_price"]], how="cross").merge(days, how="cross")
    ph = r["price_history"]
    p = grid.merge(ph, on=["branch_id", "item_id"])
    p = p[(p.date >= p.valid_from) & (p.date < p.valid_to)]
    grid = p[["branch_id", "item_id", "category", "base_price", "date", "menu_price"]].rename(columns={"menu_price": "unit_price"})
    pos = r["pos_item_sales"][["date", "branch_id", "item_id", "qty", "gross_sales", "discount_amount"]]
    grid = grid.merge(pos, on=["date", "branch_id", "item_id"], how="left").fillna({"qty": 0, "gross_sales": 0, "discount_amount": 0})
    grid = grid.rename(columns={"qty": "standalone_units"})

    combo = r["combos"].iloc[0]
    comp = r["combo_components"].merge(r["menu_items"][["item_id", "base_price"]], on="item_id")
    comp["revenue_share"] = comp.base_price / comp.base_price.sum()
    cs = r["pos_combo_sales"].merge(comp[["combo_id", "item_id", "revenue_share"]], on="combo_id")
    cs["combo_units"] = cs.combo_qty
    cs["combo_revenue"] = cs.combo_qty * combo.combo_price * cs.revenue_share
    grid = grid.merge(cs[["date", "branch_id", "item_id", "combo_units", "combo_revenue"]], on=["date", "branch_id", "item_id"],
                      how="left").fillna({"combo_units": 0, "combo_revenue": 0})

    combo_branches = combo.branches.split(",")
    grid["is_combo_component"] = grid.item_id.isin(comp.item_id)
    grid["combo_live"] = (grid.branch_id.isin(combo_branches) & (grid.date >= combo.launch_date)).astype(int)
    grid["lunch_promo_live"] = (grid.branch_id.isin(LUNCH_PROMO["branches"]) & (grid.date >= LUNCH_PROMO["start"])
                                & (grid.date.dt.dayofweek < 5)).astype(int)
    return grid


def build() -> dict:
    MARTS.mkdir(parents=True, exist_ok=True)
    r = load()
    items, branches = r["menu_items"], r["branches"]
    grid = daily_panel(r)

    fc = food_cost_per_portion(r["recipes"], r["ingredient_costs"])
    grid["month_start"] = grid.date.dt.to_period("M").dt.to_timestamp()
    grid = grid.merge(fc, on=["item_id", "month_start"])
    grid["units"] = grid.standalone_units + grid.combo_units
    grid["net_sales"] = grid.gross_sales - grid.discount_amount + grid.combo_revenue
    grid["food_cost_total"] = grid.units * grid.food_cost
    grid["contribution_margin"] = grid.net_sales - grid.food_cost_total

    fact = grid[["date", "branch_id", "item_id", "unit_price", "standalone_units", "combo_units", "units", "gross_sales",
                 "discount_amount", "combo_revenue", "net_sales", "food_cost_total", "contribution_margin",
                 "combo_live", "lunch_promo_live"]]
    fact[fact.units > 0].to_parquet(MARTS / "fact_sales_daily.parquet", index=False)

    # food cost by item and month, chain level
    m = grid.groupby(["item_id", "month_start"], as_index=False).agg(units=("units", "sum"), net_sales=("net_sales", "sum"),
                                                                    food_cost_total=("food_cost_total", "sum"), food_cost_unit=("food_cost", "first"))
    m["food_cost_pct"] = m.food_cost_total / m.net_sales
    m.to_parquet(MARTS / "food_cost_monthly.parquet", index=False)

    # menu engineering matrix by branch and category, full year (combo units count, at their allocated revenue)
    year = grid.groupby(["branch_id", "item_id", "category"], as_index=False).agg(
        units=("units", "sum"), net_sales=("net_sales", "sum"), food_cost_total=("food_cost_total", "sum"),
        cm_total=("contribution_margin", "sum"), discount_amount=("discount_amount", "sum"))
    matrix = classify(year, ["branch_id", "category"])
    chain = classify(year.groupby(["item_id", "category"], as_index=False)[["units", "net_sales", "food_cost_total", "cm_total"]].sum(),
                     ["category"])

    # elasticity for every item that changed price, controlling for the combo and the lunch promo
    ph = r["price_history"]
    repriced = ph.groupby("item_id").menu_price.nunique().loc[lambda s: s > 1].index
    comp_ids = set(r["combo_components"].item_id)
    cat = items.set_index("item_id").category
    el = pd.DataFrame([estimate_elasticity(grid, i, cat[i], i in comp_ids) for i in repriced])
    el = el.merge(items[["item_id", "item_name", "category"]], on="item_id")
    el.to_parquet(MARTS / "elasticity_estimates.parquet", index=False)
    cat_el = el.groupby("category").elasticity.mean()

    # combo cannibalisation: how many standalone units each component lost where the combo was on sale
    combo = r["combos"].iloc[0]
    cann = pd.DataFrame([estimate_effect(grid, i, "combo_live", cat[i], True) for i in sorted(comp_ids)])
    cann = cann.merge(items[["item_id", "item_name", "base_price"]], on="item_id")
    combos_sold = r["pos_combo_sales"].combo_qty.sum()
    cann["combos_sold"] = combos_sold
    cann["cannibalised_share"] = -cann.unit_change / combos_sold
    cann.to_parquet(MARTS / "combo_cannibalisation.parquet", index=False)
    combo_fc = fc[fc.item_id.isin(comp_ids)].groupby("month_start").food_cost.sum().mean()
    lost_cm = sum(-row.unit_change * (row.base_price - fc[fc.item_id == row.item_id].food_cost.mean())
                  for row in cann.itertuples())
    combo_cm = combos_sold * (combo.combo_price - combo_fc)
    share = cann.cannibalised_share.mean()

    # lunch promo: pooled over mains in the promo branches
    mains = items[items.category == "Mains"].item_id
    promo = pd.DataFrame([estimate_effect(grid, i, "lunch_promo_live", "Mains", i in comp_ids) for i in mains])
    promo_units_extra = promo.unit_change.sum()
    promo_rows = grid[(grid.lunch_promo_live == 1) & (grid.category == "Mains")]
    # margin per unit before the discount; the discount itself is counted once, on every discounted unit
    cm_before_discount = (promo_rows.gross_sales + promo_rows.combo_revenue - promo_rows.food_cost_total).sum() / promo_rows.units.sum()
    promo_summary = {"discount_cost": float(promo_rows.discount_amount.sum()),
                     "extra_units": float(promo_units_extra),
                     "extra_cm_from_units": float(promo_units_extra * cm_before_discount),
                     "weekday_volume_uplift_pct": float(promo_units_extra / (promo_rows.units.sum() - promo_units_extra))}
    promo_summary["net_margin_impact"] = promo_summary["extra_cm_from_units"] - promo_summary["discount_cost"]
    promo.merge(items[["item_id", "item_name"]], on="item_id").to_parquet(MARTS / "lunch_promo_effect.parquet", index=False)

    # action list per branch and item
    last_q = grid[grid.date >= "2025-10-01"].groupby(["branch_id", "item_id"]).agg(price=("unit_price", "mean"),
                                                                                    unit_cost=("food_cost", "mean"))
    act = matrix.merge(last_q.reset_index(), on=["branch_id", "item_id"]).merge(items[["item_id", "item_name"]], on="item_id")
    act["elasticity_used"] = act.item_id.map(el.set_index("item_id").elasticity).fillna(act.category.map(cat_el))
    act["elasticity_source"] = np.where(act.item_id.isin(el.item_id), "item estimate", "category average")

    def action(row):
        if row.menu_class == "Plowhorse":
            gain = price_change_impact(row.units, row.price, row.unit_cost, PLOWHORSE_PRICE_STEP, row.elasticity_used)
            if gain > 0:
                return "Raise price 8%", gain
            return "Re-cost recipe", 0.0
        if row.menu_class == "Star":
            if row.elasticity_used > -1:
                return "Keep; test +5% price", price_change_impact(row.units, row.price, row.unit_cost, STAR_PRICE_STEP,
                                                                   row.elasticity_used)
            return "Keep as is", 0.0
        if row.menu_class == "Puzzle":
            return "Reposition on menu (test)", row.units * PUZZLE_VOLUME_GAIN * row.cm_unit
        gain = removal_impact(row.units, row.cm_unit, DOG_RECAPTURE, row.cm_threshold)
        return ("Remove", gain) if gain > 0 else ("Rework or reprice", 0.0)

    act[["action", "margin_impact"]] = act.apply(lambda r_: pd.Series(action(r_)), axis=1)
    act["food_cost_pct"] = act.food_cost_total / act.net_sales
    act["confidence"] = np.where(act.action.str.contains("test"), "Needs test", "Model estimate")
    act.to_parquet(MARTS / "menu_actions.parquet", index=False)
    matrix.to_parquet(MARTS / "menu_matrix_branch.parquet", index=False)
    chain.merge(items[["item_id", "item_name"]], on="item_id").to_parquet(MARTS / "menu_matrix_chain.parquet", index=False)

    # dimensions
    recipes = r["recipes"]
    main_ing = recipes.groupby("item_id").head(1).set_index("item_id").ingredient
    dim_item = items.assign(main_ingredient=items.item_id.map(main_ing), is_combo_component=items.item_id.isin(comp_ids),
                            was_repriced=items.item_id.isin(repriced))
    dim_item.to_parquet(MARTS / "dim_item.parquet", index=False)
    branches.to_parquet(MARTS / "dim_branch.parquet", index=False)
    dates = pd.DataFrame({"date": pd.date_range("2025-01-01", "2025-12-31")})
    dates["month_start"] = dates.date.dt.to_period("M").dt.to_timestamp()
    dates["month_label"] = dates.date.dt.strftime("%b")
    dates["month_number"] = dates.date.dt.month
    dates["quarter"] = "Q" + dates.date.dt.quarter.astype(str)
    dates["weekday"] = dates.date.dt.day_name().str[:3]
    dates["weekday_number"] = dates.date.dt.dayofweek + 1
    dates["is_weekend"] = dates.date.dt.dayofweek >= 5
    dates.to_parquet(MARTS / "dim_date.parquet", index=False)
    r["recipes"].merge(r["ingredient_costs"].groupby("ingredient", as_index=False).unit_cost.mean(), on="ingredient").to_parquet(
        MARTS / "recipe_lines.parquet", index=False)

    summary = {
        "net_sales": float(grid.net_sales.sum()), "contribution_margin": float(grid.contribution_margin.sum()),
        "food_cost_pct": float(grid.food_cost_total.sum() / grid.net_sales.sum()),
        "combo": {"combos_sold": int(combos_sold), "estimated_cannibalised_share": float(share),
                  "combo_cm": float(combo_cm), "lost_standalone_cm": float(lost_cm), "net_cm_impact": float(combo_cm - lost_cm)},
        "lunch_promo": promo_summary,
        "actions": act.groupby("action").agg(rows=("item_id", "size"), margin_impact=("margin_impact", "sum")).round(0).to_dict(orient="index"),
        "class_counts_chain": chain.menu_class.value_counts().to_dict(),
    }
    (MARTS / "summary.json").write_text(json.dumps(summary, indent=2, default=float))
    print(json.dumps(summary, indent=2, default=float))
    return summary


if __name__ == "__main__":
    build()
