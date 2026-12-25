# Menu engineering and pricing

**Business question.** Which dishes earn their place on the menu, branch by branch? Where can prices go up without
losing margin? Did the 2025 combo and lunch discount pay for themselves?

![Overview](docs/images/overview.png)

## Background

Menu and pricing decisions are a regular part of my work in F&B. The usual approach is a menu engineering matrix
plus a gut feel on price. I wanted to add what is usually missing: how each item reacts to a price change, measured
against branches that did not change, and an honest number for what a combo or a lunch discount earns after
cannibalisation. The chain is a stand-in, not an employer, but its data is shaped like the POS, recipe and cost
data I work with, and the questions (a supplier price rise, a combo, a lunch discount) are ones I have had to answer.

## Data

"Ember & Olive", an 8-branch casual-dining chain with a 60-item menu (the name is a stand-in; no company data is
used).

| File (`data/raw/`) | What it is |
|---|---|
| `pos_item_sales.parquet` | 2025 daily POS item sales per branch: units, menu price, gross sales, discount, promo code |
| `pos_combo_sales.parquet`, `combos.parquet`, `combo_components.parquet` | Combo sales and definition (Classic burger meal) |
| `menu_items`, `recipes`, `ingredient_costs`, `price_history`, `branches` | Menu, recipe quantities, monthly ingredient costs, price changes per branch |

What happened in 2025:
- price changes: 12 items in B01–B04 on 1 April and 8 items in B05–B08 on 1 September, with the other branches as control;
- a supplier raised **beef prices 18%** from July;
- the **Classic burger meal** combo launched in B02/B04/B06/B08 in May, 15% under the sum of its parts;
- **weekday lunch 20% off mains** ran in B01/B03 from August.

## Approach

- **Menu engineering matrix** (Kasavana & Smith) within each branch and category. *Popular* means a mix share of at least 70% of an equal share. *Profitable* means unit contribution margin (net price minus recipe cost) at or above the category's sales-weighted average. The classes are Stars, Plowhorses, Puzzles and Dogs (`src/menu/metrics.py::classify`, `sql/01_menu_matrix.sql`).
- **Food cost %** by item and month from recipes × that month's ingredient prices.
- **Elasticity from the 2025 price changes** (`src/menu/analysis.py`): a Poisson regression of daily units on log price with branch and date fixed effects, so each estimate comes only from branches that changed against branches that did not, on the same days.
  - The lunch discount is controlled for on mains.
  - For the three combo items, only branches that never sold the combo are used. The combo removes a roughly fixed number of standalone units a day, which a multiplicative control cannot absorb.
  - `sql/03_price_change_did.sql` is a plain difference-in-differences cross-check.
- **Combo cannibalisation and the lunch discount** are estimated with the same fixed-effects design. Each estimate is turned into margin: combo margin minus standalone margin lost, and extra margin from extra units minus discount given.
- **Action list:**
  - Plowhorse: +8% price where the elasticity says margin rises.
  - Star: keep, and test +5% where demand is inelastic.
  - Puzzle: reposition on the menu; the +15% volume is an *assumption to test*.
  - Dog: remove if margin rises when half its buyers switch to an average dish in the category; otherwise rework.

  Every row is labelled *Model estimate* or *Needs test*.

## Findings

- **2025:** net sales 14.77M, contribution margin 11.52M, **food cost 22.0%**. Harbour Front earns the most margin (1.91M); Business Park and Airport the least (about 1.1M each).
- **Matrix (chain level):** 22 Stars, 21 Plowhorses, 10 Puzzles, 7 Dogs. Mains are mostly Plowhorses: burgers and pizzas carry the volume (the Classic burger alone is 13% of mains), while steaks and salmon carry the margin. Classes differ by branch, so one chain-wide menu decision would be wrong in some branches.
- **Beef:** recipe cost per portion of beef dishes rose 16% in H2, and beef dishes' food cost went from 25.9% to **30.8%**. Mains food cost moved from 22.3% to **24.3%**. Only the four branches with April price changes had partly priced it in.
- **Elasticity:** 20 items estimated. Individual estimates are noisy (95% intervals of about ±0.3–0.4), so the action list leans on category averages: desserts −1.70, starters −1.42, mains −1.12, sides −0.61, drinks −0.58. The Classic burger (−0.64) and Fries (−0.36) are the least price-sensitive items on the menu.
- **The first estimates were biased for the three combo items** (z-scores up to 4.6), because the combo launched in two of the repriced branches. Restricting those items to non-combo branches fixed it. That is the reason for the design choice above.
- **Combo:** 24,313 meals sold; estimated **cannibalised share 59.8%**. Combo margin 294k minus 220k of standalone margin lost = **+74k net**. The combo pays, but only thanks to its 40% of incremental buyers.
- **Lunch discount:** weekday mains volume +5.2%, worth 32k of extra margin against **81k of discount = −49k**. It brings people in but discounts lunches that would have sold anyway.
- **Action list:**
  - +8% price moves backed by elasticity estimates: **+123k a year** (mostly Classic burger and Fries).
  - Repositioning puzzles and +5% tests on inelastic stars: **+280k more**, if the assumptions hold.
  - Removing dogs is almost never worth it: only 3 of 51 dog rows gain margin when half their buyers switch to an average dish.

