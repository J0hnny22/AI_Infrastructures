import io
import json
import sqlite3
import unittest
from transform import Cleaner, SCHEMA, symptom, timestamp, revision

class SilverTests(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(':memory:'); self.db.executescript(SCHEMA)
        self.c=Cleaner(self.db,io.StringIO(),io.StringIO(),b'test-key')
    def tearDown(self): self.db.close()
    def test_normalization(self):
        self.assertEqual(symptom('  CEFÁLEA '),'headache')
        self.assertEqual(symptom('persistent cough'),'persistent cough')
        self.assertEqual(timestamp('21/08/2024 04:06'),'2024-08-21T04:06:00Z')
        self.assertEqual(timestamp('04/26/2025 11:02 AM'),'2025-04-26T11:02:00Z')
        self.assertIsNone(timestamp('invalid'))
        self.assertEqual(revision('v2'),2)
    def test_duplicate_revision(self):
        first={'encounter_id':'E1','_ingestion':{'record_revision':1}}
        later={'encounter_id':'E1','_ingestion':{'record_revision':'v2'}}
        self.assertEqual(list(self.c.dedup([first,first,later],'encounters','encounter_id')),[later])
        self.assertEqual(self.c.stats['encounters']['duplicate_rows_removed'],2)
    def test_units_and_invalid(self):
        self.assertAlmostEqual(self.c.vital('E1',{'t':{'value':100.4,'unit':'F'}},'t',{'f':(5/9,-32*5/9)},20,50),38)
        self.assertIsNone(self.c.numeric('encounters','E1','age',999,0,120,True))
    def test_orphan_and_mismatch(self):
        self.assertFalse(self.c.event({'event_id':'EV1','encounter_id':'missing'},{}))
        self.assertFalse(self.c.event({'event_id':'EV2','encounter_id':'E1','patient_id':'P2'},{'E1':'P1'}))

    def test_pseudonyms_and_minimized_payloads(self):
        patient = 'PAT-SYN-123'
        self.assertEqual(self.c.encounter({'encounter_id': 'E1', 'patient_id': patient}), patient)
        self.c.encounter({'encounter_id': 'E2'})
        self.assertTrue(self.c.event({
            'event_id': 'EV1', 'encounter_id': 'E1', 'event_type': 'nursing_observation',
            'payload': {'note': patient, 'patient_id': patient, 'observed_symptom': f'cough for {patient}'},
        }, {'E1': patient}))
        pseudonym = self.db.execute("SELECT patient_id FROM encounters WHERE encounter_id='E1'").fetchone()[0]
        self.assertEqual(pseudonym, self.c.pseudonym(patient))
        self.assertNotEqual(pseudonym, Cleaner(self.db, None, None, b'other-key').pseudonym(patient))
        self.assertIsNone(self.db.execute("SELECT patient_id FROM encounters WHERE encounter_id='E2'").fetchone()[0])
        event_patient, payload = self.db.execute('SELECT patient_id,payload_json FROM events').fetchone()
        self.assertEqual(event_patient, pseudonym)
        self.assertEqual(json.loads(payload), {'observed_symptom': 'cough for [patient]'})

    def test_quality_outputs_keep_reasons_without_raw_data(self):
        secret_value = 'PAT-SYN-123'
        self.c.issue('encounters', 'E1', 'age', 'invalid_measurement')
        self.c.reject('events', {'event_id': 'EV1', 'patient_id': secret_value}, 'orphan_event')
        issue = json.loads(self.c.issues.getvalue())
        rejected = json.loads(self.c.quarantine.getvalue())
        self.assertEqual(issue, {'dataset': 'encounters', 'id': 'E1', 'field': 'age', 'reason': 'invalid_measurement'})
        self.assertEqual(rejected['id'], 'EV1')
        self.assertEqual(rejected['reason'], 'orphan_event')
        self.assertNotIn(secret_value, self.c.quarantine.getvalue())
        self.assertNotIn('record', rejected)
