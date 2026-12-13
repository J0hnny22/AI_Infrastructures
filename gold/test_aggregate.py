import sqlite3
import unittest
from pathlib import Path

class GoldTests(unittest.TestCase):
    def test_query_model(self):
        db=sqlite3.connect(':memory:'); self.addCleanup(db.close)
        db.execute("ATTACH ':memory:' AS silver")
        db.executescript('''
        CREATE TABLE silver.encounters(encounter_id TEXT,patient_id TEXT,facility_id TEXT,age INT,arrived_at TEXT,departed_at TEXT,diagnosis TEXT,diagnosis_code TEXT,disposition TEXT);
        INSERT INTO silver.encounters VALUES ('E1','P1','F1',25,'2025-01-01T10:00:00Z','2025-01-01T11:00:00Z','example','S1','home');
        CREATE TABLE silver.symptoms(encounter_id TEXT,symptom TEXT);
        INSERT INTO silver.symptoms VALUES ('E1','fever'),('E1','fever'),('E1','cough');
        CREATE TABLE silver.medication_options(encounter_id TEXT,medication_name TEXT);
        INSERT INTO silver.medication_options VALUES ('E1','example option'),('E1','example option');
        CREATE TABLE silver.events(event_id TEXT,encounter_id TEXT,event_type TEXT,payload_json TEXT);
        INSERT INTO silver.events VALUES ('V1','E1','test_result','{"test_name":"example","value":4}'),('V2','E1','nursing_observation','{}');
        CREATE TABLE silver.possible_causes(encounter_id TEXT,cause TEXT);
        CREATE TABLE silver.care_options(encounter_id TEXT,option_type TEXT,option_text TEXT);
        ''')
        db.executescript(Path(__file__).with_name('queries.sql').read_text())
        self.assertEqual(db.execute('SELECT symptom_count,event_count,test_count,medication_option_count,visit_duration_minutes FROM encounter_summary').fetchall(),[(2,2,1,1,60.0)])
        self.assertEqual(db.execute("SELECT association_pct FROM symptom_diagnosis WHERE symptom='fever'").fetchone()[0],100)
        self.assertEqual(db.execute('SELECT documented_option_pct FROM diagnosis_medication').fetchone()[0],100)
        self.assertEqual(db.execute("SELECT test_value_numeric FROM clinical_event_details WHERE event_id='V1'").fetchone()[0],4)
