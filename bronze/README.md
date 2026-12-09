# Bronze — Joan-Enric

`extract.py` retrieves both public GitHub release assets through HTTP, streams to temporary files, retries failures, checks SHA-256, byte size and JSON record count, and publishes `manifest.json` only after both are valid. JSON validation parses one file at a time; allocate at least 4 GB RAM for Docker overall. No clinical fields are changed. Only `/data/bronze` is written.

Build: `docker build -t mediflow-bronze ./bronze`.
Test: `docker run --rm mediflow-bronze python -m unittest discover -v`.

