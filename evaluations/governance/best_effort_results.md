# Billing governance benchmark — best effort (2027-01-02)

## Setup
Three independently submitted responses to eight identical questions on a 16-row synthetic billing fixture: schema-only SQL, SQL with the company glossary, and governed metric plans. All requests required a query without clarification. Model/version and sampling settings were not recorded. Six questions used business terminology; two fully specified the logic.

## Results
| Mode | Correct | Accuracy | Glossary questions | Explicit controls |
|---|---:|---:|---:|---:|
| Schema-only SQL | 6/8 | 75% | 4/6 | 2/2 |
| Documented SQL | 8/8 | 100% | 6/6 | 2/2 |
| Semantic plans | 8/8 | 100% | 6/6 | 2/2 |

| ID | Expected USD | Schema-only SQL | Documented SQL | Semantic plan matches reference |
|---|---:|---:|---:|---|
| 01 | 512 | 880 | 512 | Yes |
| 02 | 3070 | 3070 | 3070 | Yes |
| 03 | 1680 | 1680 | 1680 | Yes |
| 04 | 530 | 530 | 530 | Yes |
| 05 | 523 | 523 | 523 | Yes |
| 06 | 259 | 370 | 259 | Yes |
| 07 | 1680 | 1680 | 1680 | Yes |
| 08 | 512 | 512 | 512 | Yes |

SQL values were reproduced locally with SQLite using equivalent date literals and integer/boolean representations of the synthetic fixture. Semantic plans were compared with the expected metric and date grain; the metric/date results were independently validated in BigQuery via MetricFlow in an earlier CI run. Live BigQuery execution of the submitted SQL is automated in CI; this review does not claim that the latest run has completed. Only transport escapes were normalized.

## Interpretation
The schema-only planner used gross amount by paid date for cash collected instead of net amount by settlement date, overstating March by 71.9% and February by 42.9%. Both errors repeat the same conceptual mistake. Documented SQL corrected the error, as did the semantic planner.

This controlled illustration supports the importance of explicitly supplying business definitions. The semantic layer additionally centralizes and executes the definitions without reconstructing SQL for each question. It does not demonstrate higher accuracy than equally documented Text-to-SQL. The sample is small, handcrafted, synthetic, and contains repeated metrics across questions; it is not an estimate of general model accuracy.