## Recommendation

1. **Raise Plowhorse prices 8%** where the elasticity supports it (+123k a year), starting with the Classic burger in every branch.
2. **Stop the weekday lunch discount** (+49k a year), or redesign it as a bundle that lifts spend per head.
3. **Keep the burger combo** (+74k) and review its price after the beef increase.
4. **Re-price or re-cost beef dishes**: their food cost is now above 30%.
5. **Test before banking:** move puzzles (ribeye, steak frites, lamb shank) to the top of the menu in two branches, and test +5% on inelastic stars, before rolling out.

## Dashboard (Power BI, `powerbi/Menu Engineering.pbix`)

**Built for:** senior management and the menu and pricing committee. KPIs in a left column, large charts and an action list. Every page has the same header: report name, buttons to move between pages, and the date the data runs to.

The model reads the Parquet marts through the `DataFolder` parameter.

| Page | Shows |
|---|---|
| Overview | KPIs, margin by branch, monthly food cost % by category, class counts |
| Menu matrix | **Scatter with quadrant lines**: mix share vs unit CM, coloured by class, with the two reference lines bound to measures (they move with the branch and category slicers). A **report-page tooltip** shows each item's food-cost trend on hover. Item table with action |
| Pricing & promotions | Estimated vs true elasticity, combo cannibalisation, lunch discount effect by main |
| Action list | **Bookmarks** ("Bankable actions" / "Actions to test") switch between two tables via a bookmark navigator; margin impact by action |
| Item detail | **Drill-through** target (right-click any item): dynamic title, KPIs, monthly units and price, recipe cost by ingredient, class and action in every branch |

Model features specific to this project:
- star schema (Sales, Menu Matrix, Food Cost Monthly and per-item analysis tables around Item, Branch and Date);
- measures in display folders (Sales, Margin, Menu engineering, Actions, Pricing, Report helpers), each with a format string and a description;
- the accent colour is terracotta (#8C4A2F), with one colour per menu class.

Validation (DAX against the notebooks / marts; all match):

| Check | Notebook | Power BI |
|---|---|---|
| Net sales / contribution margin | 14,771,318 / 11,517,318 | 14,771,318 / 11,517,318 |
| Food cost % (year / mains H2) | 22.03% / 24.26% | 22.03% / 24.26% |
| Bankable / to-test margin impact | +123,322 / +280,115 | +123,322 / +280,115 |
| Combo cannibalised share | 59.8% | 59.8% |
| Lunch promo uplift / extra units | 5.23% / 2,642 | 5.23% / 2,642 |
| Harbour Front, Mains classes | 6 / 9 / 3 / 2 | "6 stars, 9 plowhorses, 3 puzzles, 2 dogs" |
| Quadrant lines (Harbour Front, Mains) | 3.5% / 11.91 | 3.5% / 11.91 |

The bookmark navigator and both bookmarks render in Desktop. Clicking through them was not automated.

Screenshots (exported from Power BI Desktop):

**Menu matrix**

![Menu matrix](docs/images/menu_matrix.png)

**Pricing and promotions**

![Pricing and promotions](docs/images/pricing_and_promotions.png)

**Action list**

![Action list](docs/images/action_list.png)

## Limitations and next steps

- One price change per item: item-level elasticities are noisy (about ±0.3 to 0.4); only category averages are tight.
- The +15% volume for repositioned Puzzles is an assumption, labelled as one in the action list.
- No customer-level data, so the effect of a price change on visit frequency is not visible.
- No competitor prices.

Next steps:

- Run the +5% price tests and the menu repositioning as branch-level experiments before rolling them out.
- Pricing by daypart, and delivery-app prices against dine-in.
- Track the beef cost line monthly and flag dishes whose food cost passes a set threshold.

## Reproduce

```bash
make all       # POS files -> marts (incl. the fixed-effects models) -> tests -> executed notebooks
```

## Layout

```
src/menu/       metrics.py (food cost, CM, classification, price and removal impact), analysis.py
                (fixed-effects Poisson: elasticity, combo, promo), marts.py, query.py
sql/            menu matrix, food cost trend, price-change DiD, combo cannibalisation, discount impact (CTE-based)
notebooks/      01 matrix and food cost, 02 elasticity, 03 combos/discounts/actions (executed)
tests/          metric definitions and checks on the headline estimates
powerbi/        Power BI report (.pbix)
```
