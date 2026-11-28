"""
The local store: where Trip Record Files live on disk, and which ones are already there.

It owns the directory layout (<root>/<trip_type>/<name>), what counts as a valid file, and
atomic placement, so a file only ever appears under its final name once it has been verified.
"""
import logging
import os
from contextlib import contextmanager
from pathlib import Path
from typing import BinaryIO, Iterable, Iterator, List

import pyarrow.parquet as pq

from trip_record import TripRecordFile


class InvalidFile(Exception):
    """Raised when a staged file is rejected and therefore not placed in the store."""


class LocalStore:
    def __init__(self, root: Path):
        self.root = Path(root)

    def path(self, file: TripRecordFile) -> Path:
        """Final location of a Trip Record File."""
        return self.root / file.trip_type / file.name

    def missing(self, files: Iterable[TripRecordFile]) -> List[TripRecordFile]:
        """
        Files (deduplicated, in input order) absent from the store or not readable parquet.
        Valid files found at the old flat location (<root>/<name>) are moved into place first.
        """
        result = []
        for file in dict.fromkeys(files):
            self._adopt_flat(file)
            if not _is_readable_parquet(self.path(file)):
                result.append(file)
        return result

    @contextmanager
    def writer(self, file: TripRecordFile) -> Iterator[BinaryIO]:
        """
        Stage a file. On normal exit the staged file is verified and moved into place,
        raising InvalidFile if it is not readable parquet. On any exception it is discarded and
        the exception propagates. Raise InvalidFile inside the block to reject it yourself.
        """
        final = self.path(file)
        part = final.with_name(final.name + ".part")
        final.parent.mkdir(parents=True, exist_ok=True)
        try:
            with open(part, "wb") as f:
                yield f
            _verify_parquet(part)
            os.replace(part, final)
        finally:
            part.unlink(missing_ok=True)

    def _adopt_flat(self, file: TripRecordFile) -> None:
        flat = self.root / file.name
        final = self.path(file)
        if final.exists() or not _is_readable_parquet(flat):
            return
        final.parent.mkdir(parents=True, exist_ok=True)
        os.replace(flat, final)
        logging.info("Moved '%s' to '%s'", flat, final)


def _verify_parquet(path: Path) -> None:
    """Raise InvalidFile unless the parquet footer can be read (cheap: no row data is read)."""
    try:
        pq.read_metadata(path)
    except Exception as e:
        raise InvalidFile(str(e)) from e


def _is_readable_parquet(path: Path) -> bool:
    if not path.is_file():
        return False
    try:
        _verify_parquet(path)
        return True
    except InvalidFile:
        return False
