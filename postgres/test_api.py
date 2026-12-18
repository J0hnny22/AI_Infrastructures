from fastapi.testclient import TestClient

import api
from postgres import load
from postgres.test_load import PostgresFixture


class APITests(PostgresFixture):
    def test_requests(self):
        load.load_database()
        with TestClient(api.app) as client:
            self.assertEqual(client.get('/health').json(), {'status': 'ok', 'synthetic_data': True})
            self.assertEqual(client.get('/encounters?limit=1').json()['data'][0]['encounter_id'], 'E1')
            self.assertEqual(client.get('/encounters?limit=1&offset=1').json()['data'][0]['encounter_id'], 'E2')
            self.assertEqual(client.get('/encounters?limit=501').status_code, 422)
            self.assertEqual(client.get('/encounters/missing').status_code, 404)
            self.assertEqual(client.get('/symptoms/fever/diagnoses').json()['data'][0]['encounter_count'], 1)
            self.assertEqual(client.get('/symptoms/x%27%20OR%201%3D1/diagnoses').status_code, 404)
            self.assertEqual(client.get('/encounters?facility_id=F1&visit_date=2025-01-01').json()['data'][0]['encounter_id'], 'E1')
            self.assertEqual(len(client.get('/patients/P1/encounters').json()['data']), 2)
            self.assertEqual(client.get('/facilities/statistics?limit=1').json()['data'][0]['visit_date'], None)
            self.assertEqual(client.get('/symptoms').json()['data'][0]['symptom'], 'fever')
            self.assertEqual(client.get('/diagnoses/example/medications').json()['data'][0]['medication_name'], 'option')
            self.assertEqual(client.get('/statistics/overview').json()['data']['home_discharges'], 1)
            self.assertEqual(client.get('/quality').json()['data'][0]['value'], 2)

            encounter = client.get('/encounters/E1').json()['data']
            self.assertEqual(encounter['allergies'], ['example'])
            events = encounter['clinical_events']
            self.assertEqual([event['event_id'] for event in events], ['V2', 'V1'])
            self.assertEqual([event['abnormal_flag'] for event in events], [1, 'flagged'])
            self.assertEqual([event['written_instructions_provided'] for event in events], ['pending', 0])
            self.assertEqual(events[0]['payload'], {'value': 7})
            self.assertNotIn('source_row_number', events[0])

    def test_readiness_before_load(self):
        with TestClient(api.app) as client:
            self.assertEqual(client.get('/health').status_code, 503)
