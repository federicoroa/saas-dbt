# Evaluation lab — business ambiguity

This experimental branch adds **one customer-month mart** and nine new metrics.
It does not change the original models, nine portfolio metrics or public MCP service.

## Model (customer × month)

1. Reuse the existing governed MRR movement fact.
2. Aggregate daily feature usage to customer-month (sum of product events).
3. Aggregate successful USD payments to customer-month (sum of payment amounts).
4. Union the customer-month keys, then left join each pre-aggregated input.
   This preserves non-paying usage and payment-only months and prevents fanout.
5. Join current customer country and plan tier; these are not historical attributes.

All months are completed. MRR uses subscription overlap, not strict month-end
contract value or recognized revenue. Define engagement here as 600 events/month
(a deliberately chosen business rule). USD collections excludes other currencies.

## Metric families

| Concept | Competing definitions |
| -- | -- |
| Active customers | Paying, product active (>= 1 event), engaged (>= 600 events) |
| Revenue | Recurring MRR vs successful USD collections |
| Churn | Customer count, monthly customer churn rate, positive MRR loss |

Count distinct and balance metrics are monthly only for this evaluation.
The churn rate is churned customers / customers with prior-month positive MRR.
Its units are a fraction. Country and current plan are valid breakdowns.

## Benchmark

`lab_cases.json` contains initial reference decisions: query, clarify, or unsupported,
including accepted equivalent metrics when appropriate. Use only the question and
catalog for blind planning; keep expected decisions hidden from the tested agent.
These are proposed evaluation labels, not measured AI results. The original grader
remains unchanged.

### Run a blind evaluation

1. Copy the contents of `lab_prompt.txt` into a fresh AI chat. Do not provide
   `lab_cases.json` or this documentation to the tested model.
2. Save the returned JSON as `response.json`.
3. Run `python -m evaluations.lab_eval score response.json`.

The same prompt can be regenerated with `python -m evaluations.lab_eval prompt`.
It uses the full 26-metric catalog from the three dbt YAML files. The scorer checks
action, metric choice (including a documented equivalent), date range, and grouping.
For clarification and unsupported responses, it checks that a reason is present;
a human should review whether that reason is sound. It measures query planning,
not numerical answer accuracy, and needs neither API keys nor a live warehouse.
Record model/version, run date and response for each comparison. This initial
12-question benchmark is illustrative, not a statistical estimate of reliability.

CI verifies the model grain, null constraints, reconciliation to source mart
totals and live MetricFlow queries. The new definitions are isolated in BigQuery
evaluation datasets; no deployment to the portfolio MCP or dashboard datasets.

