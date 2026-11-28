# Glossary

**Trip Record File**: one monthly parquet file of TLC trip records for a single trip type (yellow, green, fhv, fhvhv), e.g. `yellow_tripdata_2024-01.parquet`. Listed on the TLC Trip Record Data page and served from S3/CloudFront.

**Fetch**: download, verify (readable parquet, expected length) and place one Trip Record File in the data directory. A file only appears under its final name after a successful fetch. Implemented by `fetch.fetch_all`.
