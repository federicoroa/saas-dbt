-- Evaluation-only atomic mart. Deliberately keeps competing date/amount fields.
-- Business KPI policy belongs in the catalog, not in physical columns.
select
    billing_id,
    invoice_date, paid_date, settlement_date, ledger_date, created_date,
    amount, processor_fee, amount - processor_fee as net_amount,
    upper(trim(currency)) as currency,
    lower(trim(status)) as status,
    is_test, is_disputed
from {{ ref('eval_billing_records') }}
