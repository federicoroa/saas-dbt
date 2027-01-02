# Do governed semantic metrics improve AI-generated analytics?

## Experiment
A controlled, executable comparison using dbt, BigQuery, MetricFlow and Qwen2.5-Coder 7B (Ollama, CPU, temperature 0, seed 42). Forty synthetic company questions were submitted in identical five-question batches across schema-only SQL, SQL with the same business glossary, and governed metric plans. The structured-output envelope was enforced for every arm after an initial format-compliance pilot. The question set, generated candidates, and source-based reference validation are versioned. No paid LLM inference was used.

## Results
| Approach | Correct/40 | Accuracy | Executed | Silent numerical errors | Failed/rejected |
|---|---:|---:|---:|---:|---:|
| Schema-only SQL | 8 | 20% | 26 | 18 | 14 |
| Documented SQL | 20 | 50% | 32 | 12 | 8 |
| MetricFlow plans | 35 | 87.5% | 37 | 2 | 3 |

MetricFlow improved accuracy over documented SQL by 37.5 percentage points (15 more correct answers). The overall silent-error rate fell from 30% to 5% (12/40 to 2/40); conditional on successful execution, it fell from 37.5% to 5.4% (12/32 to 2/37). All 35 numerically correct semantic answers also matched the exact reference plan.

| Domain | Questions | Schema SQL correct | Documented SQL correct | Semantic correct |
|---|---:|---:|---:|---:|
| billing | 10 | 0 | 8 | 10 |
| subscription | 8 | 3 | 3 | 6 |
| engagement | 6 | 2 | 4 | 4 |
| payment | 4 | 0 | 0 | 4 |
| churn | 6 | 3 | 4 | 5 |
| cross_domain | 6 | 0 | 1 | 6 |

## What failed
- Q03, cash collected in March: schema-only SQL selected recorded customer payments from the wrong fact, returning 725342.90 USD rather than 55425 USD. Documented SQL and MetricFlow matched the reference.
- Q01, billed amount: documented SQL wrongly applied successful-payment and dispute exclusions to invoiced amounts, returning 56889 USD rather than 66575 USD. Semantic metric selection preserved the correct invoice policy.
- Q10, product active customers: documented SQL applied a volume-engagement threshold instead of activity, returning 568 rather than 1224.
- Q13, successful customer payment revenue: documented SQL selected the separate finance settlement domain, returning 55425 rather than 710732.65 USD.
- Q17, churn rate: documented SQL used a starting-customer denominator based on a nonexistent 'start' movement status and failed execution; the governed ratio returned the reference fraction.
- Semantic errors remain: Q11 and Q12 selected revenue metrics rather than customer-count metrics. Q27 and Q29 used single-day dates despite a full-month contract; Q37 hallucinated the metric ID. The last three were rejected. Deterministic execution does not make the LLM planner deterministic.

## Semantic planner failure analysis

All five failed semantic cases originated in the generated plan, not in the governed calculation. Two executed valid but incorrect metrics; three were rejected before a value was returned.

| Case | Expected | Generated / outcome |
|---|---|---|
| Q11 | `lab_engaged_customers` (568 customers) | `lab_collected_revenue_engaged_usd` ($295,910.90) |
| Q12 | `lab_engaged_customers_by_days` (0 customers) | `lab_collected_revenue_month_end_payers_usd` ($710,732.65) |
| Q27 | February 2025 month-end paying customers | Correct metric; February 28 to February 28 instead of February 1–28; rejected |
| Q29 | March 2025 closing MRR | Correct metric; March 31 to March 31 instead of March 1–31; rejected |
| Q37 | `lab_customer_churn_rate` | Invented `lab_churn_customer_rate`; rejected |

Documented SQL correctly answered Q11 and Q12. Only one of four same-month paraphrase pairs yielded consistent successful semantic results (Q03/Q23); Q11/Q31 both executed but disagreed, and Q09/Q29 and Q17/Q37 included a rejected plan. This is a remaining intent-recognition and query-contract problem, not a reason to alter the modeled business definitions.

Potential improvements (not implemented or evaluated in this run):
- Constrain metric identifiers dynamically to the catalog using a JSON Schema enum.
- Normalize unambiguous month-end snapshot requests to full calendar-month intervals in the planner boundary; do not silently expand genuinely partial-period questions.
- Introduce result-type metadata (count, currency, ratio) and compare with interpreted question intent; valid metric IDs alone cannot prevent incorrect selection.

If the date and identifier corrections were successful on these three observed cases, the historical score would hypothetically become 38/40 (95%). This is not a measured improvement. Preserve the baseline and rerun before claiming any gain.

## Limitations
This is one small open-weight model, one run, and a handcrafted synthetic dataset. The forty questions reuse twenty metric definitions and include four same-month paraphrase pairs, so they are not independent observations. Several zero or coincidentally equal results can conceal logic errors. SQL is scored end-to-end under a restrictive read-only gate and may fail on otherwise repairable syntax or unsupported constructs; no automatic repair was allowed. The semantic interface provides a curated catalog of the available metrics and rejects invalid date/metric plans; this benchmark measures the complete interface, not a universal superiority claim about LLMs. The prompt glossary is shared, but the input representation is naturally different. It is not a claim that semantic execution is inherently more accurate than correctly authored SQL. In an earlier eight-question experiment both documented SQL and governed plans scored 100%. Repeat with a stronger independently run model before making broader claims.

## Reproducibility
- [Question set](cases.json)
- [Exact candidates and token metadata](qwen_v2_candidates.json)
- [Executed scores per question](qwen_v2_scores.json)
- [Inference workflow run](https://github.com/federicoroa/saas-dbt/actions/runs/53278556505)
- [Authorized warehouse scoring run, including dbt regression checks](https://github.com/federicoroa/saas-dbt/actions/runs/53299106686)
- [Original pilot and format issue](qwen_v1_review.md)
- [Evaluation documentation](README.md)

Next: replicate with a stronger model under identical conditions, with explicit paid-inference approval if required.
