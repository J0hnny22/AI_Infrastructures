"""Download immutable source data; never clean it in Bronze."""
import hashlib
import json
import logging
import os
import socket
import tempfile
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from http.client import IncompleteRead
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

BASE = os.getenv('SOURCE_BASE_URL', 'https://github.com/J0hnny22/synthetic-healthcare-data/releases/download/v1.0.0').rstrip('/')
OUT = Path(os.getenv('DATA_ROOT', '/data')) / 'bronze'
MAX_ATTEMPTS = 3
MAX_RETRY_WAIT = 60
RETRYABLE_STATUSES = {408, 429, 500, 502, 503, 504}
FILES = {
    'synthetic_clinical_encounters_raw.json': (52000, 117430038, 'c468d4af52880d923dfd9a0c8c7014583ff15346cbbb97f002ce8318e52d7960'),
    'synthetic_clinical_events_raw.json': (160000, 78841614, '66c34bf2c1a68d8d2d269aeaa5520272a7bbc2fe9c16daa0e0a60f0780b344b2'),
}

def validate(path, expected):
    count, size, digest = expected
    with path.open('rb') as f:
        actual = hashlib.file_digest(f, 'sha256').hexdigest()
    if path.stat().st_size != size or actual != digest:
        raise ValueError(f'Integrity mismatch: {path.name}')
    with path.open(encoding='utf-8') as f:
        rows = json.load(f)
    if not isinstance(rows, list) or len(rows) != count or not all(isinstance(x, dict) for x in rows):
        raise ValueError(f'Invalid records: {path.name}')
    return {'records': count, 'size_bytes': size, 'sha256': actual}


def is_retryable(error):
    if isinstance(error, HTTPError):
        return error.code in RETRYABLE_STATUSES
    if isinstance(error, URLError):
        error = error.reason
    if isinstance(error, socket.gaierror):
        return error.errno == socket.EAI_AGAIN
    return isinstance(error, (TimeoutError, ConnectionError, IncompleteRead))


def retry_delay(error, attempt):
    backoff = 2 ** attempt
    if not isinstance(error, HTTPError) or error.headers is None:
        return backoff
    value = error.headers.get('Retry-After', '').strip()
    try:
        if value.isascii() and value.isdigit():
            return max(backoff, float(value))
        retry_at = parsedate_to_datetime(value)
    except (ValueError, OverflowError):
        return backoff
    if retry_at.tzinfo is None:
        retry_at = retry_at.replace(tzinfo=timezone.utc)
    return max(backoff, (retry_at - datetime.now(timezone.utc)).total_seconds())


def download(directory, name, expected):
    target = directory / name
    part = target.with_suffix('.json.part')
    url = f'{BASE}/{name}'
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            request = Request(url, headers={'User-Agent': 'MediFlow-academic/1.0'})
            with urlopen(request, timeout=120) as response, part.open('wb') as f:
                while chunk := response.read(1024 * 1024):
                    f.write(chunk)
            result = validate(part, expected)
            part.replace(target)
            logging.info('Validated %s: %s records', name, result['records'])
            return {'filename': name, 'url': url, **result}
        except (URLError, TimeoutError, ConnectionError, IncompleteRead) as error:
            if isinstance(error, HTTPError):
                error.close()
            if attempt == MAX_ATTEMPTS or not is_retryable(error):
                logging.error('Download failed for %s on attempt %s/%s: %s', name, attempt, MAX_ATTEMPTS, error)
                raise
            delay = retry_delay(error, attempt)
            if delay > MAX_RETRY_WAIT:
                raise RuntimeError(f'{name}: server requested a retry delay above {MAX_RETRY_WAIT}s') from error
            logging.warning(
                'Attempt %s/%s failed for %s: %s. Retrying in %.1fs',
                attempt, MAX_ATTEMPTS, name, error, delay,
            )
        finally:
            part.unlink(missing_ok=True)
        time.sleep(delay)

def main():
    snapshots = OUT / 'snapshots'
    snapshots.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.pending-', dir=snapshots) as temporary:
        pending = Path(temporary)
        files = [download(pending, name, expected) for name, expected in FILES.items()]
        finished = datetime.now(timezone.utc)
        run_id = finished.strftime('%Y%m%dT%H%M%S%fZ') + '-' + pending.name.removeprefix('.pending-')
        result = {
            'status': 'success',
            'dataset_version': 'v1.0.0',
            'ingested_at': finished.isoformat(),
            'run_id': run_id,
            'files': files,
        }
        (pending / 'manifest.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
        pending.rename(snapshots / run_id)
    logging.info('Bronze snapshot %s: %s records from %s', run_id, sum(x['records'] for x in files), BASE)

if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO, format='%(levelname)s %(message)s')
    main()

