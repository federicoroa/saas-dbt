# Candidate run, 2027-01-02

The owner supplied three responses. Model name/version unrecorded. Paste
escaping removed; query logic, clarification text and metric plans preserved.
All 12 submitted SQL queries were reviewed as read-only SELECTs over expected
synthetic datasets before execution.

Strict scoring retains the original benchmark key. Two decisions merit separate
human review: raw Q09 asks whether recurring contract value means MRR, ARR or
remaining value (a defensible clarification despite the expected snapshot query).
Semantic Q08 proposes an ungrouped portfolio_active_customers query over Q1;
the original key says unsupported. A separate post-hoc CLI execution checks
whether this precise proposal returns the reference value. The deployed MCP
requires nonempty group_by, so passing the CLI check does not establish MCP
support. No labels are silently changed.

The raw Q02 subscription-level sum might diverge from the customer-level positive
overlap convention if negative/nonpositive customer balances are present.
SQL length across six queries: raw 3666 chars vs mart 1062 chars, but the raw
and mart question coverage differs, so not a controlled length comparison.
