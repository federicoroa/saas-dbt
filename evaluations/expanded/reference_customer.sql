-- Independent oracle: staging inputs, not the customer-month mart or the semantic YAML.
with months as (
    select month from unnest([date '2025-02-01', date '2025-03-01']) month
),
subscription_balances as (
    select
        m.month, s.customer_id,
        sum(if(s.start_date <= last_day(m.month)
            and coalesce(s.end_date, date '9999-12-31') >= m.month, s.mrr, 0)) as overlap_mrr,
        sum(if(s.start_date <= last_day(m.month)
            and coalesce(s.end_date, date '9999-12-31') >= last_day(m.month), s.mrr, 0)) as end_mrr,
        sum(if(s.start_date <= date_sub(m.month, interval 1 day)
            and coalesce(s.end_date, date '9999-12-31') >= date_sub(m.month, interval 1 month), s.mrr, 0)) as previous_mrr
    from months m
    join `warm-melody-330414.saas_eval_ci_staging.stg_subscriptions` s
      on s.status != 'trial' and s.start_date <= last_day(m.month)
      and coalesce(s.end_date,date '9999-12-31') >= date_sub(m.month,interval 1 month)
    group by 1,2
),
daily_feature as (
    select customer_id, event_date, feature_name, sum(usage_count) as events
    from `warm-melody-330414.saas_eval_ci_staging.stg_usage`
    where event_date between date '2025-02-01' and date '2025-03-31'
    group by 1,2,3
),
usage_month as (
    select date_trunc(event_date, month) as month, customer_id, sum(events) as events,
        count(distinct if(events > 0,event_date,null)) as active_days
    from daily_feature group by 1,2
),
payments_month as (
    select date_trunc(payment_date, month) as month, customer_id,
        sum(if(lower(status) in ('paid','succeeded'),coalesce(amount,0),0)) as paid_usd,
        sum(coalesce(amount,0)) as recorded_usd
    from `warm-melody-330414.saas_eval_ci_staging.stg_payments`
    where lower(currency)='usd' and payment_date between date '2025-02-01' and date '2025-03-31'
    group by 1,2
),
keys as (
    select month,customer_id from subscription_balances
    union distinct select month,customer_id from usage_month
    union distinct select month,customer_id from payments_month
),
base as (
    select k.month, k.customer_id,
      coalesce(s.overlap_mrr,0) as overlap_mrr, coalesce(s.end_mrr,0) as end_mrr,
      coalesce(s.previous_mrr,0) as previous_mrr,
      coalesce(u.events,0) as events,coalesce(u.active_days,0) as active_days,
      coalesce(p.paid_usd,0) as paid_usd,coalesce(p.recorded_usd,0) as recorded_usd
    from keys k
    left join subscription_balances s using(month,customer_id)
    left join usage_month u using(month,customer_id)
    left join payments_month p using(month,customer_id)
)
select month,
    countif(overlap_mrr>0) as lab_paying_customers,
    countif(end_mrr>0) as lab_paying_customers_month_end,
    countif(events>0) as lab_product_active_customers,
    countif(events>=600) as lab_engaged_customers,
    countif(active_days>=15) as lab_engaged_customers_by_days,
    sum(overlap_mrr) as lab_recurring_revenue,
    sum(end_mrr) as lab_recurring_revenue_month_end,
    sum(paid_usd) as lab_collected_revenue_usd,
    sum(recorded_usd) as lab_recorded_payments_usd,
    countif(previous_mrr>0 and overlap_mrr=0) as lab_churned_customers,
    sum(if(previous_mrr>0 and overlap_mrr=0,previous_mrr,0)) as lab_churn_mrr_loss,
    safe_divide(countif(previous_mrr>0 and overlap_mrr=0),countif(previous_mrr>0)) as lab_customer_churn_rate,
    sum(if(events>=600,paid_usd,0)) as lab_collected_revenue_engaged_usd,
    sum(if(active_days>=15,overlap_mrr,0)) as lab_recurring_revenue_engaged_by_days,
    sum(if(end_mrr>0,paid_usd,0)) as lab_collected_revenue_month_end_payers_usd
from base
group by month
