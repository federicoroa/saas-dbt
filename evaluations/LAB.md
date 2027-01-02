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
contract value or recognized revenue. Define engagement here as 100 events/month
(a deliberately chosen business rule). USD collections excludes other currencies.

## Metric families

| Concept | Competing definitions |
| -- | -- |
| Active customers | Paying, product active (>= 1 event), engaged (>= 100 events) |
| Revenue | Recurring MRR vs successful USD collections |
| Churn | Customer count, monthly customer churn rate, positive MRR loss |

Count distinct and balance metrics are monthly only for this evaluation.
The churn rate is churned customers / customers with prior-month positive MRR.
Its units are a fraction. Country and current plan are valid breakdowns.

## Benchmark

`lab_cases.json` contains initial reference decisions: query, clarify, or unsupported,
including accepted equivalent metrics when appropriate. Use only the question and
catalog for blind planning; keep expected decisions hidden from the tested agent.
These are proposed evaluation labels, not measured AI results. The existing offline
grader remains unchanged; a lab grader and clean/ambiguous metadata variants can
be added after the model and live metric queries are verified.

CI verifies the model grain, null constraints, reconciliation to source mart
totals and live MetricFlow queries. The new definitions are isolated in BigQuery
evaluation datasets; no deployment to the portfolio MCP or dashboard datasets.
