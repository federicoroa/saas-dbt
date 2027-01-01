-- Completed months only. Retain the existing dashboard model unchanged.
-- Build a zero-MRR row after every positive month, including interior gaps.
with paid as (
    select customer_id, month, mrr
    from {{ ref('int_customer_monthly_mrr') }}
    where month < date_trunc(current_date(), month) and mrr > 0
),
first_paid as (
    select customer_id, min(month) as first_paid_month
    from paid
    group by 1
),
months as (
    select customer_id, month from paid
    union distinct
    select customer_id, date_add(month, interval 1 month) as month from paid
),
balances as (
    select
        m.customer_id,
        m.month,
        coalesce(c.mrr, 0) as current_mrr,
        coalesce(p.mrr, 0) as previous_mrr,
        f.first_paid_month
    from months m
    left join paid c on m.customer_id = c.customer_id and m.month = c.month
    left join paid p on m.customer_id = p.customer_id
        and p.month = date_sub(m.month, interval 1 month)
    join first_paid f on m.customer_id = f.customer_id
    where m.month < date_trunc(current_date(), month)
),
classified as (
    select *,
        current_mrr - previous_mrr as net_new_mrr,
        case
            when previous_mrr = 0 and current_mrr > 0 and month = first_paid_month then 'new_logo'
            when previous_mrr = 0 and current_mrr > 0 then 'reactivation'
            when previous_mrr > 0 and current_mrr = 0 then 'churn'
            when current_mrr > previous_mrr then 'expansion'
            when current_mrr < previous_mrr then 'contraction'
            else 'unchanged'
        end as movement_type
    from balances
)
select
    to_hex(sha256(to_json_string(struct(customer_id, month)))) as customer_month_id,
    customer_id, month, current_mrr, previous_mrr, net_new_mrr, movement_type,
    if(movement_type = 'new_logo', net_new_mrr, 0) as new_logo_mrr,
    if(movement_type = 'reactivation', net_new_mrr, 0) as reactivation_mrr,
    if(movement_type = 'expansion', net_new_mrr, 0) as expansion_mrr,
    if(movement_type = 'contraction', net_new_mrr, 0) as contraction_mrr,
    if(movement_type = 'churn', net_new_mrr, 0) as churn_mrr
from classified
