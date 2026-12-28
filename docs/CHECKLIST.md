# Dumroo Problem 3 review

| Requirement | Evidence |
|---|---|
| Reusable four-file import | Run the README build command with the folder containing the CSVs. The pipeline checks headers and publishes one SQLite database after reconciliation. |
| Record every removal | The private audit ledger links each rejection or duplicate to an opaque source locator and reason. [EDA](EDA.md) reports the totals and transformations. |
| Normalize and validate | [Rules](../README.md) cover calendar days, optional blanks, generic ingredients, units, duplicates and patient references. |
| Stable pseudonyms | [Normalization helpers](../clinivault/normalize.py) generate field-specific keyed tokens. Keep the local key private and reuse it across builds. |
| Research question | [Verification](TEST_RESULTS.md) compares the raw files with the database. Both give 66 unique patients. The first metformin day determines age. Diagnosis may occur anytime. HbA1c must exceed 5.7% on a later written day. |
| Count API | [Query code](../clinivault/query.py) supports diagnosis, drug and lab filters. Counts below ten are withheld. [Design](DESIGN.md) discusses overlapping queries and remaining limits. |
| Bad inputs and demo | Open [the snapshot](index.html) locally. Run python -m clinivault demo to reproduce the synthetic tests. See [demo notes](DEMO.md). |
| One-page submission | [Design and AI log](CliniVault-Design-and-AI-Log.pdf) describes decisions, omissions, limitations and corrections. |
| Optional bonuses | The --shift-dates build preserves the benchmark. Coverage and exclusion summaries show researchers how cleaning affects the dataset. |

The snapshot displays precomputed aggregates. It does not execute SQL. Run the local API for a new research question. Use only the supplied synthetic files and synthetic fixtures.
