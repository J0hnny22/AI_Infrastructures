import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
import api

class APITests(unittest.TestCase):
    def test_requests(self):
        with tempfile.TemporaryDirectory() as d:
            dbpath=Path(d)/'test.db'
            with sqlite3.connect(dbpath) as db:
                db.executescript("CREATE TABLE encounter_summary(encounter_id TEXT); INSERT INTO encounter_summary VALUES ('E1'); CREATE TABLE symptom_diagnosis(symptom TEXT,diagnosis TEXT,diagnosis_code TEXT,encounter_count INTEGER); INSERT INTO symptom_diagnosis VALUES ('fever','example','S1',2);")
            db.close()
            with patch.object(api,'DB',dbpath), TestClient(api.app) as client:
                self.assertEqual(client.get('/health').status_code,200)
                self.assertEqual(client.get('/encounters?limit=1').json()['data'][0]['encounter_id'],'E1')
                self.assertEqual(client.get('/encounters?limit=501').status_code,422)
                self.assertEqual(client.get('/encounters/missing').status_code,404)
                self.assertEqual(client.get('/symptoms/fever/diagnoses').json()['data'][0]['encounter_count'],2)
                self.assertEqual(client.get('/symptoms/x%27%20OR%201%3D1/diagnoses').status_code,404)

