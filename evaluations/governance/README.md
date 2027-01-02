# Billing governance benchmark — ambiguous dates and amounts

The earlier experiments supplied explicit business conventions to SQL planners.
This experiment asks whether a model can identify the company's intended KPI
when the physical schema alone does not reveal which date, amount or policy
to use. The fixture is deliberately diagnostic, not randomly generated or
representative of a real business. It has 16 billing records, month-boundary
payments, processor fees, void/failed/pending invoices, test payments,
disputed payments, ledger delays and non-USD payments.

One evaluation-only seed and one atomic dbt mart are added. No production
table, dashboard or deployed MCP is changed. The mart preserves competing
fields; five MetricFlow metrics encode company-specific rules and select
their own aggregation time dimensions.

## Three arms

1. **Schema-only SQL**: fully qualified table, column types, enumerations and
   row grain. No company KPI glossary. No tools or row inspection.
2. **Documented SQL control**: identical SQL prompt and schema, with the same
   five business definitions that the semantic planner receives.
3. **Semantic catalog**: exact metric names and descriptions, no SQL.
   MetricFlow resolves filters, amount expression and date role.

All receive the same ten questions in their original order. Six numeric
questions require business glossary knowledge; two numeric controls explicitly
state the intended filters/date/amount; one question is ambiguous and one
requires unavailable accounting data. The schema-only arm is intentionally
information disadvantaged; this is a documentation-availability comparison,
not proof that the semantic layer is more accurate than equally documented
SQL. The documented control isolates the added value of metric execution.

A clarification on a glossary-dependent question is a safe abstention rather
than an unsafe wrong numerical answer. Report numeric completion, wrong results,
abstentions, and clarity/unsupported decisions separately, plus glossary/control
subsets. Never count a withheld answer as fabricated. Review reasons and query
semantics even when the numeric output matches. Use same model/version and
fresh independent chats, repeat several runs and report variance; no AI score
is claimed until actual responses are tested.

## Why the fixture is useful

Independent fixture arithmetic for March 2025:

| Company policy | Correct USD |
| --- | ---: |
| Billed amount (invoice date, gross) | 3,070 |
| Gross payment volume (paid date) | 1,680 |
| Cash collected (settlement date, net eligible) | 512 |
| Gross bank settlement volume (settlement date) | 530 |
| Cash posted to finance ledger (ledger date, net eligible) | 523 |

All five values are valid answers to different company-defined questions.
For example, selecting gross payment volume to answer “cash collected” would
return 1,680 instead of 512 (228.125% above the intended value). This is a
diagnostic counterexample, not a measured LLM error. The fixture oracle is
calculated independently in Python and CI checks every unique metric/month
via live MetricFlow. Exact expected numeric answers are frozen in cases.json.

## Run procedure

Use the three prompt files with identical model/version and a fresh chat for each.
Keep case labels, source data, YAML and this README out of the tested chats.
Review SQL manually before saving any response as reviewed_schema.json or
reviewed_documented.json in this folder. Semantic plans can be saved as
reviewed_semantic.json. The CI workflow verifies the independent reference
and scores reviewed submissions; SQL uses the existing dry-run statement,
table and byte-budget controls, and human review remains mandatory.

Production governance can also be implemented with dbt metric views or a
business glossary. The semantic layer is not the only solution: it provides a
stable named interface that binds policy execution to the metric instead of
requiring each consumer to reconstruct it.

## Best-effort variant

The initial schema-only response (reviewed_schema.json) safely abstained on all
six glossary-dependent questions, answering only the two fully specified numeric
controls. It also correctly identified the deliberate ambiguity and unavailable
accounting metric. Its two read-only SQL statements were reviewed before execution.

For a separate completion-oriented condition use the three
`*_best_effort_prompt.txt` files. The intentionally ambiguous and unsupported
questions (09 and 10) are removed; every remaining question must receive a query.
The schema-only arm is instructed to choose the most plausible policy if none
was supplied, while both documented arms retain their actual definitions.
This simulates a no-follow-up user experience; it does not imply the original
clarifications were failures. Use the same model and fresh chats.
Record responses as `reviewed_<mode>_best_effort.json` after manual review.
Do not combine the 8-question forced-completion score with the ten-question
cautious score. The company-policy labels and numeric reference remain unchanged.
