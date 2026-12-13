CREATE TABLE encounter_summary AS
WITH s AS (SELECT encounter_id, COUNT(DISTINCT symptom) AS n FROM silver.symptoms GROUP BY encounter_id),
 m AS (SELECT encounter_id, COUNT(DISTINCT medication_name) AS n FROM silver.medication_options GROUP BY encounter_id),
 ev AS (SELECT encounter_id, COUNT(*) AS n, SUM(event_type='test_result') AS tests FROM silver.events GROUP BY encounter_id)
SELECT e.*, substr(arrived_at,1,10) AS visit_date,
 CASE WHEN age IS NULL THEN 'unknown' WHEN age<18 THEN '0-17' WHEN age<35 THEN '18-34' WHEN age<50 THEN '35-49' WHEN age<65 THEN '50-64' ELSE '65+' END AS age_group,
 CASE WHEN departed_at>=arrived_at THEN (unixepoch(departed_at)-unixepoch(arrived_at))/60.0 END AS visit_duration_minutes,
 COALESCE(s.n,0) AS symptom_count, COALESCE(ev.n,0) AS event_count, COALESCE(ev.tests,0) AS test_count, COALESCE(m.n,0) AS medication_option_count
FROM silver.encounters e LEFT JOIN s USING(encounter_id) LEFT JOIN m USING(encounter_id) LEFT JOIN ev USING(encounter_id);

CREATE TABLE symptom_diagnosis AS
WITH pairs AS (SELECT DISTINCT s.symptom,e.encounter_id,e.diagnosis,e.diagnosis_code FROM silver.symptoms s JOIN silver.encounters e USING(encounter_id)),
 totals AS (SELECT symptom, COUNT(*) AS symptom_encounters FROM pairs GROUP BY symptom)
SELECT p.symptom,p.diagnosis,p.diagnosis_code,COUNT(*) AS encounter_count,t.symptom_encounters,ROUND(100.0*COUNT(*)/t.symptom_encounters,2) AS association_pct
FROM pairs p JOIN totals t USING(symptom) WHERE p.diagnosis IS NOT NULL GROUP BY p.symptom,p.diagnosis,p.diagnosis_code,t.symptom_encounters;

CREATE TABLE diagnosis_medication AS
WITH totals AS (SELECT diagnosis,diagnosis_code,COUNT(*) AS diagnosis_encounters FROM silver.encounters WHERE diagnosis IS NOT NULL GROUP BY diagnosis,diagnosis_code)
SELECT e.diagnosis,e.diagnosis_code,m.medication_name,COUNT(DISTINCT e.encounter_id) AS encounter_count,t.diagnosis_encounters,
ROUND(100.0*COUNT(DISTINCT e.encounter_id)/t.diagnosis_encounters,2) AS documented_option_pct
FROM silver.encounters e JOIN silver.medication_options m USING(encounter_id)
JOIN totals t ON e.diagnosis=t.diagnosis AND e.diagnosis_code IS t.diagnosis_code
GROUP BY e.diagnosis,e.diagnosis_code,m.medication_name,t.diagnosis_encounters;

CREATE TABLE facility_daily AS
SELECT facility_id,visit_date,COUNT(*) AS total_encounters,COUNT(DISTINCT patient_id) AS unique_known_patients,
SUM(disposition='home') AS home_discharges,SUM(disposition='observation') AS observation_count,SUM(disposition='emergency_transfer') AS emergency_transfers,
SUM(disposition='specialist_referral') AS specialist_referrals,SUM(disposition='left_before_evaluation') AS left_before_evaluation,SUM(disposition='unknown') AS unknown_disposition_count,
AVG(visit_duration_minutes) AS average_visit_duration_minutes,COUNT(visit_duration_minutes) AS valid_duration_count,ROUND(100.0*SUM(disposition='home')/COUNT(*),2) AS home_discharge_pct
FROM encounter_summary GROUP BY facility_id,visit_date;

CREATE TABLE clinical_event_details AS
SELECT *,
CASE WHEN event_type='test_result' THEN json_extract(payload_json,'$.test_name') END AS test_name,
CASE WHEN event_type='test_result' THEN CAST(json_extract(payload_json,'$.value') AS TEXT) END AS test_value_text,
CASE WHEN event_type='test_result' AND json_type(payload_json,'$.value') IN ('integer','real') THEN json_extract(payload_json,'$.value') END AS test_value_numeric,
CASE WHEN event_type='test_result' THEN json_extract(payload_json,'$.unit') END AS test_unit,
CASE WHEN event_type='test_result' THEN json_extract(payload_json,'$.reference_range') END AS reference_range,
CASE WHEN event_type='test_result' THEN json_extract(payload_json,'$.abnormal_flag') END AS abnormal_flag,
CASE WHEN event_type='test_result' THEN json_extract(payload_json,'$.verification_status') END AS verification_status,
CASE WHEN event_type='medication_review' THEN json_extract(payload_json,'$.medication_name') END AS medication_name,
CASE WHEN event_type='medication_review' THEN json_extract(payload_json,'$.indication') END AS medication_indication,
CASE WHEN event_type='medication_review' THEN json_extract(payload_json,'$.review_status') END AS medication_review_status,
CASE WHEN event_type='clinical_assessment' THEN json_extract(payload_json,'$.working_diagnosis') END AS assessment_diagnosis,
CASE WHEN event_type='clinical_assessment' THEN json_extract(payload_json,'$.decision') END AS assessment_decision,
CASE WHEN event_type='discharge_guidance' THEN json_extract(payload_json,'$.documented_actions') END AS documented_actions_json,
CASE WHEN event_type='discharge_guidance' THEN json_extract(payload_json,'$.return_precautions') END AS return_precautions_json,
CASE WHEN event_type='discharge_guidance' THEN json_extract(payload_json,'$.suggested_follow_up_days') END AS suggested_follow_up_days,
CASE WHEN event_type='discharge_guidance' THEN json_extract(payload_json,'$.written_instructions_provided') END AS written_instructions_provided,
CASE WHEN event_type='nursing_observation' THEN json_extract(payload_json,'$.observed_symptom') END AS observed_symptom,
CASE WHEN event_type='nursing_observation' THEN json_extract(payload_json,'$.symptom_score') END AS symptom_score,
CASE WHEN event_type='nursing_observation' THEN json_extract(payload_json,'$.note') END AS nursing_note
FROM silver.events;

CREATE TABLE encounter_symptoms AS SELECT DISTINCT * FROM silver.symptoms;
CREATE TABLE encounter_causes AS SELECT DISTINCT * FROM silver.possible_causes;
CREATE TABLE encounter_medications AS SELECT DISTINCT * FROM silver.medication_options;
CREATE TABLE encounter_care_options AS SELECT DISTINCT * FROM silver.care_options;
CREATE TABLE quality_metrics(dataset TEXT,metric TEXT,value INTEGER,PRIMARY KEY(dataset,metric));
