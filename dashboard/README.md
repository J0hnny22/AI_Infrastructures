# MediFlow dashboard

With the pipeline running through Compose, open [the dashboard](http://127.0.0.1:8000/). Serving mounts this folder read-only and serves the HTML, CSS, JavaScript, and aggregate API. The page uses local assets and PostgreSQL tables loaded from Gold.

| Question | Chart and source |
| --- | --- |
| Which working diagnoses are documented alongside a symptom? | The symptom filter ranks diagnoses by encounter count. Shares use all distinct encounters with that symptom, including records without a working diagnosis. The chart groups codes for the same diagnosis label and combines entries beyond the first five. Sources are `encounter_symptoms` and `symptom_diagnosis`. |
| How do dispositions and visit durations vary by facility? | Stacked bars compare disposition shares across all encounters at each facility. Mean duration weights each daily mean by its number of valid durations. Records with missing durations are counted in the denominator shown under each bar. Source is `facility_daily`. |
| How does encounter volume change over time by facility? | The monthly trend can show all facilities or a single facility. Undated encounters are counted below the graph, and months without visits within the date range show zero. Source is `facility_daily`. |

The dashboard uses synthetic data for descriptive analysis. These associations do not provide clinical guidance.

## Test

```bash
docker compose run --rm --no-deps serving python -m unittest -v dashboard.test_dashboard
```

The tests use an in-memory fixture and check routes, denominator handling, unknown data, grouping and weighted durations. With the full pipeline running, the dashboard data is available through `GET /api/dashboard/overview` and `GET /api/dashboard/diagnoses?symptom=fever`.
