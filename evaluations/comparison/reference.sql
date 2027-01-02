-- Independent reference from staging, not the evaluation mart or metric YAML.
with subs as (
    select customer_id, sum(mrr) as overlap_mrr,
           sum(if(coalesce(end_date,current_date()) >= date '2025-03-31', mrr, 0)) as end_mrr
    from `warm-melody-330414.saas_eval_ci_staging.stg_subscriptions`
    where status != 'trial'
      and start_date <= date '2025-03-31'
      and coalesce(end_date,current_date()) >= date '2025-03-01'
    group by customer_id
),
payments as (
    select coalesce(sum(amount),0) as recorded_usd,
           coalesce(sum(if(lower(status) in ('paid','succeeded'),amount,0)),0) as collected_usd
    from `warm-melody-330414.saas_eval_ci_staging.stg_payments`
    where lower(currency)='usd'
      and payment_date between date '2025-03-01' and date '2025-03-31'
),
daily_feature as (
    select customer_id, event_date, feature_name, sum(usage_count) as events
    from `warm-melody-330414.saas_eval_ci_staging.stg_usage`
    where event_date between date '2025-03-01' and date '2025-03-31'
    group by 1,2,3
),
usage_by_customer as (
    select customer_id, sum(events) as events,
           count(distinct if(events>0,event_date,null)) as active_days
    from daily_feature
    group by 1
)
select
    (select coalesce(sum(end_mrr),0) from subs) as q02,
    (select countif(active_days>=15) from usage_by_customer) as q03,
    (select recorded_usd from payments) as q04,
    (select countif(end_mrr>0) from subs) as q05,
    (select countif(events>=600) from usage_by_customer) as q07,
    (select coalesce(sum(overlap_mrr),0) from subs) as q08,
    (select countif(active_days>=20) from usage_by_customer) as q09,
    (select collected_usd from payments) as q10,
    (select countif(overlap_mrr>0) from subs) as q11
