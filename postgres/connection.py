"""Run Serving's queries in read-only PostgreSQL transactions."""
import psycopg
from psycopg.rows import dict_row

DatabaseError = psycopg.Error


def rows(statement, params=()):
    # Serving uses SQLite's positional placeholders in its shared queries.
    statement = statement.replace('?', '%s')
    with psycopg.connect(connect_timeout=5, row_factory=dict_row) as db:
        db.read_only = True
        return db.execute(statement, params).fetchall()
