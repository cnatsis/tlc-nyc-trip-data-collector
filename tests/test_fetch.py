import io
import sys
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fetch import FetchError, fetch_all  # noqa: E402
from store import LocalStore  # noqa: E402

URL = "https://example.test/trip+data/yellow_tripdata_2024-01.parquet"
NAME = "yellow_tripdata_2024-01.parquet"


def parquet_bytes() -> bytes:
    buf = io.BytesIO()
    pq.write_table(pa.table({"trip_distance": [1.2, 3.4]}), buf)
    return buf.getvalue()


class FakeFetcher:
    """Plays back a scripted response per call: bytes, (length, bytes), or an exception."""

    def __init__(self, *responses):
        self.responses = list(responses)
        self.calls = 0

    def __call__(self, url):
        response = self.responses[min(self.calls, len(self.responses) - 1)]
        self.calls += 1
        if isinstance(response, Exception):
            raise response
        length, body = response if isinstance(response, tuple) else (len(response), response)
        return length, iter([body[: len(body) // 2], body[len(body) // 2:]])


def files_in(d: Path):
    return sorted(p.name for p in d.iterdir())


def test_valid_file_is_placed(tmp_path):
    body = parquet_bytes()
    [outcome] = fetch_all([URL], LocalStore(tmp_path), fetcher=FakeFetcher(body), backoff=0)

    assert outcome.kind == "ok"
    assert outcome.path == tmp_path / NAME
    assert (tmp_path / NAME).read_bytes() == body
    assert files_in(tmp_path) == [NAME]


def test_creates_missing_dest_dir(tmp_path):
    dest = tmp_path / "data"
    [outcome] = fetch_all([URL], LocalStore(dest), fetcher=FakeFetcher(parquet_bytes()), backoff=0)
    assert outcome.kind == "ok"
    assert files_in(dest) == [NAME]


def test_404_writes_nothing_and_is_not_retried(tmp_path):
    fetcher = FakeFetcher(FetchError(404))
    [outcome] = fetch_all([URL], LocalStore(tmp_path), fetcher=fetcher, backoff=0)

    assert outcome.kind == "http_error"
    assert outcome.detail == "404"
    assert fetcher.calls == 1
    assert files_in(tmp_path) == []


def test_503_then_success_is_retried(tmp_path):
    fetcher = FakeFetcher(FetchError(503), parquet_bytes())
    [outcome] = fetch_all([URL], LocalStore(tmp_path), fetcher=fetcher, backoff=0)

    assert outcome.kind == "ok"
    assert fetcher.calls == 2


def test_persistent_network_error_gives_up_after_three_attempts(tmp_path):
    fetcher = FakeFetcher(FetchError(None, "connection reset"))
    [outcome] = fetch_all([URL], LocalStore(tmp_path), fetcher=fetcher, backoff=0)

    assert outcome.kind == "network_error"
    assert fetcher.calls == 3
    assert files_in(tmp_path) == []


def test_truncated_download_leaves_no_file(tmp_path):
    body = parquet_bytes()
    fetcher = FakeFetcher((len(body) + 100, body))
    [outcome] = fetch_all([URL], LocalStore(tmp_path), fetcher=fetcher, backoff=0)

    assert outcome.kind == "invalid_parquet"
    assert files_in(tmp_path) == []


def test_error_mid_stream_leaves_no_partial_file(tmp_path):
    def fetcher(url):
        def chunks():
            yield b"PAR1 partial"
            raise FetchError(None, "connection dropped")
        return None, chunks()

    [outcome] = fetch_all([URL], LocalStore(tmp_path), fetcher=fetcher, backoff=0)

    assert outcome.kind == "network_error"
    assert files_in(tmp_path) == []


def test_non_parquet_body_is_rejected(tmp_path):
    body = b"<?xml version='1.0'?><Error><Code>AccessDenied</Code></Error>"
    [outcome] = fetch_all([URL], LocalStore(tmp_path), fetcher=FakeFetcher(body), backoff=0)

    assert outcome.kind == "invalid_parquet"
    assert files_in(tmp_path) == []


@pytest.mark.parametrize("n", [5])
def test_outcomes_follow_input_order(tmp_path, n):
    urls = [f"https://example.test/f{i}.parquet" for i in range(n)]
    outcomes = fetch_all(urls, LocalStore(tmp_path), fetcher=FakeFetcher(parquet_bytes()), max_workers=3, backoff=0)

    assert [o.url for o in outcomes] == urls
    assert all(o.kind == "ok" for o in outcomes)
