import pytest

from conftest import ZONE_LOOKUP_CSV, parquet_bytes, trip_file, zone_lookup_file
from store import InvalidFile, LocalStore


def test_path_groups_by_trip_type(tmp_path):
    file = trip_file("fhvhv", "2021-05")
    assert LocalStore(tmp_path).path(file) == tmp_path / "fhvhv" / "fhvhv_tripdata_2021-05.parquet"


def test_missing_on_absent_root_returns_all(tmp_path):
    files = [trip_file("yellow", "2024-01"), trip_file("green", "2024-01")]
    assert LocalStore(tmp_path / "nope").missing(files) == files


def test_missing_skips_valid_files_and_keeps_corrupt_ones(tmp_path):
    store = LocalStore(tmp_path)
    valid, corrupt, absent = trip_file(month="2024-01"), trip_file(month="2024-02"), trip_file(month="2024-03")
    for f, body in [(valid, parquet_bytes()), (corrupt, b"<Error>AccessDenied</Error>")]:
        store.path(f).parent.mkdir(parents=True, exist_ok=True)
        store.path(f).write_bytes(body)
    store.path(absent).with_name(absent.name + ".part").write_bytes(parquet_bytes())  # leftover staging file

    assert store.missing([valid, corrupt, absent]) == [corrupt, absent]


def test_missing_deduplicates_in_input_order(tmp_path):
    a, b = trip_file(month="2024-01"), trip_file(month="2024-02")
    assert LocalStore(tmp_path).missing([b, a, b]) == [b, a]


def test_missing_adopts_valid_files_from_old_flat_layout(tmp_path):
    store = LocalStore(tmp_path)
    file, corrupt = trip_file("green", "2019-12"), trip_file("green", "2020-01")
    body = parquet_bytes()
    (tmp_path / file.name).write_bytes(body)
    (tmp_path / corrupt.name).write_bytes(b"garbage")

    assert store.missing([file, corrupt]) == [corrupt]
    assert store.path(file).read_bytes() == body
    assert not (tmp_path / file.name).exists()
    assert (tmp_path / corrupt.name).exists()  # left alone; the fetch writes to the new location


def test_writer_places_valid_file(tmp_path):
    store = LocalStore(tmp_path / "data")
    file = trip_file()
    with store.writer(file) as f:
        f.write(parquet_bytes())

    assert store.missing([file]) == []
    assert [p.name for p in store.path(file).parent.iterdir()] == [file.name]


def test_writer_rejects_invalid_file_and_keeps_previous(tmp_path):
    store = LocalStore(tmp_path)
    file = trip_file()
    good = parquet_bytes()
    store.path(file).parent.mkdir(parents=True)
    store.path(file).write_bytes(good)

    with pytest.raises(InvalidFile):
        with store.writer(file) as f:
            f.write(b"garbage")

    assert store.path(file).read_bytes() == good
    assert [p.name for p in store.path(file).parent.iterdir()] == [file.name]


def test_writer_discards_on_exception(tmp_path):
    store = LocalStore(tmp_path)
    file = trip_file()
    with pytest.raises(RuntimeError):
        with store.writer(file) as f:
            f.write(parquet_bytes())
            raise RuntimeError("boom")

    assert list(store.path(file).parent.iterdir()) == []


def test_zone_lookup_lives_in_lookup_dir(tmp_path):
    assert LocalStore(tmp_path).path(zone_lookup_file()) == tmp_path / "lookup" / "taxi_zone_lookup.csv"


def test_writer_places_valid_zone_lookup(tmp_path):
    store = LocalStore(tmp_path)
    file = zone_lookup_file()
    assert store.missing([file]) == [file]
    with store.writer(file) as f:
        f.write(ZONE_LOOKUP_CSV)

    assert store.path(file).read_bytes() == ZONE_LOOKUP_CSV
    assert store.missing([file]) == []


@pytest.mark.parametrize("body", [
    b"<?xml version='1.0'?><Error><Code>AccessDenied</Code></Error>",
    b'"LocationID","Borough","Zone","service_zone"\n',  # header only
    b"\xff\xfe\x00garbage",  # not UTF-8
])
def test_writer_rejects_invalid_zone_lookup(tmp_path, body):
    store = LocalStore(tmp_path)
    file = zone_lookup_file()
    with pytest.raises(InvalidFile):
        with store.writer(file) as f:
            f.write(body)

    assert store.missing([file]) == [file]
    assert list(store.path(file).parent.iterdir()) == []
