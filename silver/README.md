# Silver — Malena

`transform.py` verifies the Bronze manifest and checksums, removes exact and conflicting duplicates, selects revisions deterministically, normalizes categories and symptom aliases, converts vital sign units, parses dates, records invalid values and missing data, and quarantines unlinked or mismatched events. Unknown data is kept null, not imputed. Original raw bytes remain in Bronze.

Outputs: `silver.db` (six typed relational tables), `quality_report.json`, `quality_issues.jsonl`, `quarantine.jsonl`, `manifest.json`. UTC strings are stored in SQLite. Naive dates are interpreted as UTC. Slash dates with AM/PM are US-style, otherwise European-style. Numeric ranges are broad engineering checks. Revision ties use a deterministic hash ranking and are logged.

## Privacy

MediFlow uses synthetic data. Silver checks encounter and event links using the source IDs in memory, then stores an HMAC-SHA-256 pseudonym in each `patient_id` column. Matching records receive the same pseudonym and missing IDs stay null. Use the pseudonym returned by an encounter when calling `/patients/{patient_id}/encounters`.

Set `PATIENT_PSEUDONYM_KEY` to a private random value in the ignored `.env` file. Keep the same key for repeat runs and offline replay if you need the exact same pseudonyms. A different key changes the pseudonyms while preserving the relationships and aggregate counts.

Issue files record the field and reason. Quarantine records the reason, source record ID when present, and row fingerprint for lookup in Bronze. The full raw rows stay in the local Bronze snapshots. Event payloads retain the fields used for analysis, omit notes and unlisted fields, and redact source-style patient IDs in retained values. These controls demonstrate pseudonymization and minimization for this synthetic dataset.

Build: `docker build -t mediflow-silver ./silver`.
Test: `docker run --rm mediflow-silver python -m unittest discover -v`.
