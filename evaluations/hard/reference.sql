-- Independent staging reference: aggregate each input before joining it.
with months as (
    select month from unnest(generate_date_array(date '2025-01-01',date '2025-03-01',interval 1 month)) month
),
subscription_month as (
    select m.month, s.customer_id, sum(s.mrr) as overlap_mrr,
           sum(if(coalesce(s.end_date,current_date()) >= last_day(m.month),s.mrr,0)) as end_mrr
    from months m
    join `warm-melody-330414.saas_eval_ci_staging.stg_subscriptions` s
      on s.status != 'trial'
      and s.start_date <= last_day(m.month)
      and coalesce(s.end_date,current_date()) >= m.month
    group by 1,2
),
daily_feature as (
    select customer_id, event_date, feature_name, sum(usage_count) as events
    from `warm-melody-330414.saas_eval_ci_staging.stg_usage`
    where event_date between date '2025-01-01' and date '2025-03-31'
    group by 1,2,3
),
usage_month as (
    select customer_id, date_trunc(event_date,month) as month,
           sum(events) as events, count(distinct if(events>0,event_date,null)) as active_days
    from daily_feature group by 1,2
),
paid as (
    select customer_id, subscription_id, amount
    from `warm-melody-330414.saas_eval_ci_staging.stg_payments`
    where payment_date between date '2025-03-01' and date '2025-03-31'
      and lower(currency)='usd' and lower(status) in ('paid','succeeded')
),
paid_customer as (
    select customer_id, sum(amount) as amount from paid group by 1
),
march_usage as (
    select * from usage_month where month=date '2025-03-01'
),
march_sub as (
    select * from subscription_month where month=date '2025-03-01'
)
select
    (select coalesce(sum(p.amount),0) from paid_customer p join march_usage u using(customer_id) where u.events>=600) as q01,
    (select coalesce(sum(s.overlap_mrr),0) from march_sub s join march_usage u using(customer_id) where u.active_days>=15 and s.overlap_mrr>0) as q02,
    (select coalesce(sum(p.amount),0) from paid_customer p join march_sub s using(customer_id) where s.end_mrr>0) as q03,
    (select count(distinct customer_id) from subscription_month where overlap_mrr>0) as q04,
    (select coalesce(sum(p.amount),0) from paid p join `warm-melody-330414.saas_eval_ci_staging.stg_subscriptions` s using(subscription_id) where s.start_date between date '2025-02-01' and date '2025-02-28') as q05,
    (select count(distinct customer_id) from usage_month where active_days>0) as q08,
    (select coalesce(sum(end_mrr),0) from march_sub) as q09
