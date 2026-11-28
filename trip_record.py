"""
Values for the files the TLC catalogue lists:

- TripRecordFile: one monthly parquet file of trip records for one trip type.
- ZoneLookupFile: the taxi zone lookup table (CSV) mapping LocationID to borough and zone.
"""
import re
from dataclasses import dataclass
from typing import Union

TRIP_TYPES = ("yellow", "green", "fhv", "fhvhv")

_TRIP_NAME = re.compile(r"^(?P<trip_type>yellow|green|fhvhv|fhv)_tripdata_(?P<month>\d{4}-\d{2})\.parquet$")
ZONE_LOOKUP_NAME = "taxi_zone_lookup.csv"


@dataclass(frozen=True, order=True)
class TripRecordFile:
    trip_type: str  # one of TRIP_TYPES
    month: str  # "YYYY-MM"
    url: str

    @property
    def name(self) -> str:
        return f"{self.trip_type}_tripdata_{self.month}.parquet"

    @classmethod
    def from_url(cls, url: str) -> "TripRecordFile":
        """Parse a Trip Record File URL. Raises ValueError if the file name doesn't follow the TLC convention."""
        url = url.strip()
        match = _TRIP_NAME.match(url.rsplit("/", 1)[-1])
        if not match:
            raise ValueError(f"not a Trip Record File URL: {url!r}")
        return cls(match["trip_type"], match["month"], url)


@dataclass(frozen=True)
class ZoneLookupFile:
    url: str
    name: str = ZONE_LOOKUP_NAME

    @classmethod
    def from_url(cls, url: str) -> "ZoneLookupFile":
        """Raises ValueError unless url points at the taxi zone lookup CSV."""
        url = url.strip()
        if url.rsplit("/", 1)[-1] != ZONE_LOOKUP_NAME:
            raise ValueError(f"not the zone lookup URL: {url!r}")
        return cls(url)


CatalogueFile = Union[TripRecordFile, ZoneLookupFile]
