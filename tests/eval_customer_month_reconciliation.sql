-- Compare monthly sums and counts against the inputs, guarding against join fanout.
with actual as (
    select month,
        sum(current_mrr) as mrr,
        sum(product_events) as events,
        sum(collected_usd) as cash,
        countif(current_mrr > 0) as paying,
        countif(movement_type = 'churn') as churned
    from {{ ref('fct_eval_customer_month') }}
    group by 1
),
revenue as (
    select month, sum(current_mrr) as mrr,
        count(distinct if(current_mrr > 0, customer_id, null)) as paying,
        count(distinct if(movement_type = 'churn', customer_id, null)) as churned
    from {{ ref('fct_governed_mrr_movements') }}
    group by 1
),
usage as (
    select date_trunc(event_date, month) as month, sum(total_usage_count) as events
    from {{ ref('fct_daily_usage') }}
    where event_date < date_trunc(current_date(), month)
    group by 1
),
payments as (
    select date_trunc(payment_date, month) as month, sum(coalesce(amount, 0)) as cash
    from {{ ref('stg_payments') }}
    where lower(status) in ('paid', 'succeeded')
        and lower(currency) = 'usd'
        and payment_date < date_trunc(current_date(), month)
    group by 1
),
months as (
    select month from actual union distinct
    select month from revenue union distinct
    select month from usage union distinct
    select month from payments
)
select m.month
from months m
left join actual a using (month)
left join revenue r using (month)
left join usage u using (month)
left join payments p using (month)
where a.month is null
    or a.mrr is distinct from coalesce(r.mrr, 0)
    or a.events is distinct from coalesce(u.events, 0)
    or a.cash is distinct from coalesce(p.cash, 0)
    or a.paying is distinct from coalesce(r.paying, 0)
    or a.churned is distinct from coalesce(r.churned, 0)
