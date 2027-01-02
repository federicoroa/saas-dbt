# Reviewed candidate run

Candidate responses supplied by the owner on 2027-01-02. The exact SQL and
clarification text are preserved; only markdown/paste escapes were removed.
Model/vendor/version not recorded. Results are exploratory, not a statistical
estimate. All 18 SQL statements were manually reviewed as read-only SELECTs
against the intended synthetic tables before enabling CI execution.

Raw queries 03 and 09 filter positive usage records, whereas the reference
first aggregates records per customer, date and feature. They may agree on
this dataset but are not equivalent in general if negative adjustments exist.
No query was repaired to match the expected answers.

SQL length is 3065 characters for nine raw queries and 1442 for nine mart queries
(excludes clarification text and JSON wrapper). Length is a descriptive measure
of query verbosity, not a reliability or performance metric.
