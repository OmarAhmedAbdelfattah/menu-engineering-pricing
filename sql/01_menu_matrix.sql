-- Menu engineering matrix by branch and category for 2025, straight from the daily fact.
-- Popular: mix share >= 70% of an equal share. Profitable: unit CM >= the category's weighted average unit CM.

with item_year as (

    select
        f.branch_id,
        i.category,
        f.item_id,
        i.item_name,
        sum(f.units) as units,
        sum(f.contribution_margin) as cm_total
    from read_parquet('data/marts/fact_sales_daily.parquet') f
    join read_parquet('data/marts/dim_item.parquet') i using (item_id)
    group by all

),

with_thresholds as (

    select
        *,
        units / sum(units) over g as mix_share,
        0.7 / count(*) over g as popularity_threshold,
        cm_total / units as cm_unit,
        sum(cm_total) over g / sum(units) over g as cm_threshold
    from item_year
    window g as (partition by branch_id, category)

)

select
    branch_id,
    category,
    item_id,
    item_name,
    units,
    round(mix_share, 4) as mix_share,
    round(cm_unit, 2) as cm_unit,
    case
        when mix_share >= popularity_threshold and cm_unit >= cm_threshold then 'Star'
        when mix_share >= popularity_threshold then 'Plowhorse'
        when cm_unit >= cm_threshold then 'Puzzle'
        else 'Dog'
    end as menu_class
from with_thresholds
order by branch_id, category, cm_total desc
