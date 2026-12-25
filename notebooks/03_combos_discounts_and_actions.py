# %% [markdown]
# # 3. Combo cannibalisation, the lunch discount, and the menu action list

# %%
import json
import os

import matplotlib.pyplot as plt
import pandas as pd

from menu.query import ROOT, run_sql

os.chdir(ROOT)
summary = json.loads(open("data/marts/summary.json").read())

# %% [markdown]
# ## Combo: Classic burger meal
# Launched 1 May in B02, B04, B06, B08 at 15% under the price of burger + fries + soft drink. Some combo buyers would
# have bought the three items anyway at full price (cannibalised); the rest are extra sales.

# %%
cann = pd.read_parquet("data/marts/combo_cannibalisation.parquet")
cann[["item_name", "effect_pct", "ci_low_pct", "ci_high_pct", "unit_change", "combos_sold", "cannibalised_share"]].round(3)

# %%
run_sql("04_combo_cannibalisation.sql")

# %%
c = summary["combo"]
print(f"combos sold {c['combos_sold']:,}; estimated cannibalised share {c['estimated_cannibalised_share']:.0%}")
print(f"combo CM {c['combo_cm']:,.0f} - standalone CM lost {c['lost_standalone_cm']:,.0f} = net {c['net_cm_impact']:,.0f}")

# %% [markdown]
# ## Weekday lunch discount
# 20% off mains at lunch on weekdays in B01 and B03 from 1 August. It does bring people in, but not enough to pay
# for discounting the lunches that would have been sold anyway.

# %%
run_sql("05_discount_impact.sql")

# %%
p = summary["lunch_promo"]
print(f"weekday mains volume uplift {p['weekday_volume_uplift_pct']:.1%}")
print(f"extra margin from extra units {p['extra_cm_from_units']:,.0f} - discount given {p['discount_cost']:,.0f} "
      f"= net {p['net_margin_impact']:,.0f}")

# %% [markdown]
# ## Menu action list
# One action per item and branch, from its class:
# - **Plowhorse**: raise price 8% where the elasticity says margin goes up;
# - **Star**: keep; test +5% where demand is inelastic;
# - **Puzzle**: move to a better menu position; the +15% volume is an assumption to test, not a forecast;
# - **Dog**: remove if margin rises when half its buyers switch to an average item in the category.

# %%
act = pd.read_parquet("data/marts/menu_actions.parquet")
act.groupby(["action", "confidence"]).agg(rows=("item_id", "size"), margin_impact=("margin_impact", "sum")).round(0)

# %%
top = act.sort_values("margin_impact", ascending=False).head(15)
top[["branch_id", "item_name", "menu_class", "action", "elasticity_used", "elasticity_source", "margin_impact"]].round(2)

# %%
by_branch = act[act.confidence == "Model estimate"].groupby("branch_id").margin_impact.sum()
ax = by_branch.plot(kind="bar", figsize=(8, 3.5), rot=0)
ax.set(ylabel="Annual CM impact", title="Model-backed actions (price moves and removals) by branch")
plt.show()
