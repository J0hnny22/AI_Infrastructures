"""Load Gold's SQLite tables into PostgreSQL in one transaction."""
import json
import os
import sqlite3
from contextlib import closing
from pathlib import Path

import psycopg
from psycopg import sql
from psycopg.types.json import Jsonb

ROOT = Path(os.getenv('DATA_ROOT', '/data'))
IN, OUT = ROOT / 'gold', ROOT / 'serving'
SCHEMA_FILE = Path(__file__).with_name('schema.sql')
SCHEMA_VERSION = 1
TABLES = (
    'encounter_summary',
    'symptom_diagnosis',
    'diagnosis_medication',
    'facility_daily',
    'clinical_event_details',
    'quality_metrics',
    'encounter_symptoms',
    'encounter_causes',
    'encounter_medications',
    'encounter_care_options',
)
DETAIL_TABLES = {
    'clinical_event_details', 'encounter_symptoms', 'encounter_causes',
    'encounter_medications', 'encounter_care_options',
}
MIXED_EVENT_FIELDS = {'abnormal_flag', 'written_instructions_provided'}


def copy_table(source, destination, table):
    # Keep the original display order of each encounter's detail rows.
    select_columns = '*, rowid AS source_row_number' if table in DETAIL_TABLES else '*'
    source_rows = source.execute(f'SELECT {select_columns} FROM "{table}"')
    columns = [column[0] for column in source_rows.description]
    json_indexes = []
    if table == 'clinical_event_details':
        json_indexes = [
            i for i, column in enumerate(columns) if column in MIXED_EVENT_FIELDS
        ]
    statement = sql.SQL('COPY {} ({}) FROM STDIN').format(
        sql.Identifier(table), sql.SQL(', ').join(map(sql.Identifier, columns))
    )
    with destination.cursor() as cursor, cursor.copy(statement) as copy:
        for row in source_rows:
            if json_indexes:
                row = list(row)
                for i in json_indexes:
                    if row[i] is not None:
                        row[i] = Jsonb(row[i])
            copy.write_row(row)


def load_database():
    manifest = json.loads((IN / 'manifest.json').read_text(encoding='utf-8'))
    if (
        manifest.get('status') != 'success'
        or manifest.get('schema_version') != 1
        or set(manifest.get('tables', {})) != set(TABLES)
    ):
        raise ValueError('Expected a complete Gold schema version 1 manifest')

    OUT.mkdir(parents=True, exist_ok=True)
    report_path = OUT / 'load_report.json'
    pending_report = report_path.with_suffix('.tmp')
    source_uri = (IN / 'gold.db').resolve().as_uri() + '?mode=ro'
    table_names = sql.SQL(', ').join(map(sql.Identifier, TABLES))
    counts = {}

    with (
        closing(sqlite3.connect(source_uri, uri=True)) as source,
        psycopg.connect(autocommit=True, connect_timeout=5) as db,
    ):
        # Serialize refreshes, including publication of the load report.
        db.execute("SELECT pg_advisory_lock(hashtext('mediflow_load'))")
        with db.transaction():
            db.execute(SCHEMA_FILE.read_text(encoding='utf-8'))
            db.execute(sql.SQL('TRUNCATE {}').format(table_names))
            for table in TABLES:
                copy_table(source, db, table)
                count = db.execute(
                    sql.SQL('SELECT COUNT(*) FROM {}').format(sql.Identifier(table))
                ).fetchone()[0]
                expected = manifest['tables'][table]
                if count != expected:
                    raise ValueError(f'Gold count mismatch for {table}: expected {expected}, loaded {count}')
                counts[table] = count
            report = {
                'status': 'success',
                'schema_version': SCHEMA_VERSION,
                'upstream_ingested_at': manifest['upstream_ingested_at'],
                'bronze_run_id': manifest.get('bronze_run_id'),
                'tables': counts,
            }
            pending_report.write_text(json.dumps(report, indent=2), encoding='utf-8')
        pending_report.replace(report_path)
    print(json.dumps(counts, indent=2))


if __name__ == '__main__':
    load_database()
