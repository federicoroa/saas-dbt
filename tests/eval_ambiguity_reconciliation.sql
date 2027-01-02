-- Independently reconcile the new fields against source data for one month.
with subscriptions as (
    select coalesce(sum(mrr), 0) as month_end_mrr
    from {{ ref('stg_subscriptions') }}
    where status != 'trial'
      and start_date <= date '2025-03-31'
      and coalesce(end_date, current_date()) >= date '2025-03-31'
),
payments as (
    select coalesce(sum(amount), 0) as recorded_payments_usd
    from {{ ref('stg_payments') }}
    where lower(currency) = 'usd'
      and payment_date >= date '2025-03-01'
      and payment_date < date '2025-04-01'
),
usage_days as (
    select customer_id, count(distinct event_date) as active_days
    from {{ ref('fct_daily_usage') }}
    where total_usage_count > 0
      and event_date >= date '2025-03-01'
      and event_date < date '2025-04-01'
    group by 1
),
actual as (
    select sum(month_end_mrr) as month_end_mrr,
           sum(recorded_payments_usd) as recorded_payments_usd,
           sum(active_usage_days) as active_usage_days
    from {{ ref('fct_eval_customer_month') }}
    where month = date '2025-03-01'
)
select 'month_end_mrr' as field
from actual cross join subscriptions
where actual.month_end_mrr is distinct from subscriptions.month_end_mrr
union all
select 'recorded_payments_usd'
from actual cross join payments
where actual.recorded_payments_usd is distinct from payments.recorded_payments_usd
union all
select 'active_usage_days'
from actual
where actual.active_usage_days is distinct from (select coalesce(sum(active_days),0) from usage_days)
