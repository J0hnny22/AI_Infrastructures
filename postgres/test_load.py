import json
import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

import psycopg
from psycopg import sql

from postgres import load


class PostgresFixture(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        self.source = root / 'gold'
        self.out = root / 'serving'
        self.source.mkdir()
        self.gold_path = self.source / 'gold.db'
        self.manifest_path = self.source / 'manifest.json'

        schema_name = f'mediflow_test_{uuid4().hex}'
        schema = sql.Identifier(schema_name)
        with psycopg.connect(connect_timeout=5) as db:
            db.execute(sql.SQL('CREATE SCHEMA {}').format(schema))
        self.addCleanup(self.drop_schema, schema)
        self.enterContext(patch.dict(os.environ, {'PGOPTIONS': f'-c search_path={schema_name}'}))
        self.enterContext(patch.multiple(load, IN=self.source, OUT=self.out))
        self.create_gold_fixture()

    @staticmethod
    def drop_schema(schema):
        with psycopg.connect(connect_timeout=5) as db:
            db.execute(sql.SQL('DROP SCHEMA {} CASCADE').format(schema))

    def create_gold_fixture(self):
        schemas = {
            'encounter_summary': 'encounter_id TEXT, patient_id TEXT, diagnosis TEXT, facility_id TEXT, visit_date TEXT, disposition TEXT, allergies_json TEXT',
            'clinical_event_details': 'event_id TEXT, encounter_id TEXT, payload_json TEXT, abnormal_flag, written_instructions_provided',
            'symptom_diagnosis': 'symptom TEXT, diagnosis TEXT, diagnosis_code TEXT, encounter_count INT',
            'diagnosis_medication': 'diagnosis TEXT, diagnosis_code TEXT, medication_name TEXT',
            'facility_daily': 'facility_id TEXT, visit_date TEXT',
            'quality_metrics': 'dataset TEXT, metric TEXT, value INT',
            'encounter_symptoms': 'encounter_id TEXT, symptom TEXT',
            'encounter_causes': 'encounter_id TEXT',
            'encounter_medications': 'encounter_id TEXT',
            'encounter_care_options': 'encounter_id TEXT',
        }
        with closing(sqlite3.connect(self.gold_path)) as db:
            for name, schema in schemas.items():
                db.execute(f'CREATE TABLE {name} ({schema})')
            db.executescript("""
                INSERT INTO encounter_summary VALUES
                    ('E1', 'P1', 'example', 'F1', '2025-01-01', 'home', '["example"]'),
                    ('E2', 'P1', NULL, NULL, NULL, 'unknown', NULL);
                INSERT INTO clinical_event_details VALUES
                    ('V2', 'E1', '{"value":7}', 1, 'pending'),
                    ('V1', 'E1', '{"value":8}', 'flagged', 0);
                INSERT INTO symptom_diagnosis VALUES ('fever', 'example', NULL, 1);
                INSERT INTO diagnosis_medication VALUES ('example', NULL, 'option');
                INSERT INTO facility_daily VALUES ('F1', '2025-01-01'), (NULL, NULL);
                INSERT INTO quality_metrics VALUES ('encounters', 'input_records', 2);
                INSERT INTO encounter_symptoms VALUES ('E1', 'fever');
            """)
            counts = {name: db.execute(f'SELECT COUNT(*) FROM {name}').fetchone()[0] for name in schemas}
        self.manifest_path.write_text(json.dumps({
            'status': 'success', 'schema_version': 1,
            'upstream_ingested_at': 'test', 'tables': counts,
        }), encoding='utf-8')


class LoadTests(PostgresFixture):
    def test_reload_and_constraints(self):
        load.load_database()
        load.load_database()
        with psycopg.connect(autocommit=True) as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM encounter_summary').fetchone()[0], 2)
            self.assertEqual(db.execute('SELECT COUNT(*) FROM clinical_event_details').fetchone()[0], 2)
            with self.assertRaises(psycopg.errors.UniqueViolation):
                db.execute("INSERT INTO encounter_summary (encounter_id) VALUES ('E1')")
            with self.assertRaises(psycopg.errors.UniqueViolation):
                db.execute("INSERT INTO facility_daily (facility_id, visit_date) VALUES (NULL, NULL)")
            with self.assertRaises(psycopg.errors.ForeignKeyViolation):
                db.execute("""
                    INSERT INTO clinical_event_details (event_id, encounter_id, source_row_number)
                    VALUES ('V3', 'missing', 3)
                """)
        report = json.loads((self.out / 'load_report.json').read_text(encoding='utf-8'))
        self.assertEqual(report['schema_version'], 1)
        self.assertEqual(report['tables']['encounter_summary'], 2)

    def test_failed_refresh_leaves_previous_load(self):
        load.load_database()
        old_report = (self.out / 'load_report.json').read_bytes()
        with closing(sqlite3.connect(self.gold_path)) as db, db:
            db.execute("UPDATE encounter_summary SET diagnosis = 'changed' WHERE encounter_id = 'E1'")
        manifest = json.loads(self.manifest_path.read_text(encoding='utf-8'))
        manifest['tables']['encounter_symptoms'] = 2
        self.manifest_path.write_text(json.dumps(manifest), encoding='utf-8')

        with self.assertRaisesRegex(ValueError, 'Gold count mismatch for encounter_symptoms'):
            load.load_database()

        with psycopg.connect() as db:
            self.assertEqual(db.execute("""
                SELECT diagnosis FROM encounter_summary WHERE encounter_id = 'E1'
            """).fetchone()[0], 'example')
        self.assertEqual((self.out / 'load_report.json').read_bytes(), old_report)
