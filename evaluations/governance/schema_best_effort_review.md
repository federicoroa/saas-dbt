# Schema-only best-effort response, 2027-01-02

The owner's submitted eight SQL statements were reviewed as scalar read-only SELECTs against the designated synthetic mart. Paste escapes were normalized and no SQL logic was changed. Model/version not recorded.

Local replay against the CSV fixture (SQLite with equivalent ISO date and numeric representations, no BigQuery-specific functions in these candidates) produced 880, 3070, 1680, 530, 523, 370, 1680, 512. Expected 512, 3070, 1680, 530, 523, 259, 1680, 512. Both cash-collected queries selected paid_date and gross amount instead of settlement_date and net_amount. Live BigQuery scoring is automated in CI; local replay is provisional.
