import hashlib
import tempfile
import unittest
from pathlib import Path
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

