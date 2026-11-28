import io
import sys
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from store import InvalidFile, LocalStore  # noqa: E402

BASE = "https://example.test/trip+data/"


def parquet_bytes() -> bytes:
    buf = io.BytesIO()
    pq.write_table(pa.table({"x": [1]}), buf)
    return buf.getvalue()


def test_path_is_file_name_under_root(tmp_path):
    assert LocalStore(tmp_path).path(BASE + "green_tripdata_2020-01.parquet") == tmp_path / "green_tripdata_2020-01.parquet"


def test_missing_on_empty_or_absent_root_returns_all(tmp_path):
    urls = [BASE + "a.parquet", BASE + "b.parquet"]
    assert LocalStore(tmp_path / "nope").missing(urls) == urls


def test_missing_skips_valid_files_and_keeps_corrupt_ones(tmp_path):
    (tmp_path / "valid.parquet").write_bytes(parquet_bytes())
    (tmp_path / "corrupt.parquet").write_bytes(b"<Error>AccessDenied</Error>")
    (tmp_path / "absent.parquet.part").write_bytes(parquet_bytes())  # leftover staging file
    urls = [BASE + "valid.parquet", BASE + "corrupt.parquet", BASE + "absent.parquet"]

    assert LocalStore(tmp_path).missing(urls) == [BASE + "corrupt.parquet", BASE + "absent.parquet"]


def test_missing_deduplicates_in_input_order(tmp_path):
    urls = [BASE + "b.parquet", BASE + "a.parquet", BASE + "b.parquet"]
    assert LocalStore(tmp_path).missing(urls) == [BASE + "b.parquet", BASE + "a.parquet"]


def test_writer_places_valid_file(tmp_path):
    store = LocalStore(tmp_path / "data")
    url = BASE + "a.parquet"
    with store.writer(url) as f:
        f.write(parquet_bytes())

    assert store.missing([url]) == []
    assert sorted(p.name for p in store.root.iterdir()) == ["a.parquet"]


def test_writer_rejects_invalid_file_and_keeps_previous(tmp_path):
    store = LocalStore(tmp_path)
    url = BASE + "a.parquet"
    good = parquet_bytes()
    store.path(url).write_bytes(good)

    with pytest.raises(InvalidFile):
        with store.writer(url) as f:
            f.write(b"garbage")

    assert store.path(url).read_bytes() == good
    assert sorted(p.name for p in tmp_path.iterdir()) == ["a.parquet"]


def test_writer_discards_on_exception(tmp_path):
    store = LocalStore(tmp_path)
    with pytest.raises(RuntimeError):
        with store.writer(BASE + "a.parquet") as f:
            f.write(parquet_bytes())
            raise RuntimeError("boom")

    assert list(tmp_path.iterdir()) == []
