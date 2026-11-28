# Glossary

**Trip Record File**: one monthly parquet file of TLC trip records for a single trip type (yellow, green, fhv, fhvhv), e.g. `yellow_tripdata_2024-01.parquet`. Listed on the TLC Trip Record Data page and served from S3/CloudFront.

**Fetch**: download one Trip Record File, check its length, and place it in the local store. A file only appears under its final name after a successful fetch. Implemented by `fetch.fetch_all`.

**Local store**: the on-disk collection of Trip Record Files (`data/`). Owns the layout, what counts as a valid file (readable parquet footer), and atomic placement. Implemented by `store.LocalStore`.

**Collection run**: one execution of `main.py`: discover Trip Record Files on the TLC page, ask the local store which are missing or invalid, fetch only those. Re-running is safe and cheap.
