-- Evaluation-only customer-month mart. Aggregate every input before joining.
-- All months are completed calendar months; revenue is subscription overlap,
-- not necessarily a month-end balance or recognized revenue.
with mrr as (
    select customer_id, month, current_mrr, previous_mrr, churn_mrr, movement_type
    from {{ ref('fct_governed_mrr_movements') }}
),
usage as (
    select
        customer_id,
        date_trunc(event_date, month) as month,
        sum(total_usage_count) as product_events
    from {{ ref('fct_daily_usage') }}
    where event_date < date_trunc(current_date(), month)
    group by 1, 2
),
payments as (
    select
        customer_id,
        date_trunc(payment_date, month) as month,
        sum(coalesce(amount, 0)) as collected_usd
    from {{ ref('stg_payments') }}
    where lower(status) in ('paid', 'succeeded')
        and lower(currency) = 'usd'
        and payment_date < date_trunc(current_date(), month)
    group by 1, 2
),
customer_months as (
    select customer_id, month from mrr
    union distinct
    select customer_id, month from usage
    union distinct
    select customer_id, month from payments
)
select
    to_hex(sha256(to_json_string(struct(k.customer_id, k.month)))) as customer_month_id,
    k.customer_id,
    k.month,
    coalesce(c.country, 'unknown') as customer_country,
    coalesce(c.plan_tier, 'unknown') as current_plan_tier,
    coalesce(m.current_mrr, 0) as current_mrr,
    coalesce(m.previous_mrr, 0) as previous_mrr,
    -coalesce(m.churn_mrr, 0) as churn_mrr_loss,
    coalesce(m.movement_type, 'no_paid_movement') as movement_type,
    coalesce(u.product_events, 0) as product_events,
    coalesce(p.collected_usd, 0) as collected_usd
from customer_months k
left join mrr m using (customer_id, month)
left join usage u using (customer_id, month)
left join payments p using (customer_id, month)
left join {{ ref('stg_customers') }} c on k.customer_id = cast(c.customer_id as string)
