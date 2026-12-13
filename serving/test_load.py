import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import load

class LoadTests(unittest.TestCase):
    def test_reload_and_constraints(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); source=root/'gold'; source.mkdir(); out=root/'serving'
            schemas={
                'encounter_summary':'encounter_id TEXT,patient_id TEXT,diagnosis TEXT,facility_id TEXT,visit_date TEXT',
                'clinical_event_details':'event_id TEXT,encounter_id TEXT',
                'symptom_diagnosis':'symptom TEXT,diagnosis TEXT,diagnosis_code TEXT',
                'diagnosis_medication':'diagnosis TEXT,diagnosis_code TEXT,medication_name TEXT',
                'facility_daily':'facility_id TEXT,visit_date TEXT',
                'quality_metrics':'dataset TEXT,metric TEXT,value INT',
                'encounter_symptoms':'encounter_id TEXT,symptom TEXT',
                'encounter_causes':'encounter_id TEXT',
                'encounter_medications':'encounter_id TEXT',
                'encounter_care_options':'encounter_id TEXT',
            }
            counts=dict.fromkeys(schemas,0); counts['encounter_summary']=1; counts['clinical_event_details']=1
            with sqlite3.connect(source/'gold.db') as db:
                for name,schema in schemas.items(): db.execute(f'CREATE TABLE {name}({schema})')
                db.execute("INSERT INTO encounter_summary VALUES ('E1','P1','D1','F1','2025-01-01')")
                db.execute("INSERT INTO clinical_event_details VALUES ('V1','E1')")
            db.close(); (source/'manifest.json').write_text(json.dumps({'status':'success','upstream_ingested_at':'test','tables':counts}))
            with patch.object(load,'IN',source),patch.object(load,'OUT',out):
                load.load_database(); load.load_database()
            with sqlite3.connect(out/'healthcare.db') as db:
                self.assertEqual(db.execute('SELECT COUNT(*) FROM encounter_summary').fetchone()[0],1)
                self.assertFalse(db.execute('PRAGMA foreign_key_check').fetchall())
                with self.assertRaises(sqlite3.IntegrityError): db.execute("INSERT INTO encounter_summary VALUES ('E1',NULL,NULL,NULL,NULL)")
                db.execute('PRAGMA foreign_keys=ON')
            db.close()

