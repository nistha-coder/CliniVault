# Exploratory data analysis — supplied synthetic dataset

This report is generated from actual CSV inspection and the normalized SQLite database. It contains no patient records, original identifiers or per-row audit tokens. Reproduce using `python -m clinivault eda --data "data/coherent-clinical-data-csv"`.

## 1. Dataset dimensions and reconciliation

Input: **1,891,032 rows** across four files (340.9 MB uncompressed). Kept: **1,874,967 (99.15%)**. Removed duplicates: **1,355**. Rejected/quarantined: **14,710**. Every excluded record has an audit reason.

| Source | Raw rows | Exact raw duplicates | Accepted | Normalized duplicates | Rejected |
|---|---:|---:|---:|---:|---:|
| patients.csv | 3,539 | 0 | 3,539 | 0 | 0 |
| conditions.csv | 35,874 | 0 | 35,874 | 0 | 0 |
| medications.csv | 371,210 | 0 | 371,074 | 66 | 70 |
| observations.csv | 1,480,409 | 1,249 | 1,464,480 | 1,289 | 14,640 |

Normalized duplicates can exceed exact source duplicates because different raw timestamps, descriptions or omitted metadata can map to the same retained clinical event. The 3 named outcome measures DALY/QALY/QOLS are accepted as catalogued codes, rather than discarded for not matching LOINC syntax.

## 2. Missingness and date formats

| Table | Blank field | Blank rows | Percent of input |
|---|---|---:|---:|
| patients | SUFFIX | 3,477 | 98.25% |
| patients | MAIDEN | 2,424 | 68.49% |
| patients | DEATHDATE | 2,000 | 56.51% |
| patients | ZIP | 1,660 | 46.91% |
| patients | MARITAL | 292 | 8.25% |
| patients | PASSPORT | 104 | 2.94% |
| patients | PREFIX | 60 | 1.70% |
| patients | DRIVERS | 55 | 1.55% |
| conditions | STOP | 22,007 | 61.35% |
| medications | REASONCODE | 83,270 | 22.43% |
| medications | REASONDESCRIPTION | 83,270 | 22.43% |
| medications | STOP | 11,819 | 3.18% |
| observations | ENCOUNTER | 69,531 | 4.70% |
| observations | UNITS | 51,831 | 3.50% |

Most blanks are legitimate optional fields (stop/death date, observation encounter, some identifier fields); preserve missingness rather than inventing data. All clinical patient references were checked. Reasons for unused prescription indication and cost fields are discussed in the design note.

| Table | Date-only fields | Timestamp or other | Distinct clinical codes |
|---|---:|---:|---:|
| patients | 5,078 | 0 | — |
| conditions | 49,741 | 0 | 152 |
| medications | 0 | 730,601 | 161 |
| observations | 0 | 1,480,409 | 155 |

Date counts refer to populated date fields, not rows. Conditions and patient birth/death fields use YYYY-MM-DD. All input prescription and observation timestamps are normalized to the written calendar date. The raw observation scan identified 1,372,101 numeric and 108,308 text observations. Input HbA1c has 31,234 rows in %.

## 3. Unit consistency and rejection reasons

Five observation codes have mixed units:

| Code | Observed units | Rule |
|---|---|---|
| 10834-0 | g/L, g/dL | Convert g/dL to g/L (×10) |
| 6768-6 | U/L, [iU]/L | Convert equivalent units to U/L |
| 1742-6 | U/L, [iU]/L | Convert equivalent units to U/L |
| 1920-8 | U/L, [iU]/L | Convert equivalent units to U/L |
| 33914-3 | mL/min/{1.73_m2}, mL/min | Reject ambiguous plain mL/min; not equivalent without BSA |

| Source | Action | Reason | Rows |
|---|---|---|---:|
| medications | duplicate | duplicate_normalized_record | 66 |
| medications | rejected | stop_before_start | 70 |
| observations | duplicate | duplicate_normalized_record | 1,289 |
| observations | rejected | wrong_lab_unit | 14,640 |

### Accepted-row rule counts

