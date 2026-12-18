"""Serve the dashboard and query the Gold tables loaded by Serving."""
from pathlib import Path

from fastapi import HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

HERE = Path(__file__).parent
DISPOSITIONS = (
    'home', 'observation', 'emergency_transfer', 'specialist_referral',
    'left_before_evaluation', 'unknown',
)


def overview(rows):
    periods = rows("""
        SELECT facility_id, SUBSTR(visit_date, 1, 7) AS month,
               SUM(total_encounters) AS encounters,
               SUM(valid_duration_count) AS valid_durations,
               SUM(COALESCE(average_visit_duration_minutes, 0) * valid_duration_count) AS minutes,
               SUM(home_discharges) AS home,
               SUM(observation_count) AS observation,
               SUM(emergency_transfers) AS emergency_transfer,
               SUM(specialist_referrals) AS specialist_referral,
               SUM(left_before_evaluation) AS left_before_evaluation,
               SUM(unknown_disposition_count) AS unknown
        FROM facility_daily
        GROUP BY facility_id, SUBSTR(visit_date, 1, 7)
        ORDER BY facility_id NULLS LAST, month NULLS FIRST
    """)
    facilities = {}
    monthly = []
    for period in periods:
        facility_id = period['facility_id']
        if facility_id not in facilities:
            facilities[facility_id] = {
                'facility_id': facility_id,
                'encounters': 0,
                'valid_durations': 0,
                'total_minutes': 0.0,
                'undated_encounters': 0,
                'dispositions': dict.fromkeys(DISPOSITIONS, 0),
            }
        facility = facilities[facility_id]
        encounters = int(period['encounters'])
        facility['encounters'] += encounters
        facility['valid_durations'] += int(period['valid_durations'])
        facility['total_minutes'] += period['minutes']
        for disposition in DISPOSITIONS:
            facility['dispositions'][disposition] += int(period[disposition] or 0)
        if period['month'] is None:
            facility['undated_encounters'] += encounters
        else:
            monthly.append({
                'facility_id': facility_id, 'month': period['month'], 'encounters': encounters,
            })

    for facility in facilities.values():
        minutes = facility.pop('total_minutes')
        valid = facility['valid_durations']
        facility['average_minutes'] = minutes / valid if valid else None

    symptoms = rows("""
        SELECT symptom, COUNT(DISTINCT encounter_id) AS encounters
        FROM encounter_symptoms
        WHERE symptom IS NOT NULL
        GROUP BY symptom
        ORDER BY encounters DESC, symptom
    """)
    return {'facilities': list(facilities.values()), 'monthly': monthly, 'symptoms': symptoms}


def symptom_diagnoses(rows, symptom):
    associations = rows("""
        WITH symptom_total AS (
            SELECT COUNT(DISTINCT encounter_id) AS encounters
            FROM encounter_symptoms
            WHERE symptom = ?
        ), diagnoses AS (
            SELECT diagnosis, SUM(encounter_count) AS encounters
            FROM symptom_diagnosis
            WHERE symptom = ?
            GROUP BY diagnosis
        )
        SELECT symptom_total.encounters AS symptom_encounters,
               diagnoses.diagnosis, diagnoses.encounters
        FROM symptom_total LEFT JOIN diagnoses ON 1 = 1
        ORDER BY diagnoses.encounters DESC NULLS LAST, diagnoses.diagnosis
    """, (symptom, symptom))
    total = associations[0]['symptom_encounters']
    if not total:
        raise HTTPException(404, 'Symptom not found')
    diagnoses = [
        {'diagnosis': row['diagnosis'], 'encounters': int(row['encounters'])}
        for row in associations if row['diagnosis'] is not None
    ]
    return {
        'symptom': symptom,
        'encounters': total,
        'without_diagnosis': total - sum(row['encounters'] for row in diagnoses),
        'diagnoses': diagnoses,
    }


def add_dashboard(app, rows, database_error):
    app.mount('/dashboard-assets', StaticFiles(directory=HERE / 'static'), name='dashboard-assets')

    @app.get('/', include_in_schema=False)
    def dashboard():
        return FileResponse(HERE / 'index.html')

    @app.get('/api/dashboard/overview', tags=['Dashboard'])
    def dashboard_overview():
        try:
            return overview(rows)
        except database_error as exc:
            raise HTTPException(503, 'Dashboard data unavailable') from exc

    @app.get('/api/dashboard/diagnoses', tags=['Dashboard'])
    def dashboard_diagnoses(symptom: str = Query(min_length=1)):
        try:
            return symptom_diagnoses(rows, symptom)
        except database_error as exc:
            raise HTTPException(503, 'Dashboard data unavailable') from exc
