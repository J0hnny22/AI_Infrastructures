# Gold — Laia

`aggregate.py` validates Silver counts, attaches its database read-only, executes `queries.sql`, writes ten analytical tables to `gold.db`, imports quality metrics and validates record counts and percentage ranges. Child tables are aggregated independently to avoid multiplying encounters. The output `manifest.json` is written last.

Association percentages describe synthetic records only, not disease probabilities or treatment recommendations. Laboratory payload attributes are extracted but not comprehensively normalized; numeric values that are JSON numbers populate the numeric column, other values remain in text and raw payload.

Build: `docker build -t mediflow-gold ./gold`.
Test: `docker run --rm mediflow-gold python -m unittest discover -v`.
