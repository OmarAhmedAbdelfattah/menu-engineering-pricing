"""
Causal reads on the POS data: price elasticity from the staggered price changes, combo cannibalisation and the
lunch-discount uplift. All three use the same design: a Poisson regression of daily units with branch and date
fixed effects, so a coefficient is identified only by branches that changed against branches that did not, on the
same days. Other changes running at the same time are controlled for explicitly.
"""

import numpy as np
import pandas as pd
import statsmodels.api as sm


def _panel(daily: pd.DataFrame, item_id: str) -> pd.DataFrame:
    d = daily[daily.item_id == item_id].copy()
    return d[d.date != "2025-12-25"]  # closed: no information about demand


def _fe_poisson(d: pd.DataFrame, regressors: list[str]):
    X = pd.get_dummies(d[["branch_id"]].astype(str), drop_first=True, dtype=float)
    X = X.join(pd.get_dummies(d.date.dt.strftime("%Y%m%d"), prefix="d", drop_first=True, dtype=float))
    X = X.join(d[regressors].astype(float))
    X = sm.add_constant(X, has_constant="add")
    return sm.GLM(d.standalone_units.to_numpy(), X, family=sm.families.Poisson()).fit(cov_type="HC1")


def controls_for(item_category: str, is_combo_component: bool) -> list[str]:
    cols = []
    if is_combo_component:
        cols.append("combo_live")
    if item_category == "Mains":
        cols.append("lunch_promo_live")
    return cols


def estimate_elasticity(daily: pd.DataFrame, item_id: str, category: str, is_combo_component: bool) -> dict:
    d = _panel(daily, item_id)
    if is_combo_component:
        # the combo removes a roughly fixed number of standalone units a day, which a multiplicative control cannot
        # absorb, and it launched in two of the repriced branches; use only branches that never sold the combo
        d = d[~d.branch_id.isin(d.loc[d.combo_live == 1, "branch_id"].unique())]
    d["log_price"] = np.log(d.unit_price)
    fit = _fe_poisson(d, ["log_price"] + controls_for(category, False))
    b, se = fit.params["log_price"], fit.bse["log_price"]
    return {"item_id": item_id, "elasticity": b, "se": se, "ci_low": b - 1.96 * se, "ci_high": b + 1.96 * se}


def estimate_effect(daily: pd.DataFrame, item_id: str, flag: str, category: str, is_combo_component: bool) -> dict:
    """Relative change in standalone units while `flag` is on, holding price and other programmes fixed."""
    d = _panel(daily, item_id)
    d["log_price"] = np.log(d.unit_price)
    # an item that never changed price has a constant log price, which would duplicate the intercept
    price = ["log_price"] if d.log_price.nunique() > 1 else []
    regs = price + sorted(set(controls_for(category, is_combo_component)) | {flag})
    fit = _fe_poisson(d, regs)
    b, se = fit.params[flag], fit.bse[flag]
    on = d[d[flag] == 1]
    # counterfactual units on the flagged days had the flag been off
    counterfactual = on.standalone_units.sum() / np.exp(b)
    return {"item_id": item_id, "effect_pct": np.expm1(b), "ci_low_pct": np.expm1(b - 1.96 * se),
            "ci_high_pct": np.expm1(b + 1.96 * se), "units_with": float(on.standalone_units.sum()),
            "units_without": float(counterfactual), "unit_change": float(on.standalone_units.sum() - counterfactual)}
