# Silver — Malena

`transform.py` verifies the Bronze manifest and checksums, removes exact and conflicting duplicates, selects revisions deterministically, normalizes categories and symptom aliases, converts vital sign units, parses dates, records invalid values and missing data, and quarantines unlinked or mismatched events. Unknown data is kept null, not imputed. Original raw bytes remain in Bronze.

Outputs: `silver.db` (six typed relational tables), `quality_report.json`, `quality_issues.jsonl`, `quarantine.jsonl`, `manifest.json`. UTC strings are stored in SQLite. Naive dates are interpreted as UTC; slash dates with AM/PM are US-style, otherwise European-style. Numeric ranges are broad engineering checks only. Event payloads retain source values and are not medically validated. Revision ties use a deterministic hash ranking and are logged.

Build: `docker build -t mediflow-silver ./silver`.
Test: `docker run --rm mediflow-silver python -m unittest discover -v`.
