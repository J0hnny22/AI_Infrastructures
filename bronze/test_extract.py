import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import URLError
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

