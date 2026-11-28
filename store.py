"""
The local store: where catalogue files live on disk, and which ones are already there.

It owns the directory layout, what counts as a valid file, and atomic placement, so a file
only ever appears under its final name once it has been verified. Layout:

    <root>/<trip_type>/<trip_type>_tripdata_<YYYY-MM>.parquet
    <root>/lookup/taxi_zone_lookup.csv
"""
import csv
import logging
import os
from contextlib import contextmanager
from pathlib import Path
from typing import BinaryIO, Iterable, Iterator, List

import pyarrow.parquet as pq

from trip_record import CatalogueFile, TripRecordFile, ZoneLookupFile

LOOKUP_DIR = "lookup"


class InvalidFile(Exception):
    """Raised when a staged file is rejected and therefore not placed in the store."""


class LocalStore:
    def __init__(self, root: Path):
        self.root = Path(root)

    def path(self, file: CatalogueFile) -> Path:
        """Final location of a catalogue file."""
        if isinstance(file, TripRecordFile):
            return self.root / file.trip_type / file.name
        return self.root / LOOKUP_DIR / file.name

    def missing(self, files: Iterable[CatalogueFile]) -> List[CatalogueFile]:
        """
        Files (deduplicated, in input order) absent from the store or failing validation.
        Valid Trip Record Files found at the old flat location (<root>/<name>) are moved into place first.
        """
        result = []
        for file in dict.fromkeys(files):
            if isinstance(file, TripRecordFile):
                self._adopt_flat(file)
            if not _is_valid(file, self.path(file)):
                result.append(file)
        return result

    @contextmanager
    def writer(self, file: CatalogueFile) -> Iterator[BinaryIO]:
        """
        Stage a file. On normal exit the staged file is verified and moved into place,
        raising InvalidFile if it fails validation. On any exception it is discarded and
        the exception propagates. Raise InvalidFile inside the block to reject it yourself.
        """
        final = self.path(file)
        part = final.with_name(final.name + ".part")
        final.parent.mkdir(parents=True, exist_ok=True)
        try:
            with open(part, "wb") as f:
                yield f
            _verify(file, part)
            os.replace(part, final)
        finally:
            part.unlink(missing_ok=True)

    def _adopt_flat(self, file: TripRecordFile) -> None:
        flat = self.root / file.name
        final = self.path(file)
        if final.exists() or not _is_valid(file, flat):
            return
        final.parent.mkdir(parents=True, exist_ok=True)
        os.replace(flat, final)
        logging.info("Moved '%s' to '%s'", flat, final)


def _verify(file: CatalogueFile, path: Path) -> None:
    """Raise InvalidFile unless path holds a valid copy of file."""
    if isinstance(file, ZoneLookupFile):
        _verify_zone_lookup(path)
    else:
        _verify_parquet(path)


def _verify_parquet(path: Path) -> None:
    """Readable parquet footer (cheap: no row data is read)."""
    try:
        pq.read_metadata(path)
    except Exception as e:
        raise InvalidFile(str(e)) from e


def _verify_zone_lookup(path: Path) -> None:
    """UTF-8 CSV whose header has a LocationID column, with at least one data row."""
    try:
        with open(path, newline="", encoding="utf-8") as f:
            rows = csv.reader(f)
            header = next(rows, [])
            has_row = next(rows, None) is not None
    except (UnicodeDecodeError, csv.Error) as e:
        raise InvalidFile(str(e)) from e
    if "LocationID" not in header:
        raise InvalidFile(f"unexpected header {header[:4]!r}")
    if not has_row:
        raise InvalidFile("no data rows")


def _is_valid(file: CatalogueFile, path: Path) -> bool:
    if not path.is_file():
        return False
    try:
        _verify(file, path)
        return True
    except InvalidFile:
        return False
