"""
Fetch Trip Record Files: download, verify and place each file in a destination directory.

A file only appears under its final name once it has been fully downloaded and verified
as readable parquet. Failures never raise; every URL yields an Outcome.
"""
import logging
import os
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable, Iterator, List, Literal, Optional, Tuple

import pyarrow.parquet as pq
import requests

OutcomeKind = Literal["ok", "http_error", "network_error", "invalid_parquet"]

# A Fetcher takes a URL and returns (expected content length or None, iterator of byte chunks).
# It raises FetchError on failure, either when called or while iterating.
Fetcher = Callable[[str], Tuple[Optional[int], Iterator[bytes]]]

MAX_ATTEMPTS = 3
CHUNK_SIZE = 1024 * 1024
REQUEST_TIMEOUT = (10, 60)  # connect, read (seconds)


@dataclass(frozen=True)
class Outcome:
    url: str
    kind: OutcomeKind
    path: Optional[Path] = None
    detail: str = ""


class FetchError(Exception):
    """Raised by a Fetcher. status is the HTTP status code, or None for a network error."""

    def __init__(self, status: Optional[int], message: str = ""):
        super().__init__(message or (f"HTTP {status}" if status else "network error"))
        self.status = status


class _InvalidFile(Exception):
    pass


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
    urls: Iterable[str],
    dest_dir: Path,
    fetcher: Fetcher = requests_fetcher,
    max_workers: int = 8,
    backoff: float = 1.0,
) -> List[Outcome]:
    """
    Fetch every URL into dest_dir concurrently, returning one Outcome per URL in input order.

    Transient failures (network errors, HTTP 5xx and 429) are retried up to MAX_ATTEMPTS times,
    waiting backoff, then 2 * backoff, ... seconds between attempts.
    """
    dest_dir = Path(dest_dir)
    dest_dir.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        return list(pool.map(lambda url: _fetch_one(url, dest_dir, fetcher, backoff), urls))


def _fetch_one(url: str, dest_dir: Path, fetcher: Fetcher, backoff: float) -> Outcome:
    logging.info("Downloading file '%s'", url)
    for attempt in range(1, MAX_ATTEMPTS + 1):
        outcome = _attempt(url, dest_dir, fetcher)
        if outcome.kind == "ok" or not _is_transient(outcome) or attempt == MAX_ATTEMPTS:
            break
        delay = backoff * 2 ** (attempt - 1)
        logging.warning("Attempt %d for '%s' failed (%s), retrying in %.1fs", attempt, url, outcome.detail, delay)
        time.sleep(delay)
    if outcome.kind == "ok":
        logging.info("Finished downloading file '%s'", url)
    else:
        logging.error("Failed to download '%s': %s %s", url, outcome.kind, outcome.detail)
    return outcome


def _attempt(url: str, dest_dir: Path, fetcher: Fetcher) -> Outcome:
    final = dest_dir / url.rsplit("/", 1)[-1]
    part = final.with_name(final.name + ".part")
    try:
        expected_length, chunks = fetcher(url)
        written = 0
        with open(part, "wb") as f:
            for chunk in chunks:
                f.write(chunk)
                written += len(chunk)
        if expected_length is not None and written != expected_length:
            raise _InvalidFile(f"expected {expected_length} bytes, got {written}")
        try:
            pq.ParquetFile(part)
        except Exception as e:
            raise _InvalidFile(str(e)) from e
        os.replace(part, final)
        return Outcome(url, "ok", path=final)
    except FetchError as e:
        kind: OutcomeKind = "network_error" if e.status is None else "http_error"
        return Outcome(url, kind, detail=str(e) if e.status is None else str(e.status))
    except _InvalidFile as e:
        return Outcome(url, "invalid_parquet", detail=str(e))
    finally:
        part.unlink(missing_ok=True)


def _is_transient(outcome: Outcome) -> bool:
    if outcome.kind == "network_error":
        return True
    if outcome.kind == "http_error":
        status = int(outcome.detail)
        return status == 429 or status >= 500
    return False
