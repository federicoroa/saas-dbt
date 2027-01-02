# Reproducible AI analytics evaluation (40 questions)

The SaaS project is a dimensional analytics project first. This experiment consumes
the same analytics marts, rather than constructing confusing evaluation-only columns.

## Data and modeling

- `fct_billing_records`: invoice lifecycle fact, one invoice with at most one
  successful payment. Source currency, created/issued/due/paid/settled/posted dates,
  amount, processing fee and net amount, dispute/test flags, payment method and
  operational time-to-payment/settlement/ledger measures. Useful independently for
  finance, payment operations, reconciliation and billing reporting. 720 synthetic
  records for 2025, with natural cross-month processing delays. Regenerate with
  `python scripts/generate_billing_lifecycle.py`; deterministic seed and integrity
  tests. Account IDs belong to this separate billing source and cannot be mapped to
  legacy customers. No payment retries, partial payments, FX, chargeback ledger,
  or revenue recognition are modeled; do not claim otherwise.
- `fct_customer_month`: reusable customer-month mart from existing subscription,
  product usage, payment, and customer sources. Overlap vs month-end MRR, opening
  balance, activity volume vs frequency, payment status, churn and cross-domain
  analytics. Aggregate each source before joining; current customer country/tier
  are not historical attributes. Old `fct_eval_customer_month` remains a compatibility
  relation. Existing legacy metrics and evaluation fixture are preserved. The existing
  customer-month semantic model now points to the canonical fact; legacy metric names
  remain for compatibility. Billing lifecycle metrics are separately named `finance_*`.

## Experimental design

40 questions, 20 governed metrics across six categories and February/March 2025.
Four same-month paraphrase pairs test consistency. All questions are intentionally
answerable; forced best-effort interpretation measures silent errors, not safe
abstention. The three arms get identical question batches:
1. Schema-only Text-to-SQL against the physical marts.
2. Same schema plus identical business definitions from the semantic catalog.
3. MetricFlow planner, selecting metric/grain/date instead of writing SQL.

The finance source oracle uses independent Python Decimal calculations over the CSV.
The customer oracle is an independent BigQuery SQL query against staging, not the
semantic YAML or target marts. CI compares every question's reference to **executed**
MetricFlow queries. The previous eight-question billing experiment remains separate.

Candidate scoring measures numeric accuracy, execution success, silent error rate,
exact semantic plans and paraphrase consistency. Amount tolerance is $0.01;
rate tolerance 1e-6; counts exact. Semantic values are from actual MetricFlow queries
cached by metric/month during scoring (not from answer keys). Scoring timing is
not comparable to end-to-end warehouse latency because those values are reused.
Semantic plans outside this finite catalog/month scope are rejected. SQL is
restricted to one scalar SELECT, allowlisted relations and vetted built-in functions;
SQLGlot syntax gate + BigQuery dry run + per-query byte cap. The gate is conservative,
not a security sandbox; use least-privilege read-only credentials, never production
or sensitive datasets. A valid but disallowed SQL expression is an execution failure.
SQL and semantic coverage in this suite is intentionally 40/40 by design;
unsupported requests are studied in earlier suites.

## Run it without copying prompts

From repository root, with existing dbt/MetricFlow environment:

```bash
# Default: offline dry run. No network, no key, no inference.
python -m evaluations.run_expanded generate --provider ollama --model YOUR_LOCAL_MODEL
# Local Ollama must be running on the machine executing this command.
python -m evaluations.run_expanded generate --provider ollama --model YOUR_LOCAL_MODEL --run
# Score all three saved arms using existing isolated BigQuery connection.
pip install -r evaluations/expanded/requirements.txt
DBT_PROFILES_DIR=ci python -m evaluations.run_expanded score .eval-results/candidates.json --execute
```

Optional OpenAI Chat Completions backend:
```bash
# Substitute an accessible compatible model and its current per-million-token prices.
# Values below are illustrative placeholders, NOT a price quote.
python -m evaluations.run_expanded generate --provider openai --model YOUR_MODEL \
  --input-price 1 --output-price 4 --budget-usd 0.50
# Only after approving inference spend, set OPENAI_API_KEY securely and add:
# --run --allow-paid
```

Defaults: 5 questions per batch, 8 batches per arm, 24 total requests; output
cap 3,000 tokens/batch. Cache keys include model, provider, output cap and exact
prompt. Repeated runs reuse completed responses, no automatic retry. A budget
preflight reserves conservative UTF-8 bytes + framing and maximum output tokens,
using the user-supplied current prices; max calls and output tokens are separately
bounded. This is an estimated per-run ceiling, not a provider billing guarantee
(price/model changes, taxes, tokenization and other fees may differ); set account
limits as appropriate. Cache usage metadata records provider model, token counts
and elapsed inference time. No secrets saved. Results and cache are gitignored.

CI runs offline test/mocked inference, dry-run planning, dbt builds and live
reference verification; it never invokes either inference provider. BigQuery
compute may incur charges under the existing project; SQL execution uses the
existing 1 GB per-query byte limit. MetricFlow uses the CI profile. No API key is
required in GitHub. No actual model accuracy is claimed until a real inference
run has been scored. The 40-case suite is synthetic, reuses metrics and is not
an independent sample of real-world questions. Equal documented SQL performance
would be a legitimate outcome.

## First inference run: local open-weight benchmark (2027-01-02)

The opt-in `.github/workflows/ollama-benchmark.yml` uses a standard Linux CPU
GitHub-hosted runner on this public repository; the job refuses private repositories.
It runs Qwen2.5-Coder 7B using an Ollama Docker image, records the image digest,
model manifest and version in logs, then stops the container before authenticating
to the isolated BigQuery scoring environment. No LLM API secrets, paid inference
providers, larger runners, or uploaded artifacts are involved. Model/engine tags
can change; the recorded digests identify the actual run. BigQuery scoring uses
the existing compute budget, as in normal CI. Trigger only by an explicit change
to `evaluations/expanded/ollama-run-request.txt`; ordinary pushes do not start it.
The malformed-output recording option preserves valid per-question objects when
possible and scores missing/malformed answers as failures without retrying.

A first cloud comparison is prepared but not authorized for paid execution:
`gpt-6-luna` ($0.10 input and $0.50 output per million tokens, standard rates
checked 2027-01-02), with a conservative full-run reservation of $0.0472936
(24 requests, 3,000 output tokens maximum each). `gpt-6.1-terra` ($1/$5)
is an optional stronger baseline at $0.472936 reserved. These are dry-run
estimates, not invoices. See https://developers.openai.com/api/docs/models/gpt-6-luna
and https://developers.openai.com/api/docs/models/gpt-6.1-terra. The Ollama
run has no LLM API charge; standard GitHub hosted runner compute is free for
public repositories (https://docs.github.com/en/actions/concepts/billing-and-usage).

### Follow-up pilot: structured output

The first free run revealed unkeyed response objects; see [pilot review](qwen_v1_review.md) and [raw recovered candidates](qwen_v1_candidates.json). The revised run uses the identical model and five-question batches but explicitly specifies the outer ID mapping and applies a JSON Schema output envelope (required question IDs and per-arm plan shape; no correct logic or metric names are encoded). It runs the three arms on separate standard public CPU runners; no warehouse credentials are provided to the inference workflow. The existing authorized CI workflow remains the route for warehouse scoring of recovered outputs. No paid inference occurs.
