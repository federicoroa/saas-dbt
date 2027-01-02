# Harder cross-layer benchmark

Nine questions, using the same synthetic datasets and existing customer-month
mart. Three conditional metrics reuse previously modeled revenue, payments and
activity columns. No new physical models or columns are required.

- Cross-fact measures: customer-level engagement versus revenue and payment amounts.
- Date roles: March payment date versus February subscription start date.
- Non-additive metrics: distinct customers across three months, not sums of counts.
- Historical attributes: current tier and subscription plan are not historical
  customer-level tier.
- Ambiguity: engagement by event volume versus days, collections versus MRR.

Each mode gets the same questions; supported coverage differs. Seven numeric
questions are answerable in raw SQL, six in the curated mart, four in MetricFlow.
Six questions share the same expected action across all three modes. Report
coverage separately from overall and common-case decision accuracy, rather than
penalizing a correct unsupported response. Conditional semantic metrics establish
coverage for this exercise, not a general advantage over arbitrary SQL.

Use a fresh conversation for each of the three prompt files, with the same model
and no tools. Keep cases.json, reference.sql and reviewed responses out of the
tested chat. Record model/version and run date; no results are claimed yet.

CI executes independent staging reference queries and checks the four supported
MetricFlow reference plans. Review candidate SQL manually before committing files
as reviewed_raw.json or reviewed_mart.json; the same defense-in-depth dry-run
restrictions as the earlier comparison apply. Semantic decisions can be saved
as reviewed_semantic.json. CI evaluates each provided response and displays scores
in its summary. Reasons require human review, and numerical agreement alone
does not guarantee equivalent logic.

This is intentionally a small scenario-based benchmark, not a general model
accuracy estimate. The earlier prompts and their 26/30-metric catalogs remain
unchanged for reproducibility.
