# Bronze — Joan-Enric

`extract.py` retrieves both public GitHub release assets through HTTP and checks SHA-256, byte size and JSON record count. JSON validation parses one file at a time. Allocate at least 4 GB RAM for Docker overall.

Bronze allows three attempts per asset, each with a 120-second socket timeout. It retries timeouts, temporary DNS and connection errors, interrupted reads, and HTTP `408`, `429`, `500`, `502`, `503` and `504`. The usual waits are two and four seconds. A valid `Retry-After` delay or UTC date can increase the wait. If the server requests a wait above 60 seconds, the run stops with a clear error. Permanent HTTP errors and validation failures stop immediately.

Each successful run publishes the unmodified files and `manifest.json` together in `data/bronze/snapshots/<run-id>/`. The ID starts with the UTC completion timestamp. Earlier snapshots remain available if a download fails. Silver selects the latest completed snapshot by default and can still read the old flat Bronze folder when no snapshots exist.

## Replay a snapshot

From the repository root, build Silver and Gold if needed. Copy a run ID from the Bronze log or the snapshot directory and replace `RUN_ID` below.

```bash
docker compose run --rm --no-deps -e BRONZE_RUN_ID=RUN_ID silver
docker compose run --rm --no-deps gold
```

These commands reuse the local images and read the selected raw files without starting Bronze. Run Gold after Silver succeeds. Both stages refresh their outputs, so use a separate `MEDIFLOW_DATA_DIR` with a copy of the snapshot if you want to keep current results. The Bronze run ID appears in both output manifests and in the load report after loading Gold.

Build: `docker build -t mediflow-bronze ./bronze`.
Test: `docker run --rm mediflow-bronze python -m unittest discover -v`.

