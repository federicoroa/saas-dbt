select billing_id
from {{ ref('fct_billing_records') }}
where billing_id is null or invoice_id is null or account_id is null
    or invoice_date is null or created_date is null or due_date is null
    or created_date > invoice_date or due_date < invoice_date
    or amount is null or processor_fee is null or amount <= 0 or processor_fee < 0
    or net_amount != amount - processor_fee or net_amount < 0
    or currency is null or currency not in ('USD','EUR')
    or status is null or status not in ('paid','succeeded','failed','pending','void')
    or is_test is null or is_disputed is null
    or (status in ('paid','succeeded') and
        (payment_id is null or paid_date is null or settlement_date is null or ledger_date is null
         or paid_date < invoice_date or settlement_date < paid_date or ledger_date < settlement_date))
    or (status not in ('paid','succeeded') and
        (payment_id is not null or paid_date is not null or settlement_date is not null or ledger_date is not null or processor_fee != 0 or is_disputed))
