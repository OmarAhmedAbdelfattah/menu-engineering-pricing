-- Standalone sales of the combo components, combo branches vs the rest, before and after the 2025-05-01 launch.
-- The gap that opens after launch is the cannibalised volume; the rest of the combos sold are incremental.

with component_daily as (

    select
        f.item_id,
        f.branch_id in ('B02', 'B04', 'B06', 'B08') as combo_branch,
        f.date >= date '2025-05-01' as post,
        f.date,
        f.standalone_units
    from read_parquet('data/marts/fact_sales_daily.parquet') f
    where f.item_id in (select item_id from read_parquet('data/raw/combo_components.parquet'))

),

cells as (

    select item_id, combo_branch, post, avg(standalone_units) as units_per_branch_day
    from component_daily
    group by all

)

select
    i.item_name,
    round(max(units_per_branch_day) filter (where combo_branch and not post), 2) as combo_branches_pre,
    round(max(units_per_branch_day) filter (where combo_branch and post), 2) as combo_branches_post,
    round(max(units_per_branch_day) filter (where not combo_branch and not post), 2) as other_branches_pre,
    round(max(units_per_branch_day) filter (where not combo_branch and post), 2) as other_branches_post,
    round(
        max(units_per_branch_day) filter (where combo_branch and post)
        / max(units_per_branch_day) filter (where combo_branch and not post)
        / (max(units_per_branch_day) filter (where not combo_branch and post)
           / max(units_per_branch_day) filter (where not combo_branch and not post)) - 1,
    3) as did_change
from cells
join read_parquet('data/marts/dim_item.parquet') i using (item_id)
group by i.item_name
