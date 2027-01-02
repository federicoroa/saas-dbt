"""Explicit question wording, independent from the reference calculations."""
import json
from pathlib import Path

# A few repeated-period paraphrases are intentionally included to test consistency.
# Each tuple: metric, category, kind, March wording, second period, second wording.
DEFINITIONS=[
 ("finance_invoiced_usd","billing","money","How much did Finance bill customers in March 2025?","2025-02","What was the company billed amount in February 2025?"),
 ("finance_payment_volume_usd","billing","money","What was gross payment volume in March 2025?","2025-02","What was our February 2025 gross payment volume?"),
 ("finance_cash_collected_usd","billing","money","What was Finance's cash collected in March 2025?","2025-03","How much company cash did Finance collect during March 2025?"),
 ("finance_gross_settlement_usd","billing","money","What was gross bank settlement volume in March 2025?","2025-02","How much gross value settled with the bank in February 2025?"),
 ("finance_ledger_cash_usd","billing","money","How much cash was posted to the finance ledger in March 2025?","2025-02","What was ledger-posted cash in February 2025?"),
 ("lab_paying_customers","subscription","count","How many customers had positive paid subscriptions at any point in March 2025?","2025-02","How many paying customers did we have during February 2025 (any time in the month)?"),
 ("lab_paying_customers_month_end","subscription","count","How many paying customers were there at the March 2025 month-end?","2025-02","How many customers were paying on the final day of February 2025?"),
 ("lab_recurring_revenue","subscription","money","What was subscription-overlap MRR for March 2025?","2025-02","What was contracted monthly recurring revenue from subscriptions overlapping February 2025?"),
 ("lab_recurring_revenue_month_end","subscription","money","What was our March 2025 closing MRR balance?","2025-03","How much contracted monthly recurring revenue was active on March 31, 2025?"),
 ("lab_product_active_customers","engagement","count","How many product-active customers did we have in March 2025?","2025-02","How many customers used the product in February 2025?"),
 ("lab_engaged_customers","engagement","count","How many volume-engaged customers were there in March 2025?","2025-03","What was the number of customers meeting the event-volume engagement definition during March 2025?"),
 ("lab_engaged_customers_by_days","engagement","count","How many frequency-engaged customers were there in March 2025?","2025-02","What was the count of customers meeting the usage-day engagement definition in February 2025?"),
 ("lab_collected_revenue_usd","payment","money","How much successful USD payment revenue did SaaS customer operations record in March 2025?","2025-02","What was successful USD customer payment value in February 2025, using the SaaS payments data?"),
 ("lab_recorded_payments_usd","payment","money","What was total recorded USD payment value in March 2025, regardless of outcome?","2025-02","How much USD payment value was recorded in February 2025 (all statuses)?"),
 ("lab_churned_customers","churn","count","How many paid customers churned during March 2025?","2025-02","What was the customer churn count in February 2025?"),
 ("lab_churn_mrr_loss","churn","money","How much MRR did we lose to full customer churn in March 2025 (positive loss)?","2025-02","What was the positive magnitude of churn MRR in February 2025?"),
 ("lab_customer_churn_rate","churn","ratio","What was the customer churn rate in March 2025, expressed as a fraction?","2025-03","What fraction of starting paying customers churned in March 2025?"),
 ("lab_collected_revenue_engaged_usd","cross_domain","money","How much successful USD customer payment revenue came from volume-engaged customers in March 2025?","2025-02","How much successful USD payment value came from customers meeting the event-volume engagement rule in February 2025?"),
 ("lab_recurring_revenue_engaged_by_days","cross_domain","money","What was subscription-overlap MRR from frequency-engaged customers in March 2025?","2025-02","What was overlap MRR attributable to customers meeting the usage-day engagement rule in February 2025?"),
 ("lab_collected_revenue_month_end_payers_usd","cross_domain","money","How much successful USD customer payment revenue came from customers paying at the March 2025 month-end?","2025-02","What successful USD payment value came from customers with positive MRR at February 2025 month-end?"),
]
def build():
    cases=[]
    # Interleave periods across batches so paraphrases do not appear side by side.
    for idx,period in enumerate((0,1)):
        for i,(metric,category,kind,q1,month2,q2) in enumerate(DEFINITIONS):
            cases.append({"id":f"{idx*20+i+1:02}","question":q1 if period==0 else q2,
                "metric":metric,"month":"2025-03" if period==0 else month2,
                "category":category,"kind":kind})
    return cases

if __name__=="__main__":
    Path(__file__).with_name("cases.json").write_text(json.dumps(build(),indent=2)+"\n")
