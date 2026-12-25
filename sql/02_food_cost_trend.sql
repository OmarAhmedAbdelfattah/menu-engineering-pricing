-- Monthly food cost % by category, chain level. Food cost % = food cost / net sales (after discounts).

with monthly as (

    select
        date_trunc('month', f.date) as month_start,
        i.category,
        sum(f.food_cost_total) as food_cost,
        sum(f.net_sales) as net_sales
    from read_parquet('data/marts/fact_sales_daily.parquet') f
    join read_parquet('data/marts/dim_item.parquet') i using (item_id)
    group by all

)

select
    month_start,
    category,
    round(net_sales, 0) as net_sales,
    round(food_cost / net_sales, 4) as food_cost_pct
from monthly
order by category, month_start
