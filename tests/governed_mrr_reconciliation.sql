-- Each movement must reconcile to the balance delta and signed components.
select *
from {{ ref('fct_governed_mrr_movements') }}
where net_new_mrr != current_mrr - previous_mrr
   or abs(net_new_mrr - (
       new_logo_mrr + reactivation_mrr + expansion_mrr + contraction_mrr + churn_mrr
   )) > 0.000001
   or new_logo_mrr < 0 or reactivation_mrr < 0 or expansion_mrr < 0
   or contraction_mrr > 0 or churn_mrr > 0
   or current_mrr < 0 or previous_mrr < 0
   or month >= date_trunc(current_date(), month)
