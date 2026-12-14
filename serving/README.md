# Serving — Hector

`load.py` reads the Gold manifest, builds a separate temporary relational database, defines constraints and indexes, inserts ten tables, validates counts and integrity and replaces the final database only after success. `api.py` uses read-only connections and parameterized queries. `main.py` loads the database before launching Uvicorn. API is local only through Compose. `/docs` provides Swagger UI.

Build: `docker build -t mediflow-serving ./serving`.
Test: `docker run --rm mediflow-serving python -m unittest discover -v`.

The standalone Serving image uses the SQLite loader above. In Compose, Serving connects to the dedicated [PostgreSQL service](../postgres/README.md). The API routes are shared by both database backends.

