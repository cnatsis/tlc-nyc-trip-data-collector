"""The Trip Record File value: one monthly parquet file of trip records for one trip type."""
import re
from dataclasses import dataclass

TRIP_TYPES = ("yellow", "green", "fhv", "fhvhv")

_NAME = re.compile(r"^(?P<trip_type>yellow|green|fhvhv|fhv)_tripdata_(?P<month>\d{4}-\d{2})\.parquet$")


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
        match = _NAME.match(url.rsplit("/", 1)[-1])
        if not match:
            raise ValueError(f"not a Trip Record File URL: {url!r}")
        return cls(match["trip_type"], match["month"], url)
