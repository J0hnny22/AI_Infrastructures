import hashlib
import io
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from email.message import Message
from email.utils import format_datetime
from pathlib import Path
from unittest.mock import MagicMock, call, patch
from urllib.error import HTTPError, URLError
import extract
from extract import validate

class ExtractTests(unittest.TestCase):
    def test_validation(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'data.json'; raw=b'[{"id":1}]'; p.write_bytes(raw)
            self.assertEqual(validate(p,(1,len(raw),hashlib.sha256(raw).hexdigest()))['records'],1)
            with self.assertRaises(ValueError): validate(p,(2,len(raw),hashlib.sha256(raw).hexdigest()))
            with self.assertRaises(ValueError): validate(p,(1,len(raw),'wrong'))
    def test_invalid_json(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'data.json'; raw=b'not JSON'; p.write_bytes(raw)
            with self.assertRaises(ValueError): validate(p,(1,len(raw),hashlib.sha256(raw).hexdigest()))

    def test_failed_download_preserves_published_snapshot(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            source = root / 'source'
            source.mkdir()
            raw = b'[{"id":1}]'
            expected = (1, len(raw), hashlib.sha256(raw).hexdigest())
            filenames = {'encounters.json': expected, 'events.json': expected}
            for name in filenames:
                (source / name).write_bytes(raw)
            out = root / 'bronze'
            with patch.multiple(extract, OUT=out, BASE=source.as_uri(), FILES=filenames):
                extract.main()
                snapshot, = (out / 'snapshots').iterdir()
                manifest = (snapshot / 'manifest.json').read_bytes()
                self.assertEqual(json.loads(manifest)['run_id'], snapshot.name)
                (source / 'events.json').unlink()
                with patch.object(extract.time, 'sleep'), self.assertLogs(level='ERROR'):
                    with self.assertRaises(URLError):
                        extract.main()
                self.assertEqual(list((out / 'snapshots').iterdir()), [snapshot])
                self.assertEqual((snapshot / 'manifest.json').read_bytes(), manifest)
                self.assertEqual((snapshot / 'encounters.json').read_bytes(), raw)


class RetryTests(unittest.TestCase):
    def setUp(self):
        self.directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.raw = b'[{"id":1}]'
        self.expected = (1, len(self.raw), hashlib.sha256(self.raw).hexdigest())
        self.urlopen = self.enterContext(patch.object(extract, 'urlopen'))
        self.sleep = self.enterContext(patch.object(extract.time, 'sleep'))

    def http_error(self, status, retry_after=None):
        headers = Message()
        if retry_after is not None:
            headers['Retry-After'] = retry_after
        return HTTPError('https://example.test/records.json', status, 'Test response', headers, io.BytesIO())

    def download(self):
        return extract.download(self.directory, 'records.json', self.expected)

    def test_rate_limit_waits_for_retry_after_seconds(self):
        self.urlopen.side_effect = [self.http_error(429, '7'), io.BytesIO(self.raw)]
        result = self.download()
        self.sleep.assert_called_once_with(7)
        self.assertEqual(self.urlopen.call_count, 2)
        self.assertEqual(result['records'], 1)

    def test_service_unavailable_honors_retry_after_date(self):
        now = datetime(2030, 1, 1, tzinfo=timezone.utc)
        retry_at = format_datetime(now + timedelta(seconds=12), usegmt=True)
        self.urlopen.side_effect = [self.http_error(503, retry_at), io.BytesIO(self.raw)]
        with patch.object(extract, 'datetime', wraps=datetime) as clock:
            clock.now.return_value = now
            self.download()
        self.sleep.assert_called_once_with(12)

    def test_invalid_retry_after_uses_backoff(self):
        self.urlopen.side_effect = [self.http_error(429, 'invalid'), io.BytesIO(self.raw)]
        self.download()
        self.sleep.assert_called_once_with(2)

    def test_long_retry_after_stops_without_retrying_early(self):
        self.urlopen.side_effect = self.http_error(429, '61')
        with self.assertRaisesRegex(RuntimeError, 'server requested a retry'):
            self.download()
        self.urlopen.assert_called_once()
        self.sleep.assert_not_called()
        self.assertEqual(list(self.directory.iterdir()), [])

    def test_permanent_http_error_stops_immediately(self):
        self.urlopen.side_effect = self.http_error(404)
        with self.assertLogs(level='ERROR'), self.assertRaises(HTTPError):
            self.download()
        self.urlopen.assert_called_once()
        self.sleep.assert_not_called()

    def test_interrupted_download_retries_from_the_beginning(self):
        interrupted = MagicMock()
        interrupted.__enter__.return_value.read.side_effect = [self.raw[:4], TimeoutError()]
        self.urlopen.side_effect = [interrupted, self.http_error(502), io.BytesIO(self.raw)]
        with self.assertLogs(level='WARNING'):
            self.download()
        self.assertEqual(self.sleep.call_args_list, [call(2), call(4)])
        self.assertEqual([x.kwargs['timeout'] for x in self.urlopen.call_args_list], [120, 120, 120])
        self.assertEqual((self.directory / 'records.json').read_bytes(), self.raw)
        self.assertFalse((self.directory / 'records.json.part').exists())

    def test_wrapped_timeout_stops_after_three_attempts(self):
        self.urlopen.side_effect = URLError(TimeoutError())
        with self.assertLogs(level='WARNING'), self.assertRaises(URLError):
            self.download()
        self.assertEqual(self.urlopen.call_count, 3)
        self.assertEqual(self.sleep.call_args_list, [call(2), call(4)])
        self.assertEqual(list(self.directory.iterdir()), [])

    def test_integrity_failure_stops_and_removes_partial_file(self):
        self.urlopen.return_value = io.BytesIO(b'invalid data')
        with self.assertRaisesRegex(ValueError, 'Integrity mismatch'):
            self.download()
        self.urlopen.assert_called_once()
        self.sleep.assert_not_called()
        self.assertEqual(list(self.directory.iterdir()), [])

