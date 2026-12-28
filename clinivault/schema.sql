-- One local SQLite database; no raw names, addresses, or source patient IDs.
-- Foreign keys enforce patient relationships even if ingestion code changes.
PRAGMA foreign_keys = ON;
CREATE TABLE patients (
    patient_id TEXT PRIMARY KEY,
    birth_date TEXT NOT NULL,
    death_date TEXT NOT NULL,
    name_id TEXT NOT NULL,
    maiden_id TEXT NOT NULL,
    address_id TEXT NOT NULL,
    birthplace_id TEXT NOT NULL,
    ssn_id TEXT NOT NULL,
    drivers_id TEXT NOT NULL,
    passport_id TEXT NOT NULL
);
CREATE TABLE conditions (
    event_id TEXT PRIMARY KEY,
    patient_id TEXT NOT NULL REFERENCES patients(patient_id),
    encounter_id TEXT NOT NULL,
    code TEXT NOT NULL,
    start_date TEXT NOT NULL,
    stop_date TEXT NOT NULL
);
CREATE TABLE medications (
    event_id TEXT PRIMARY KEY,
    patient_id TEXT NOT NULL REFERENCES patients(patient_id),
    encounter_id TEXT NOT NULL,
    payer_id TEXT NOT NULL,
    rxnorm TEXT NOT NULL,
    generic_name TEXT NOT NULL,
    age_at_start INTEGER NOT NULL,
    start_date TEXT NOT NULL,
    stop_date TEXT NOT NULL
);
-- Combination medicines have one row per ingredient in this bridge table.
CREATE TABLE drug_ingredients (
    medication_id TEXT NOT NULL REFERENCES medications(event_id),
    ingredient TEXT NOT NULL,
    patient_id TEXT NOT NULL REFERENCES patients(patient_id),
    start_date TEXT NOT NULL,
    PRIMARY KEY(medication_id, ingredient)
);
CREATE TABLE observations (
    event_id TEXT PRIMARY KEY,
    patient_id TEXT NOT NULL REFERENCES patients(patient_id),
    encounter_id TEXT NOT NULL,
    code TEXT NOT NULL,
    test_date TEXT NOT NULL,
    numeric_value REAL,
    text_token TEXT NOT NULL,
    unit TEXT NOT NULL,
    kind TEXT NOT NULL CHECK(kind IN ('text', 'numeric')),
    CHECK((kind='numeric' AND numeric_value IS NOT NULL AND text_token='') OR
          (kind='text' AND numeric_value IS NULL AND text_token<>''))
);
-- Every rejected/duplicate row has one opaque token and one primary reason.
-- A source row number is deliberately not disclosed (could locate a raw patient).
CREATE TABLE audit_log (
    row_token TEXT PRIMARY KEY,
    source TEXT NOT NULL,
    action TEXT NOT NULL CHECK(action IN ('rejected','duplicate')),
    reason TEXT NOT NULL
);
CREATE TABLE metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL);
