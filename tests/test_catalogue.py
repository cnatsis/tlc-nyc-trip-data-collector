import pytest

from catalogue import discover
from conftest import FIXTURES
from trip_record import TripRecordFile

PAGE = (FIXTURES / "catalogue_page.html").read_text()


def test_discovers_trip_record_files_sorted_and_deduplicated():
    files = discover(PAGE)

    assert [f.name for f in files] == [
        "fhv_tripdata_2023-12.parquet",
        "fhv_tripdata_2024-01.parquet",
        "fhvhv_tripdata_2024-01.parquet",
        "green_tripdata_2024-01.parquet",
        "yellow_tripdata_2023-12.parquet",
        "yellow_tripdata_2024-01.parquet",
    ]


def test_strips_whitespace_from_urls():
    assert all(f.url == f.url.strip() for f in discover(PAGE))


def test_ignores_non_trip_record_links():
    names = {f.name for f in discover(PAGE)}
    assert "some_other_dataset.parquet" not in names
    assert all(n.endswith("_tripdata_" + n.split("_tripdata_")[1]) for n in names)


def test_empty_page_yields_nothing():
    assert discover("<html></html>") == []


@pytest.mark.parametrize("url, trip_type, month", [
    ("https://x/trip-data/yellow_tripdata_2010-06.parquet", "yellow", "2010-06"),
    ("https://x/trip+data/fhvhv_tripdata_2021-05.parquet ", "fhvhv", "2021-05"),
    ("https://x/trip-data/fhv_tripdata_2018-04.parquet", "fhv", "2018-04"),
])
def test_trip_record_file_from_url(url, trip_type, month):
    file = TripRecordFile.from_url(url)
    assert (file.trip_type, file.month, file.url) == (trip_type, month, url.strip())
    assert file.name == f"{trip_type}_tripdata_{month}.parquet"


@pytest.mark.parametrize("url", [
    "https://x/misc/taxi_zone_lookup.csv",
    "https://x/trip-data/purple_tripdata_2024-01.parquet",
    "https://x/trip-data/yellow_tripdata_2024-1.parquet",
])
def test_trip_record_file_rejects_other_names(url):
    with pytest.raises(ValueError):
        TripRecordFile.from_url(url)
