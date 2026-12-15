# MediFlow - Healthcare Data Engineering Pipeline

MediFlow is an academic data engineering project that implements an end-to-end **ETL (Extract, Transform, Load) pipeline using the Medallion Architecture**. It retrieves synthetic clinical data from GitHub, cleans and transforms it, and loads it into a relational database accessible through a REST API.

## Authors

- Joan Enric Peiró
- Laia Torras
- Malena Nieto
- Héctor Núñez Carpio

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

### 1. Bronze - Extract and preserve

Downloads the original JSON files, verifies their checksums, sizes and record counts, and keeps each run in a dated folder. [Snapshots and offline replay](bronze/README.md).

### 2. Silver - Clean and validate

Removes duplicates, normalizes values and units, validates relationships and quarantines invalid records. Produces `silver.db` and data quality reports. [Documentation](silver/README.md).

### 3. Gold - Enrich and aggregate

Uses SQL joins and aggregations to create ten analytical tables in `gold.db`, including encounter summaries, symptom-diagnosis associations and facility statistics. [Documentation](gold/README.md).

### 4. Serving - Load and expose

Loads the Gold tables into PostgreSQL and serves a dashboard and REST API through FastAPI. See the [Serving](serving/README.md), [PostgreSQL](postgres/README.md), and [dashboard](dashboard/README.md) documentation.

## Technology stack

Python 3.12 · JSON · SQLite · PostgreSQL · SQL · FastAPI · Docker · Docker Compose · GitHub

## Getting started

**Requirements:** Git, Docker with Compose v2, internet access and the original datasets published in the specified GitHub release. Python is not required on the host machine.

From the root of the cloned repository, copy `.env.example` to `.env`. Set `POSTGRES_PASSWORD` for the local database and `PATIENT_PSEUDONYM_KEY` to a private random value for Silver. Keep both values for repeat runs. [Silver privacy policy](silver/README.md).

```bash
docker compose up --build -d
```

Monitor logs and check service status:

```bash
docker compose logs -f
docker compose ps -a
```

Bronze, Silver and Gold should finish with `Exited (0)`. PostgreSQL and Serving should show `healthy`. Open the [dashboard](http://localhost:8000/) or [Swagger UI](http://localhost:8000/docs) once Serving is ready.

To stop the pipeline:

```bash
docker compose down
```

Generated files remain in `data/` and database contents remain in the `postgres_data` volume. Stopping and starting the stack runs a full refresh that replaces the loaded tables without duplicating rows.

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
