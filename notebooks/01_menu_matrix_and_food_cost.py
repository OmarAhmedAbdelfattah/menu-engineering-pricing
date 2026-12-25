# %% [markdown]
# # 1. Menu engineering matrix and food cost
#
# Ember & Olive is an 8-branch casual-dining chain with a 60-item menu; the data is a 2025 POS export with recipes
# and monthly ingredient costs. Contribution margin (CM) here is net sales minus food cost.

# %%
import json
import os

import matplotlib.pyplot as plt
import pandas as pd

from menu.query import ROOT, run_sql

os.chdir(ROOT)  # the notebook runs from notebooks/; data paths are relative to the project
summary = json.loads(open("data/marts/summary.json").read())
print(f"net sales {summary['net_sales']:,.0f}  CM {summary['contribution_margin']:,.0f}  food cost {summary['food_cost_pct']:.1%}")

# %% [markdown]
# ## The matrix
# Kasavana & Smith, within each branch and category: **popular** if an item's share of the category's units is at
# least 70% of an equal share; **profitable** if its unit CM beats the category's sales-weighted average.
# Stars (both), Plowhorses (popular, thin margin), Puzzles (good margin, few buyers), Dogs (neither).

# %%
sql_matrix = run_sql("01_menu_matrix.sql")
mart = pd.read_parquet("data/marts/menu_matrix_branch.parquet")
merged = sql_matrix.merge(mart[["branch_id", "item_id", "menu_class"]], on=["branch_id", "item_id"], suffixes=("_sql", "_py"))
assert (merged.menu_class_sql == merged.menu_class_py).all()
pd.crosstab(sql_matrix.branch_id, sql_matrix.menu_class)

# %%
chain = pd.read_parquet("data/marts/menu_matrix_chain.parquet")
mains = chain[chain.category == "Mains"]
colors = {"Star": "#2E7D32", "Plowhorse": "#F9A825", "Puzzle": "#1565C0", "Dog": "#C62828"}
fig, ax = plt.subplots(figsize=(9, 6))
for cls, g in mains.groupby("menu_class"):
    ax.scatter(g.mix_share * 100, g.cm_unit, s=60, color=colors[cls], label=cls)
for r in mains.itertuples():
    ax.annotate(r.item_name, (r.mix_share * 100, r.cm_unit), fontsize=7, xytext=(3, 3), textcoords="offset points")
ax.axvline(mains.popularity_threshold.iat[0] * 100, color="grey", ls="--")
ax.axhline(mains.cm_threshold.iat[0], color="grey", ls="--")
ax.set(xlabel="Mix share within mains (%)", ylabel="Unit contribution margin", title="Chain-level mains: burgers and pizzas carry the volume, steaks the margin")
ax.legend()
plt.show()

# %%
pd.crosstab(chain.category, chain.menu_class)

# %% [markdown]
# Classes differ by branch, so one chain-wide menu decision would be wrong in some branches. Items whose class is
# not the same everywhere:

# %%
spread = mart.merge(chain[["item_id", "item_name"]], on="item_id").groupby("item_name").menu_class.agg(lambda s: s.value_counts().to_dict())
spread[spread.map(len) > 1].head(15)

# %% [markdown]
# ## Food cost %
# A supplier raised beef prices 18% from July. Beef dishes did not change price in most branches, so their food
# cost % jumped.

# %%
trend = run_sql("02_food_cost_trend.sql")
ax = trend.pivot(index="month_start", columns="category", values="food_cost_pct").mul(100).plot(figsize=(9, 4), marker="o")
ax.set(ylabel="Food cost % of net sales", title="Mains food cost steps up in July with the beef price rise")
plt.show()

# %%
fc = pd.read_parquet("data/marts/food_cost_monthly.parquet").merge(pd.read_parquet("data/marts/dim_item.parquet"), on="item_id")
beef = fc[fc.main_ingredient == "beef"].assign(half=lambda d: d.month_start.dt.month.map(lambda m: "H1" if m <= 6 else "H2"))
beef.groupby(["item_name", "half"]).food_cost_pct.mean().unstack().mul(100).round(1).assign(change_pts=lambda d: d.H2 - d.H1)
