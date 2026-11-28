# Glossary

**Trip Record File**: one monthly parquet file of TLC trip records for a single trip type (yellow, green, fhv, fhvhv), named `<trip_type>_tripdata_<YYYY-MM>.parquet`, e.g. `yellow_tripdata_2024-01.parquet`. Links whose name doesn't follow this convention are not Trip Record Files. Implemented by `trip_record.TripRecordFile`.

**Zone lookup file**: the TLC taxi zone lookup table (`taxi_zone_lookup.csv`), mapping `LocationID` (used in Trip Record Files) to borough, zone and service zone. Implemented by `trip_record.ZoneLookupFile`.

**Catalogue file**: either a Trip Record File or the zone lookup file; anything the catalogue lists and the local store holds (`trip_record.CatalogueFile`).

**Catalogue**: the set of catalogue files currently linked from the TLC Trip Record Data page. `catalogue.discover(page_source)` extracts it from the page HTML; `catalogue.fetch_catalogue_page()` gets that HTML.

**Fetch**: download one catalogue file, check its length, and place it in the local store. A file only appears under its final name after a successful fetch. Implemented by `fetch.fetch_all`.

**Local store**: the on-disk collection of catalogue files, laid out as `data/<trip_type>/<name>` and `data/lookup/taxi_zone_lookup.csv`. Owns the layout, what counts as a valid file (readable parquet footer; for the zone lookup, a UTF-8 CSV with a `LocationID` header and at least one row), and atomic placement. Implemented by `store.LocalStore`.

**Collection run**: one execution of `main.py`: read the catalogue, ask the local store which files are missing or invalid, fetch only those. Re-running is safe and cheap.
