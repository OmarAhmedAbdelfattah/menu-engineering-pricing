-- Wave 1 price change (2025-04-01, branches B01-B04): a plain difference-in-differences on average daily units,
-- 8 weeks either side. A transparent cross-check of the fixed-effects Poisson estimates in Python, not a replacement:
-- it does not adjust for the combo launch on 2025-05-01, which sits inside the window for three of the items.

with wave1_items as (

    select item_id
    from read_parquet('data/raw/price_history.parquet')
    where valid_from = date '2025-04-01' and branch_id = 'B01'

),

windowed as (

    select
        f.item_id,
        f.branch_id in ('B01', 'B02', 'B03', 'B04') as treated,
        f.date >= date '2025-04-01' as post,
        f.standalone_units,
        f.unit_price
    from read_parquet('data/marts/fact_sales_daily.parquet') f
    join wave1_items using (item_id)
    where f.date between date '2025-02-04' and date '2025-05-27'

),

cells as (

    select item_id, treated, post, avg(standalone_units) as units, avg(unit_price) as price
    from windowed
    group by all

)

select
    i.item_name,
    round(max(price) filter (where treated and post) / max(price) filter (where treated and not post) - 1, 3) as price_change,
    round(
        ln(max(units) filter (where treated and post) / max(units) filter (where treated and not post))
        - ln(max(units) filter (where not treated and post) / max(units) filter (where not treated and not post)),
    3) as did_log_units,
    round(
        (ln(max(units) filter (where treated and post) / max(units) filter (where treated and not post))
         - ln(max(units) filter (where not treated and post) / max(units) filter (where not treated and not post)))
        / ln(max(price) filter (where treated and post) / max(price) filter (where treated and not post)),
    2) as did_elasticity
from cells
join read_parquet('data/marts/dim_item.parquet') i using (item_id)
group by i.item_name
order by i.item_name