A single accepted row may trigger multiple rules, so do not sum the transformations as removed records.

| Source | Rule | Rows affected |
|---|---|---:|
| patients | missing_death_retained | 2,000 |
| patients | patient_identifiers_tokenized | 3,539 |
| conditions | clinical_identifiers_tokenized | 35,874 |
| conditions | missing_stop_retained | 22,007 |
| medications | clinical_identifiers_tokenized | 371,074 |
| medications | drug_ingredients_normalized | 371,074 |
| medications | missing_stop_retained | 11,819 |
| medications | stop_timestamp_to_calendar_day | 359,255 |
| medications | timestamp_to_calendar_day | 371,074 |
| observations | clinical_identifiers_tokenized | 1,464,480 |
| observations | lab_unit_converted | 40 |
| observations | missing_encounter_retained | 69,531 |
| observations | text_value_tokenized | 108,308 |
| observations | timestamp_to_calendar_day | 1,464,480 |

## 4. Patient coverage and clinical patterns

These are counts of **distinct patients**, not event row counts. Groups smaller than ten are not reported. The dashboard provides horizontal bar charts.

| Table | Patients represented |
|---|---:|
| patients | 3,539 |
| conditions | 3,535 |
| medications | 3,447 |
| observations | 3,539 |

### Most common diagnosis codes

| Label | Unique patients |
|---|---:|
| 444814009 | 2,361 |
| 162864005 | 1,863 |
| 195662009 | 1,645 |
| 15777000 | 1,516 |
| 271737000 | 1,493 |
| 10509002 | 1,394 |
| 59621000 | 1,126 |
| 40055000 | 1,077 |
| 19169002 | 857 |
| 55822004 | 831 |

### Most common drug ingredients

| Label | Unique patients |
|---|---:|
| acetaminophen | 2,133 |
| simvastatin | 1,123 |
| naproxen | 1,106 |
| amlodipine | 925 |
| lisinopril | 830 |
| amoxicillin | 826 |
| clavulanate | 751 |
| clopidogrel | 714 |
| ibuprofen | 708 |
| nitroglycerin | 585 |

### Most common lab/outcome codes

| Label | Unique patients |
|---|---:|
| 72514-3 | 3,439 |
| 21000-5 | 3,420 |
| 29463-7 | 3,420 |
| 32207-3 | 3,420 |
| 32623-1 | 3,420 |
| 6690-2 | 3,420 |
| 718-7 | 3,420 |
| 72166-2 | 3,420 |
| 777-3 | 3,420 |
| 785-6 | 3,420 |

### Per-patient maximum HbA1c distribution

| Label | Unique patients |
|---|---:|
| ≤ 5.7% | 386 |
| >5.7–6.5% | 1,316 |
| >6.5–8% | 81 |

The HbA1c chart uses each person's maximum recorded numeric HbA1c to avoid over-weighting frequent testers. It is descriptive and not a clinical diagnostic or treatment rule. Missingness, measurement frequency and cohort selection may bias comparisons.

## 5. Required research question

| Cohort stage | Published patients |
|---|---:|
| Metformin users | 215 |
| Adults at first metformin | 215 |
| Adults with diabetes | 215 |
| Research cohort | 66 |

**Benchmark result: 66 unique patients.** The independent raw-CSV set calculation agreed with the SQL result. The raw reference calculation found 658 qualifying observation rows; counting rows instead of people would substantially overstate the cohort. Same-day observations are excluded and diagnosis date is unrestricted.

## 6. Quality implications and reproducibility

- Unit inconsistency is an explicit exclusion mechanism (review before general lab studies).
- Optional blanks should not be filled with invented dates or clinical values.
- The event-level medication and observation tables are one-to-many per patient: use first-drug selection and EXISTS when counting people.
- The database is a private pseudonymized store. The report exports aggregate rows only; no source records or keys are included.
- The statistical summary is dataset-specific; build and EDA commands recompute it for a different folder instead of using these documentation numbers.
- Source: MITRE Coherent Data Set, CC BY 4.0, as supplied with Dumroo Hackathon 2026. All data synthetic.
