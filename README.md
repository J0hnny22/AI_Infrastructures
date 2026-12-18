# MediFlow - Healthcare Data Engineering Pipeline

MediFlow is an academic data engineering project that implements an end-to-end **ETL (Extract, Transform, Load) pipeline using the Medallion Architecture**. It retrieves synthetic clinical data from GitHub, cleans and transforms it, and loads it into a relational database accessible through a REST API.

## Authors

- Joan Enric Peiró
- Laia Torras
- Malena Nieto
- Héctor Núñez Carpio

## Getting started

You’ll need Git, Docker running with Compose v2, and internet access for the first build and dataset download.

From the repository root at the submitted version, copy the environment template on your first run.

```bash
cp .env.example .env
```

In `.env`, set `POSTGRES_PASSWORD` for the local database and `PATIENT_PSEUDONYM_KEY` to a private random value for Silver. Keep both values for repeat runs. [Silver privacy policy](silver/README.md)

```bash
docker compose up --build -d
docker compose ps -a
```

Bronze, Silver and Gold should finish with `Exited (0)`. PostgreSQL and Serving should show `healthy`. The first run downloads about 196 MB of source data and can take several minutes. Use `docker compose logs -f` to follow the run and Ctrl+C to stop following the logs.

Open the [dashboard](http://localhost:8000/), [health endpoint](http://localhost:8000/health), or [Swagger UI](http://localhost:8000/docs).

Use `docker compose down` to stop the stack. Generated files stay in `data/`, and PostgreSQL keeps its data in the `postgres_data` volume. Starting the stack again refreshes the loaded tables without duplicating rows.

## Dashboard questions

What patterns in documented symptoms, working diagnoses, and facility activity appear in cleaned synthetic encounters?

- Which working diagnoses are most frequently documented alongside a selected symptom?
- How do patient dispositions and visit durations vary by facility?
- How does encounter volume change over time across facilities?

## Architecture

```mermaid
flowchart TD
    S[GitHub Releases: two raw JSON datasets] -->|HTTP GET| B
    B[Container 1: Bronze - Extraction] -->|Raw JSON and manifest| V
    V[Container 2: Silver - Cleaning] -->|silver.db and quality reports| G
    G[Container 3: Gold - Analytics] -->|gold.db and manifest| L
    L[Container 4: Serving - Loading and API] --> A[Dashboard and FastAPI REST API]
    L --> D[(Container 5: PostgreSQL)]
    classDef bronze fill:#a56b46,color:#fff,stroke:#855132
    classDef silver fill:#697887,color:#fff,stroke:#536170
    classDef gold fill:#d5b04a,color:#222,stroke:#a78732
    class B bronze
    class V silver
    class G gold
```

Bronze, Silver and Gold run sequentially and exit when complete. Serving loads Gold into a dedicated PostgreSQL container and remains running to expose the API. Each layer stores its output locally and reads the preceding layer in read-only mode. PostgreSQL uses a persistent Docker volume.

## Team and responsibilities

| Team member | Git branch | Container | Responsibility |
| --- | --- | --- | --- |
| Joan Enric | `Joan-Enric` | Bronze | HTTP extraction, integrity verification and raw data ingestion |
| Malena | `Malena` | Silver | Deduplication, normalization, validation and data quality reporting |
| Laia | `Laia` | Gold | SQL transformations, enrichment and analytical modeling |
| Hector | `Hector` | Serving | Relational database loading, REST API and Docker Compose orchestration |

## Data source

The original JSON files are hosted in [GitHub Releases — v1.0.0](https://github.com/J0hnny22/synthetic-healthcare-data/releases/tag/v1.0.0) and retrieved automatically by the pipeline.

| Dataset | Raw records |
| --- | ---: |
| [Clinical encounters](https://github.com/J0hnny22/synthetic-healthcare-data/releases/download/v1.0.0/synthetic_clinical_encounters_raw.json) | 52,000 |
| [Clinical events](https://github.com/J0hnny22/synthetic-healthcare-data/releases/download/v1.0.0/synthetic_clinical_events_raw.json) | 160,000 |
| **Total** | **212,000** |

The datasets contain symptoms, medical history, diagnoses, vital signs, test results and documented care options. They intentionally include duplicates, missing values, inconsistent formats and units, invalid measurements and irrelevant information.

## Medallion layers

The excerpts below follow the same synthetic encounter through all three layers.

### 1. Bronze - Extract and preserve

Bronze keeps each verified download in `data/bronze/snapshots/<run-id>/`. This excerpt from `synthetic_clinical_encounters_raw.json` shows the original date format and disposition spelling. [Bronze guide](bronze/README.md)

```json
{
  "encounter_id": "ENC-SYN-0000848",
  "visit": {
    "arrived_at": "23/10/2026 12:52",
    "departed_at": "2026-10-23T14:52:00Z"
  },
  "clinical": {"disposition": "unkown"}
}
```

### 2. Silver - Clean and validate

Silver deduplicates, normalizes and validates records, and pseudonymizes patient IDs. The `encounters` table in `data/silver/silver.db` contains the normalized UTC timestamps and disposition. [Silver guide](silver/README.md)

```json
{
  "encounter_id": "ENC-SYN-0000848",
  "arrived_at": "2026-10-23T12:52:00Z",
  "departed_at": "2026-10-23T14:52:00Z",
  "disposition": "unknown"
}
```

### 3. Gold - Enrich and aggregate

Gold creates ten analytical tables in `data/gold/gold.db`. This `encounter_summary` excerpt shows the visit date, duration and linked event count. [Gold guide](gold/README.md)

```json
{
  "encounter_id": "ENC-SYN-0000848",
  "visit_date": "2026-10-23",
  "visit_duration_minutes": 120.0,
  "event_count": 3
}
```

## Serving

Loads the Gold tables into PostgreSQL and serves a dashboard and REST API through FastAPI. See the [Serving](serving/README.md), [PostgreSQL](postgres/README.md), and [dashboard](dashboard/README.md) documentation.

Once Serving is healthy, open [encounter ENC-SYN-0000848](http://localhost:8000/encounters/ENC-SYN-0000848) to see the loaded summary and its event details.

## Technology stack

Python 3.12 · JSON · SQLite · PostgreSQL · SQL · FastAPI · Docker · Docker Compose · GitHub

## Offline replay

Use the Compose project that built the Silver and Gold images, the configured `.env`, and a complete Bronze snapshot. Use the same `PATIENT_PSEUDONYM_KEY` to reproduce the same patient pseudonyms. Replace `RUN_ID` with the folder name under `data/bronze/snapshots/`.

```bash
docker compose run --rm --no-deps --pull never -e BRONZE_RUN_ID=RUN_ID silver
```

After Silver exits successfully, run Gold.

```bash
docker compose run --rm --no-deps --pull never gold
```

Silver and Gold rebuild from the saved files without downloading anything. Confirm the selected `bronze_run_id` in `data/silver/manifest.json` and `data/gold/manifest.json`.

Replay refreshes the Silver and Gold outputs. To keep your current outputs, set `MEDIFLOW_DATA_DIR` in your shell to a separate directory and copy the snapshot into its `bronze/snapshots/` folder. To refresh the database from the rebuilt Gold output, follow the [PostgreSQL refresh instructions](postgres/README.md#tests-and-refresh).

## REST API

Base URL: `http://localhost:8000`

Full interactive documentation: [Swagger UI](http://localhost:8000/docs).

| Example endpoint | Description |
| --- | --- |
| `GET /health` | API and database status |
| `GET /encounters` | List clinical encounters |
| `GET /encounters/{encounter_id}` | Retrieve encounter details |
| `GET /symptoms/{symptom}/diagnoses` | Explore documented diagnosis associations |
| `GET /statistics/overview` | Overall statistics |
| `GET /quality` | Data quality metrics |

## Data quality

Expected results for the original v1.0.0 datasets:

| Metric | Records |
| --- | ---: |
| Raw records | 212,000 |
| Duplicate-ID rows removed | 19,000 |
| Additional quarantined records | 6,293 |
| Accepted records | **186,707** |

The Gold layer produces ten analytical tables. Actual processing results are available through the generated reports and API.

## Automated tests

```bash
docker compose build
docker compose run --rm --no-deps bronze python -m unittest discover -v
docker compose run --rm --no-deps silver python -m unittest discover -v
docker compose run --rm --no-deps gold python -m unittest discover -v
docker compose run --rm --no-deps -e MEDIFLOW_DATABASE=sqlite serving python -m unittest -v test_api test_load
docker compose run --rm --no-deps serving python -m unittest -v dashboard.test_dashboard
docker compose up -d --wait postgres
docker compose run --rm --no-deps serving python -m unittest -v postgres.test_api postgres.test_load
```

## Disclaimer

> **Academic use only:** All clinical information is synthetic. This project is not a medical device, diagnostic tool or prescribing system. The results must not be used for real patient care.
