# Serving — Hector

`load.py` reads the Gold manifest, builds a separate temporary relational database, defines constraints and indexes, inserts ten tables, validates counts and integrity and replaces the final database only after success. `api.py` uses read-only connections and parameterized queries. `main.py` loads the database before launching Uvicorn. API is local only through Compose. `/docs` provides Swagger UI.

Build: `docker build -t mediflow-serving ./serving`.
Test: `docker run --rm mediflow-serving python -m unittest discover -v`.

The standalone Serving image uses the SQLite loader above. In Compose, Serving connects to the dedicated [PostgreSQL service](../postgres/README.md). The API routes are shared by both database backends.

The Dockerfile pins the Python base image by digest. [requirements.txt](requirements.txt) locks the direct and transitive Python dependencies used by Serving and its tests. The build installs the listed versions and runs `pip check`. Update the affected pins together when changing a dependency.

