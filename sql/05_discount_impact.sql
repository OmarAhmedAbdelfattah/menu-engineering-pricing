-- Weekday lunch discount (B01, B03, from 2025-08-01) on mains: volume and margin per branch-day,
-- promo branches vs the rest, weekdays only, before and after the start.

with mains as (

    select
        f.branch_id in ('B01', 'B03') as promo_branch,
        f.date >= date '2025-08-01' as post,
        f.branch_id,
        f.date,
        sum(f.units) as units,
        sum(f.discount_amount) as discount,
        sum(f.contribution_margin) as cm
    from read_parquet('data/marts/fact_sales_daily.parquet') f
    join read_parquet('data/marts/dim_item.parquet') i using (item_id)
    where i.category = 'Mains' and dayofweek(f.date) between 1 and 5
    group by all

)

select
    promo_branch,
    post,
    round(avg(units), 1) as mains_per_branch_day,
    round(avg(discount), 1) as discount_per_branch_day,
    round(avg(cm), 1) as cm_per_branch_day
from mains
group by all
order by promo_branch, post
