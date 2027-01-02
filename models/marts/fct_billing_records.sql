-- One invoice lifecycle record; payment information is optional.
-- Keep the source currency and all event dates. No KPI eligibility filtering here.
select
    *,
    amount - processor_fee as net_amount,
    date_diff(paid_date, invoice_date, day) as days_to_payment,
    date_diff(settlement_date, paid_date, day) as days_to_settlement,
    date_diff(ledger_date, settlement_date, day) as days_to_ledger
from {{ ref('stg_billing_lifecycle') }}
