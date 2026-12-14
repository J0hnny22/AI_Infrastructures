# PostgreSQL

`Dockerfile` builds the database image from the pinned PostgreSQL base and initializes the [schema](schema.sql) when the database volume is first created. Compose mounts this folder read-only in Serving so it can use the PostgreSQL loader and connection.

Serving runs `postgres.load` after Gold completes and PostgreSQL is healthy. The loader reads `gold.db` and its manifest in read-only mode, copies the ten tables, and verifies their row counts before committing. A count or constraint failure rolls back the refresh. `data/serving/load_report.json` records the last successful load.

PostgreSQL supports the relational keys and joins used by the API, applies constraints during each load, and persists the data in the `postgres_data` Docker volume. SQLite remains the format for Silver and Gold. The only published port is the API on localhost. Compose waits for both Gold and PostgreSQL before starting Serving. FastAPI uses read-only transactions, and `/health` checks the database. Swagger UI is available at `/docs`.

## Schema and keys

The version 1 schema is defined in [schema.sql](schema.sql).

| Tables | Keys |
| --- | --- |
| `encounter_summary` | `encounter_id` primary key |
| `clinical_event_details` | `event_id` primary key and `encounter_id` foreign key |
| `encounter_symptoms`, `encounter_causes`, `encounter_medications`, `encounter_care_options` | `encounter_id` foreign keys |
| `symptom_diagnosis` | Unique by symptom, diagnosis and diagnosis code |
| `diagnosis_medication` | Unique by diagnosis, diagnosis code and medication |
| `facility_daily` | Unique by facility and visit date |
| `quality_metrics` | Dataset and metric form the primary key |

Gold date strings and JSON text are kept in their existing formats. Two event fields use JSONB to preserve mixed string and number values. The loader keeps the Gold row order for the arrays in encounter details.

## Tests and refresh

Use the root setup instructions to configure `.env`. Build the images and start PostgreSQL before running the integration tests. The tests use temporary schemas.

```bash
docker compose build postgres serving
docker compose up -d --wait postgres
docker compose run --rm --no-deps serving python -m unittest -v postgres.test_api postgres.test_load
```

To reload an existing Gold result into a running PostgreSQL service, run `docker compose run --rm --no-deps serving python -m postgres.load`. For an isolated Compose run, choose a separate project name and set `MEDIFLOW_DATA_DIR` to a separate data directory and `MEDIFLOW_PORT` to an unused host port.
