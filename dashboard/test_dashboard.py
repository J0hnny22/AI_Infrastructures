import sqlite3
import unittest

from fastapi import FastAPI
from fastapi.testclient import TestClient

from dashboard.routes import add_dashboard


class DashboardTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(':memory:', check_same_thread=False)
        self.addCleanup(self.db.close)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            CREATE TABLE facility_daily (
                facility_id TEXT, visit_date TEXT, total_encounters INTEGER,
                valid_duration_count INTEGER, average_visit_duration_minutes REAL,
                home_discharges INTEGER, observation_count INTEGER,
                emergency_transfers INTEGER, specialist_referrals INTEGER,
                left_before_evaluation INTEGER, unknown_disposition_count INTEGER
            );
            INSERT INTO facility_daily VALUES
                ('F1', '2025-01-03', 2, 1, 30, 1, 1, 0, 0, 0, 0),
                ('F1', '2025-02-02', 4, 3, 90, 2, 0, 1, 1, 0, 0),
                ('F1', NULL, 1, 0, NULL, 0, 0, 0, 0, 0, 1),
                (NULL, '2025-02-08', 3, 0, NULL, 3, 0, 0, 0, 0, 0);

            CREATE TABLE encounter_symptoms (symptom TEXT, encounter_id TEXT);
            INSERT INTO encounter_symptoms VALUES
                ('fever', 'E1'), ('fever', 'E1'), ('fever', 'E2'), ('fever', 'E3'),
                ('dry cough', 'E4');
            CREATE TABLE symptom_diagnosis (
                symptom TEXT, diagnosis TEXT, diagnosis_code TEXT, encounter_count INTEGER
            );
            INSERT INTO symptom_diagnosis VALUES
                ('fever', 'example', 'D1', 1), ('fever', 'example', 'D2', 1);
        """)
        app = FastAPI()
        add_dashboard(app, self.rows, sqlite3.Error)
        self.client = self.enterContext(TestClient(app))

    def rows(self, statement, params=()):
        return [dict(row) for row in self.db.execute(statement, params)]

    def test_page_and_local_assets(self):
        page = self.client.get('/')
        self.assertEqual(page.status_code, 200)
        self.assertIn('Clinical encounter dashboard', page.text)
        self.assertEqual(self.client.get('/dashboard-assets/dashboard.js').status_code, 200)
        self.assertEqual(self.client.get('/dashboard-assets/dashboard.css').status_code, 200)

    def test_overview_reconciles_missing_dates_and_weighted_durations(self):
        response = self.client.get('/api/dashboard/overview')
        self.assertEqual(response.status_code, 200)
        data = response.json()
        f1, unknown = data['facilities']
        self.assertEqual(f1['facility_id'], 'F1')
        self.assertEqual(f1['encounters'], sum(f1['dispositions'].values()))
        self.assertEqual(f1['valid_durations'], 4)
        self.assertEqual(f1['average_minutes'], 75)
        self.assertEqual(f1['undated_encounters'], 1)
        self.assertEqual(f1['dispositions']['unknown'], 1)
        self.assertIsNone(unknown['facility_id'])
        self.assertIsNone(unknown['average_minutes'])
        self.assertEqual(sum(row['encounters'] for row in data['monthly']), 9)
        self.assertEqual(data['symptoms'][0], {'symptom': 'fever', 'encounters': 3})

    def test_diagnoses_preserve_missing_rows_and_group_labels(self):
        for symptom, diagnoses, missing in [
            ('fever', [{'diagnosis': 'example', 'encounters': 2}], 1),
            ('dry cough', [], 1),
        ]:
            response = self.client.get('/api/dashboard/diagnoses', params={'symptom': symptom})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()['diagnoses'], diagnoses)
            self.assertEqual(response.json()['without_diagnosis'], missing)
        self.assertEqual(self.client.get('/api/dashboard/diagnoses?symptom=missing').status_code, 404)
        self.assertEqual(self.client.get('/api/dashboard/diagnoses').status_code, 422)

    def test_empty_and_unavailable_data(self):
        self.db.executescript('DELETE FROM facility_daily; DELETE FROM encounter_symptoms;')
        self.assertEqual(
            self.client.get('/api/dashboard/overview').json(),
            {'facilities': [], 'monthly': [], 'symptoms': []},
        )
        self.db.execute('DROP TABLE facility_daily')
        self.assertEqual(self.client.get('/api/dashboard/overview').status_code, 503)
