# TLC New York City trip data collector

* [Scope](#scope)
* [Run](#run)
    + [Manually](#manually)
    + [Docker](#docker)
+ [Versions](#versions)

## Scope

This project is used to automatically download all files that are uploaded to the Taxi and Limousine Commission (TLC)
Trip Record Data for taxi trips in New York City, plus the taxi zone lookup table.

## Run

### Manually

```bash
# Create virtual environment (Optional)
python3 -m venv venv
source venv/bin/activate

# Install requirements
pip install -r requirements.txt

# Run
python3 main.py
```

Files are stored under `data/`:

* Trip record files in `data/<trip type>/`, e.g. `data/yellow/yellow_tripdata_2024-01.parquet`
* The taxi zone lookup table in `data/lookup/taxi_zone_lookup.csv`

Re-running only downloads files that are new or not yet valid. The list of discovered URLs is written to
`tlc_nyc_data_url_list.txt`.

### Tests

```bash
pip install -r requirements-dev.txt
pytest
```

### Docker

In order to run the application using `Docker` & `docker-compose`, run the following script. This script produces a
Docker image named `com.github.cnatsis/tlc-nyc-trip-data-collector:latest`

```bash
./run_docker.sh
```

### Versions

**Python:** 3.15
