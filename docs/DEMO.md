# Short demo and finalist preparation

## Suggested 2–3 minute recording

1. **Problem (15 seconds):** “CliniVault converts the provided synthetic patient, diagnosis, medication and observation CSVs into a private, validated research dataset. Researchers receive counts, never individual records.”
2. **Build and explain (30 seconds):** open the terminal and run `python -m clinivault build --data "data/coherent-clinical-data-csv"`. If already built, show its saved terminal output from your own build. Explain input reconciliation: accepted + duplicates + rejected = input. Highlight unit conversion and opaque audit rows.
3. **Research question (30 seconds):** run `python -m clinivault query`, then `python -m clinivault verify --data "data/coherent-clinical-data-csv"`. Open the local dashboard. Show that the benchmark includes exact age at first metformin, diagnosis at any date, and HbA1c > 5.7% strictly later by calendar day.
4. **Bad inputs (35 seconds):** execute `python -m clinivault demo`. Point out the named test results: wrong HbA1c unit, invalid calendar date, orphan patient ID, NaN, same-day test, birthday boundary, and malicious patient-ID query. Show the quality audit in the UI.
5. **Privacy (20 seconds):** run another query with a very restrictive threshold (e.g. 1,000 for HbA1c) and observe the withheld count rather than the true number. Explain the HMAC secret, suppression, and the differencing attack limitation.
6. **Wrap-up (15 seconds):** show `--shift-dates` and explain why age is computed before shifting, reviewed unit catalog, and the independent cross-check. Do not display the SQLite tables, raw CSVs, secret, or identifiers in the recording.

## Expected fixture behavior (not the real benchmark)

| Test | Artificial bad input | Expected behavior |
|---|---|---|
| Wrong lab unit | HbA1c with mg/dL | Audit: wrong_lab_unit, rejected |
| Impossible date | 2020-02-30 | Audit: invalid_date, rejected |
| Unknown patient | Nonexistent invented patient ID | Audit: unknown_patient, rejected |
| Nonfinite numeric | NaN | Audit: invalid_numeric_value, rejected |
| Ambiguous units | Indexed eGFR code with plain mL/min | Audit: wrong_lab_unit, rejected |
| Duplicate | Exact duplicated lab row | Audit: duplicate_normalized_record |
| Valid conversion | Globulin 3 g/dL | Stored as 30 g/L |
| Query to identify someone | patient_id field | HTTP 400, no count |
| Small cohort | One matching synthetic globulin patient | Suppressed, no number |
| SQL injection | SQL fragment in SNOMED field | Rejected before SQL executes |
| Birthday | Adult turns 18 on first prescription | Included |
| Same-day and threshold | Same day or exactly 5.7% | Excluded |

## Questions a judge might ask

- **Why not join every table directly?** Many-to-many joins inflate counts. First-drug CTE + correlated EXISTS + one patient table row is naturally distinct.
- **Why not `age = start_year - birth_year`?** It incorrectly includes someone one day before their 18th birthday.
- **Why SHA plus a secret?** Unkeyed hashes of predictable IDs allow guessing; HMAC adds a secret and domain separation. Same key means stable joins.
- **Why a database, not four DataFrames?** One private store, constraints/indexes, streaming input, reusable structured queries.
- **Why not change units automatically?** Values are meaningful only in context of a code. Convert explicit equivalents; reject ambiguous units.
- **Why count suppression instead of returning zero?** Zero reveals exact membership absence; every count below ten receives the same response.
- **What would you add next?** Auth, role-based authorization, encrypted storage, query-budget and overlap protections, broader validated vocabularies, and formal privacy evaluation.
