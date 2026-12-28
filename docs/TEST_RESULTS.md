# Verification results (actual local execution)

A fresh Windows build with --shift-dates read 1,891,032 source records and retained 1,874,967. The audit recorded 1,355 duplicates and 14,710 rejections. All four tables reconciled and passed integrity checks. The independent source scan, the original unshifted database and the shifted build all returned 66 patients. Fixture tests also check each patient's date intervals across all four tables.

## Independent query cross-check

```json
{
  "raw_reference": {
    "status": "ok",
    "count": 66,
    "minimum_cohort": 10
  },
  "normalized": {
    "status": "ok",
    "count": 66,
    "minimum_cohort": 10
  },
  "agreement": true
}
```

## Automated test output

```text
test_api_endpoints (test_pipeline.TestPipeline.test_api_endpoints)
Test the HTTP server using a temporary local port. ... ok
test_blank_and_ragged_records_are_audited (test_pipeline.TestPipeline.test_blank_and_ragged_records_are_audited) ... ok
test_catalog_and_output_validation (test_pipeline.TestPipeline.test_catalog_and_output_validation) ... ok
test_catalogued_non_loinc_outcome_is_kept (test_pipeline.TestPipeline.test_catalogued_non_loinc_outcome_is_kept)
QALY is a valid catalogued clinical outcome. ... ok
test_dates_as_written_and_birthday (test_pipeline.TestPipeline.test_dates_as_written_and_birthday)
Verify calendar dates, exact age and invalid-date handling. ... ok
test_duplicate_audited_and_reconciled (test_pipeline.TestPipeline.test_duplicate_audited_and_reconciled)
Check duplicate detection, audit logs and row reconciliation. ... ok
test_failed_rebuild_keeps_published_database (test_pipeline.TestPipeline.test_failed_rebuild_keeps_published_database) ... ok
test_identifiers_tokenized_stable_and_joinable (test_pipeline.TestPipeline.test_identifiers_tokenized_stable_and_joinable)
Check privacy, table relationships and stable pseudonyms. ... ok
test_impossible_date_and_orphan_and_nonfinite (test_pipeline.TestPipeline.test_impossible_date_and_orphan_and_nonfinite)
Each intentionally invalid observation must be rejected. ... ok
test_patient_level_query_and_sql_injection_rejected (test_pipeline.TestPipeline.test_patient_level_query_and_sql_injection_rejected)
Disallow patient-level filtering and malicious SQL input. ... ok
test_research_question_boundaries_and_distinct_patients (test_pipeline.TestPipeline.test_research_question_boundaries_and_distinct_patients)
Only the 12 qualifying synthetic patients should be counted. ... ok
test_shift_preserves_age_and_all_date_intervals (test_pipeline.TestPipeline.test_shift_preserves_age_and_all_date_intervals) ... ok
test_small_counts_including_zero_are_suppressed (test_pipeline.TestPipeline.test_small_counts_including_zero_are_suppressed)
Cohorts below the privacy threshold must not reveal counts. ... ok
test_small_database_dashboard_withholds_patient_total (test_pipeline.TestPipeline.test_small_database_dashboard_withholds_patient_total) ... ok
test_supported_unit_conversion (test_pipeline.TestPipeline.test_supported_unit_conversion)
Check that globulin is converted into its canonical unit. ... ok
test_wrong_unit_is_quarantined_including_ambiguous_egfr (test_pipeline.TestPipeline.test_wrong_unit_is_quarantined_including_ambiguous_egfr)
Wrong HbA1c and ambiguous eGFR units must be rejected. ... ok

----------------------------------------------------------------------
Ran 16 tests in 1.659s

OK
```

## Real local HTTP check

```text
POST /api/cohort benchmark: (200, {'status': 'ok', 'count': 66, 'minimum_cohort': 10})
POST /api/cohort rare: (200, {'status': 'suppressed', 'message': 'Count below the minimum cohort size; result withheld.', 'minimum_cohort': 10})
POST /api/cohort forbidden field: (400, {'error': 'Unsupported query fields; patient-level filters and SQL are forbidden.'})
GET / dashboard HTML: 200 contains CliniVault True
GET /api/quality: 200 {'status': 'ok', 'count': 66, 'minimum_cohort': 10}
```

The dashboard HTML and API endpoints were verified by HTTP. Rendering/interaction in Chromium could not be checked because the installed browser launcher pointed to a missing browser executable. The provided silent demo summarizes actual CLI and HTTP results; it is not a browser screen recording.
