-- Serving schema version 1. Column names match Gold and the API.
CREATE TABLE IF NOT EXISTS encounter_summary (
    encounter_id TEXT PRIMARY KEY,
    patient_id TEXT,
    facility_id TEXT,
    source_system TEXT,
    age INTEGER,
    sex TEXT,
    pregnancy_status TEXT,
    region TEXT,
    allergies_json TEXT,
    chronic_conditions_json TEXT,
    home_medications_json TEXT,
    arrived_at TEXT,
    departed_at TEXT,
    triage_level INTEGER,
    reason_for_visit TEXT,
    visit_channel TEXT,
    temperature_c DOUBLE PRECISION,
    heart_rate_bpm DOUBLE PRECISION,
    systolic_mmhg DOUBLE PRECISION,
    diastolic_mmhg DOUBLE PRECISION,
    respiratory_rate DOUBLE PRECISION,
    oxygen_saturation_pct DOUBLE PRECISION,
    weight_kg DOUBLE PRECISION,
    glucose_mg_dl DOUBLE PRECISION,
    diagnosis TEXT,
    diagnosis_code TEXT,
    disposition TEXT,
    follow_up_days INTEGER,
    revision INTEGER,
    exported_at TEXT,
    visit_date TEXT,
    age_group TEXT,
    visit_duration_minutes DOUBLE PRECISION,
    symptom_count BIGINT,
    event_count BIGINT,
    test_count BIGINT,
    medication_option_count BIGINT
);

CREATE TABLE IF NOT EXISTS symptom_diagnosis (
    symptom TEXT NOT NULL,
    diagnosis TEXT NOT NULL,
    diagnosis_code TEXT,
    encounter_count BIGINT,
    symptom_encounters BIGINT,
    association_pct DOUBLE PRECISION,
    UNIQUE NULLS NOT DISTINCT (symptom, diagnosis, diagnosis_code)
);

CREATE TABLE IF NOT EXISTS diagnosis_medication (
    diagnosis TEXT NOT NULL,
    diagnosis_code TEXT,
    medication_name TEXT NOT NULL,
    encounter_count BIGINT,
    diagnosis_encounters BIGINT,
    documented_option_pct DOUBLE PRECISION,
    UNIQUE NULLS NOT DISTINCT (diagnosis, diagnosis_code, medication_name)
);

CREATE TABLE IF NOT EXISTS facility_daily (
    facility_id TEXT,
    visit_date TEXT,
    total_encounters BIGINT,
    unique_known_patients BIGINT,
    home_discharges BIGINT,
    observation_count BIGINT,
    emergency_transfers BIGINT,
    specialist_referrals BIGINT,
    left_before_evaluation BIGINT,
    unknown_disposition_count BIGINT,
    average_visit_duration_minutes DOUBLE PRECISION,
    valid_duration_count BIGINT,
    home_discharge_pct DOUBLE PRECISION,
    UNIQUE NULLS NOT DISTINCT (facility_id, visit_date)
);

CREATE TABLE IF NOT EXISTS clinical_event_details (
    event_id TEXT PRIMARY KEY,
    encounter_id TEXT NOT NULL REFERENCES encounter_summary (encounter_id),
    patient_id TEXT,
    event_time TEXT,
    event_type TEXT,
    source_system TEXT,
    payload_json TEXT,
    correction_seq INTEGER,
    test_name TEXT,
    test_value_text TEXT,
    test_value_numeric DOUBLE PRECISION,
    test_unit TEXT,
    reference_range TEXT,
    abnormal_flag JSONB,
    verification_status TEXT,
    medication_name TEXT,
    medication_indication TEXT,
    medication_review_status TEXT,
    assessment_diagnosis TEXT,
    assessment_decision TEXT,
    documented_actions_json TEXT,
    return_precautions_json TEXT,
    suggested_follow_up_days INTEGER,
    written_instructions_provided JSONB,
    observed_symptom TEXT,
    symptom_score INTEGER,
    nursing_note TEXT,
    source_row_number BIGINT NOT NULL
);

CREATE TABLE IF NOT EXISTS quality_metrics (
    dataset TEXT,
    metric TEXT,
    value BIGINT,
    PRIMARY KEY (dataset, metric)
);

CREATE TABLE IF NOT EXISTS encounter_symptoms (
    encounter_id TEXT NOT NULL REFERENCES encounter_summary (encounter_id),
    symptom TEXT,
    original_symptom TEXT,
    severity INTEGER,
    duration_hours DOUBLE PRECISION,
    onset TEXT,
    source_row_number BIGINT NOT NULL
);

CREATE TABLE IF NOT EXISTS encounter_causes (
    encounter_id TEXT NOT NULL REFERENCES encounter_summary (encounter_id),
    cause TEXT,
    confidence_band TEXT,
    synthetic_code TEXT,
    source_row_number BIGINT NOT NULL
);

CREATE TABLE IF NOT EXISTS encounter_medications (
    encounter_id TEXT NOT NULL REFERENCES encounter_summary (encounter_id),
    medication_name TEXT,
    original_medication TEXT,
    status TEXT,
    requires_review INTEGER,
    source_row_number BIGINT NOT NULL
);

CREATE TABLE IF NOT EXISTS encounter_care_options (
    encounter_id TEXT NOT NULL REFERENCES encounter_summary (encounter_id),
    option_type TEXT,
    option_text TEXT,
    source_row_number BIGINT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_encounter_summary_patient_id ON encounter_summary (patient_id);
CREATE INDEX IF NOT EXISTS idx_encounter_summary_diagnosis ON encounter_summary (diagnosis);
CREATE INDEX IF NOT EXISTS idx_encounter_summary_facility_id ON encounter_summary (facility_id);
CREATE INDEX IF NOT EXISTS idx_encounter_summary_visit_date ON encounter_summary (visit_date);
CREATE INDEX IF NOT EXISTS idx_clinical_event_details_encounter_id ON clinical_event_details (encounter_id);
CREATE INDEX IF NOT EXISTS idx_encounter_symptoms_encounter_id ON encounter_symptoms (encounter_id);
CREATE INDEX IF NOT EXISTS idx_encounter_symptoms_symptom ON encounter_symptoms (symptom);
CREATE INDEX IF NOT EXISTS idx_encounter_causes_encounter_id ON encounter_causes (encounter_id);
CREATE INDEX IF NOT EXISTS idx_encounter_medications_encounter_id ON encounter_medications (encounter_id);
CREATE INDEX IF NOT EXISTS idx_encounter_care_options_encounter_id ON encounter_care_options (encounter_id);
CREATE INDEX IF NOT EXISTS idx_facility_daily_visit_date ON facility_daily (visit_date);
