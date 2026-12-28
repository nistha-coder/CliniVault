# Code walkthrough — explain the implementation yourself

## Execution order

1. `python -m clinivault build --data ...` enters `main()` in `__main__.py`. argparse requires a directory parameter because the judges may supply a new cohort.
2. `build(data_dir, db_path, key_path, ...)` creates a disposable staging database. `data_dir` is input, `db_path` is the published private store, `key_path` controls stable pseudonyms, and optional catalogs extend reviewed schema metadata. A `progress` callback prints safe row totals. The CSV directory is never modified.
3. `process(con, key, table, r, patient_map, units, drugs)` validates and inserts one row. Here `con` is the SQLite connection, `key` is the private HMAC secret, `table` comes from a fixed list, `r` is the current row, the patient map checks foreign keys, and catalogs are trusted mappings. `BadRow(reason)` stops processing a row before it enters clinical tables.
4. `audit_log` records the source file, HMAC row token, action and reason. Each rejected/duplicate input is counted exactly once; multiple successful transformations can affect the same accepted row.
5. The database is checked and renamed. Re-running with the same key yields stable tokens, independent of the database filename.
6. Query functions accept the DB and a structured dictionary. The query builder returns a parameterized SQL statement plus the arguments; no raw SQL API is exposed. `count()` applies `suppress()` before anything is returned.
7. `normalized_profile()` computes group summaries, and `raw_profile()` independently scans CSVs for exact duplicates and blanks. The browser fetches JSON and displays only aggregates.

## Why the key parameters have these values

| Parameter / rule | Value | Reason |
|---|---|---|
| Database | SQLite | One store, transactions, indexes, FK checks, no network dependency |
| HMAC secret | 32 random bytes | 256-bit secret; not derived from guessable user fields |
| Token | First 32 hex characters (128 bits) | Stable, compact surrogate; negligible accidental collision risk for 3,539 patients / ~2 million events |
| Token namespace | patient/name/address/etc. | The same raw string used in different contexts cannot be linked across unrelated fields |
| Cache | 64 MiB | Bounded working memory for streaming import; can tune upward locally if storage is slow |
| Event comparison | ISO YYYY-MM-DD text | Lexicographic ordering matches calendar-day ordering |
| Diagnosis code | 44054006 | Explicit challenge criterion, diagnosis at any time |
| Lab code and unit | 4548-4, % | Explicit challenge criterion; never equate it with an arbitrary numeric result |
| Age | ≥ 18 | Benchmark age at first metformin, not age at lab/current date |
| Lab threshold | > 5.7 | Strict comparison; exact 5.7 does not qualify |
| Temporal test | lab_date > first_date | Excludes tests on the same written calendar day, regardless of time zone |
| Cohort threshold | 10 | Assignment's minimum disclosure threshold; 0–9 are all withheld |
| Request limit | 4,096 bytes | The allowed fields fit easily; large requests are unnecessary |
| Server binding | 127.0.0.1 | Demo only; avoids intentionally exposing a service to the network |
| Transaction staging | DB .building file | Failed import should not overwrite previous good output |
| Index timing | After inserts | Avoid updating analytical indexes on every row during import |

## SQL logic in plain language

```sql
WITH first_drug AS (
  SELECT patient_id, MIN(start_date) AS first_date
  FROM drug_ingredients
  WHERE ingredient = ?
  GROUP BY patient_id
)
SELECT COUNT(*)
FROM patients p
JOIN first_drug d ON d.patient_id = p.patient_id
WHERE age_on_first_drug >= ?
  AND EXISTS (...matching diagnosis for this patient...)
  AND EXISTS (...matching laboratory result after d.first_date...);
```

This is explanatory pseudocode; new builds compute age on each original prescription date. SQL checks that age on the earliest matching day. Older unshifted databases use a year and month/day comparison. Patient IDs and codes are never embedded as individual values in source. The research codes/threshold are configuration for the required benchmark, not a precomputed answer. When you change a threshold or drug in the UI, the API recomputes the SQL.

## Live change to demonstrate

Change the benchmark threshold from 5.7 to 6.5 in the dashboard, or change the generic drug to another catalog ingredient and turn off lab chronology to explore a new question. Do not alter the source just to obtain a particular count. A future request can be expressed with the same criteria.

## Deliberately not implemented

No raw record view, arbitrary SQL, AI agent, public cloud deployment, prod authorization or formal privacy guarantee. The goal is a deterministic, testable local research pipeline, not a chatbot or diagnosis product.
