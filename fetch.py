"""
Fetch Trip Record Files: download each one and place it in the local store.

A file only appears in the store once it has been fully downloaded, matches the expected
length, and the store accepts it as readable parquet. Failures never raise; every file yields
an Outcome.
"""
import logging
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable, Iterator, List, Literal, Optional, Tuple

import requests

from store import InvalidFile, LocalStore
from trip_record import TripRecordFile

OutcomeKind = Literal["ok", "http_error", "network_error", "invalid_parquet"]

# A Fetcher takes a URL and returns (expected content length or None, iterator of byte chunks).
# It raises FetchError on failure, either when called or while iterating.
Fetcher = Callable[[str], Tuple[Optional[int], Iterator[bytes]]]

MAX_ATTEMPTS = 3
CHUNK_SIZE = 1024 * 1024
REQUEST_TIMEOUT = (10, 60)  # connect, read (seconds)


@dataclass(frozen=True)
class Outcome:
    file: TripRecordFile
    kind: OutcomeKind
    path: Optional[Path] = None
    detail: str = ""


class FetchError(Exception):
    """Raised by a Fetcher. status is the HTTP status code, or None for a network error."""

    def __init__(self, status: Optional[int], message: str = ""):
        super().__init__(message or (f"HTTP {status}" if status else "network error"))
        self.status = status


def requests_fetcher(url: str) -> Tuple[Optional[int], Iterator[bytes]]:
    """Production Fetcher backed by requests, streaming the response body."""
    try:
        response = requests.get(url, stream=True, timeout=REQUEST_TIMEOUT)
    except requests.RequestException as e:
        raise FetchError(None, str(e)) from e
    if response.status_code >= 400:
        response.close()
        raise FetchError(response.status_code, f"HTTP {response.status_code}")
    length = response.headers.get("Content-Length")

    def chunks() -> Iterator[bytes]:
        try:
            yield from response.iter_content(chunk_size=CHUNK_SIZE)
        except requests.RequestException as e:
            raise FetchError(None, str(e)) from e
        finally:
            response.close()

    return (int(length) if length and length.isdigit() else None), chunks()


def fetch_all(
    files: Iterable[TripRecordFile],
    store: LocalStore,
    fetcher: Fetcher = requests_fetcher,
    max_workers: int = 8,
    backoff: float = 1.0,
) -> List[Outcome]:
    """
    Fetch every file into the store concurrently, returning one Outcome per file in input order.

    Transient failures (network errors, HTTP 5xx and 429) are retried up to MAX_ATTEMPTS times,
    waiting backoff, then 2 * backoff, ... seconds between attempts.
    """
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        return list(pool.map(lambda file: _fetch_one(file, store, fetcher, backoff), files))


def _fetch_one(file: TripRecordFile, store: LocalStore, fetcher: Fetcher, backoff: float) -> Outcome:
    logging.info("Downloading file '%s'", file.url)
    for attempt in range(1, MAX_ATTEMPTS + 1):
        outcome = _attempt(file, store, fetcher)
        if outcome.kind == "ok" or not _is_transient(outcome) or attempt == MAX_ATTEMPTS:
            break
        delay = backoff * 2 ** (attempt - 1)
        logging.warning("Attempt %d for '%s' failed (%s), retrying in %.1fs", attempt, file.url, outcome.detail, delay)
        time.sleep(delay)
    if outcome.kind == "ok":
        logging.info("Finished downloading file '%s'", file.url)
    else:
        logging.error("Failed to download '%s': %s %s", file.url, outcome.kind, outcome.detail)
    return outcome


def _attempt(file: TripRecordFile, store: LocalStore, fetcher: Fetcher) -> Outcome:
    try:
        expected_length, chunks = fetcher(file.url)
        with store.writer(file) as f:
            written = 0
            for chunk in chunks:
                f.write(chunk)
                written += len(chunk)
            if expected_length is not None and written != expected_length:
                raise InvalidFile(f"expected {expected_length} bytes, got {written}")
        return Outcome(file, "ok", path=store.path(file))
    except FetchError as e:
        kind: OutcomeKind = "network_error" if e.status is None else "http_error"
        return Outcome(file, kind, detail=str(e) if e.status is None else str(e.status))
    except InvalidFile as e:
        return Outcome(file, "invalid_parquet", detail=str(e))


def _is_transient(outcome: Outcome) -> bool:
    if outcome.kind == "network_error":
        return True
    if outcome.kind == "http_error":
        status = int(outcome.detail)
        return status == 429 or status >= 500
    return False
