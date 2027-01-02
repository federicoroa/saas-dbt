select
    billing_id, account_id, invoice_id, nullif(payment_id, '') as payment_id,
    created_date, invoice_date, due_date, paid_date, settlement_date, ledger_date,
    amount, processor_fee, upper(trim(currency)) as currency,
    lower(trim(status)) as status, is_test, is_disputed, payment_method
from {{ ref('billing_lifecycle') }}
