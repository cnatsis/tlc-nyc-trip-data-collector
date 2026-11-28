from pathlib import Path

from conftest import ZONE_LOOKUP_CSV, parquet_bytes, trip_file, zone_lookup_file
from fetch import FetchError, fetch_all
from store import LocalStore

FILE = trip_file("yellow", "2024-01")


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


def files_under(d: Path):
    return sorted(str(p.relative_to(d)) for p in d.rglob("*") if p.is_file())


def test_valid_file_is_placed(tmp_path):
    body = parquet_bytes()
    [outcome] = fetch_all([FILE], LocalStore(tmp_path), fetcher=FakeFetcher(body), backoff=0)

    assert outcome.kind == "ok"
    assert outcome.file == FILE
    assert outcome.path == tmp_path / "yellow" / FILE.name
    assert outcome.path.read_bytes() == body
    assert files_under(tmp_path) == [f"yellow/{FILE.name}"]


def test_404_writes_nothing_and_is_not_retried(tmp_path):
    fetcher = FakeFetcher(FetchError(404))
    [outcome] = fetch_all([FILE], LocalStore(tmp_path), fetcher=fetcher, backoff=0)

    assert outcome.kind == "http_error"
    assert outcome.detail == "404"
    assert fetcher.calls == 1
    assert files_under(tmp_path) == []


def test_503_then_success_is_retried(tmp_path):
    fetcher = FakeFetcher(FetchError(503), parquet_bytes())
    [outcome] = fetch_all([FILE], LocalStore(tmp_path), fetcher=fetcher, backoff=0)

    assert outcome.kind == "ok"
    assert fetcher.calls == 2


def test_persistent_network_error_gives_up_after_three_attempts(tmp_path):
    fetcher = FakeFetcher(FetchError(None, "connection reset"))
    [outcome] = fetch_all([FILE], LocalStore(tmp_path), fetcher=fetcher, backoff=0)

    assert outcome.kind == "network_error"
    assert fetcher.calls == 3
    assert files_under(tmp_path) == []


def test_truncated_download_leaves_no_file(tmp_path):
    body = parquet_bytes()
    fetcher = FakeFetcher((len(body) + 100, body))
    [outcome] = fetch_all([FILE], LocalStore(tmp_path), fetcher=fetcher, backoff=0)

    assert outcome.kind == "invalid_file"
    assert files_under(tmp_path) == []


def test_error_mid_stream_leaves_no_partial_file(tmp_path):
    def fetcher(url):
        def chunks():
            yield b"PAR1 partial"
            raise FetchError(None, "connection dropped")
        return None, chunks()

    [outcome] = fetch_all([FILE], LocalStore(tmp_path), fetcher=fetcher, backoff=0)

    assert outcome.kind == "network_error"
    assert files_under(tmp_path) == []


def test_non_parquet_body_is_rejected(tmp_path):
    body = b"<?xml version='1.0'?><Error><Code>AccessDenied</Code></Error>"
    [outcome] = fetch_all([FILE], LocalStore(tmp_path), fetcher=FakeFetcher(body), backoff=0)

    assert outcome.kind == "invalid_file"
    assert files_under(tmp_path) == []


def test_outcomes_follow_input_order(tmp_path):
    files = [trip_file("green", f"2020-0{m}") for m in range(1, 6)]
    outcomes = fetch_all(files, LocalStore(tmp_path), fetcher=FakeFetcher(parquet_bytes()), max_workers=3, backoff=0)

    assert [o.file for o in outcomes] == files
    assert all(o.kind == "ok" for o in outcomes)


def test_zone_lookup_and_trip_files_fetched_together(tmp_path):
    lookup = zone_lookup_file()
    bodies = {FILE.url: parquet_bytes(), lookup.url: ZONE_LOOKUP_CSV}

    def fetcher(url):
        return len(bodies[url]), iter([bodies[url]])

    outcomes = fetch_all([FILE, lookup], LocalStore(tmp_path), fetcher=fetcher, backoff=0)

    assert [o.kind for o in outcomes] == ["ok", "ok"]
    assert files_under(tmp_path) == ["lookup/taxi_zone_lookup.csv", f"yellow/{FILE.name}"]
