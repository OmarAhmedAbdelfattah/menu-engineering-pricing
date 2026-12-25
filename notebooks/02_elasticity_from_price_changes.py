# %% [markdown]
# # 2. Price elasticity from the 2025 price changes
#
# Twelve items went up in price in branches B01-B04 on 1 April; eight others in B05-B08 on 1 September. The
# branches that did not change are the control group. For each repriced item we fit a Poisson regression of daily
# units on log price with branch and date fixed effects (so seasonality, weekdays and branch size drop out), and
# control for the combo launch and the lunch discount where they overlap.

# %%
import os

import matplotlib.pyplot as plt
import pandas as pd

from menu.query import ROOT, run_sql

os.chdir(ROOT)
el = pd.read_parquet("data/marts/elasticity_estimates.parquet").sort_values("elasticity")
el[["item_name", "category", "elasticity", "ci_low", "ci_high"]].round(2)

# %%
fig, ax = plt.subplots(figsize=(8, 6))
y = range(len(el))
ax.errorbar(el.elasticity, y, xerr=[el.elasticity - el.ci_low, el.ci_high - el.elasticity], fmt="o", capsize=3, label="estimate, 95% CI")
ax.axvline(-1, color="grey", ls="--")
ax.set_yticks(list(y), el.item_name)
ax.set(xlabel="Price elasticity", title="Left of -1, a price rise loses revenue; right of it, it gains")
ax.legend()
plt.show()

# %%
width = (el.ci_high - el.ci_low).median()
print(f"{len(el)} items, {(el.elasticity < -1).sum()} elastic (below -1); median 95% CI width {width:.2f}")

# %% [markdown]
# ## Cross-check with a plain difference-in-differences
# The simple version in SQL compares 8 weeks before and after wave 1. It lands close for most items but is biased for
# the three combo components (Classic burger, Fries, Soft drink), because the combo launched inside the window and
# took standalone sales. That is why the model controls for it.

# %%
did = run_sql("03_price_change_did.sql")
did.merge(el[["item_name", "elasticity"]], on="item_name").round(2)

# %% [markdown]
# Category averages from the estimated items are used for items that never changed price; those numbers are
# weaker evidence and the action list labels them as such.

# %%
el.groupby("category")[["elasticity"]].mean().round(2)
