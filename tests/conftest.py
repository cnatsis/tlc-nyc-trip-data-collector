import io
import sys
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from trip_record import TripRecordFile, ZoneLookupFile  # noqa: E402

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def parquet_bytes() -> bytes:
    buf = io.BytesIO()
    pq.write_table(pa.table({"trip_distance": [1.2, 3.4]}), buf)
    return buf.getvalue()


def trip_file(trip_type: str = "yellow", month: str = "2024-01") -> TripRecordFile:
    return TripRecordFile.from_url(f"https://example.test/trip-data/{trip_type}_tripdata_{month}.parquet")


ZONE_LOOKUP_CSV = b'"LocationID","Borough","Zone","service_zone"\n1,"EWR","Newark Airport","EWR"\n'


def zone_lookup_file() -> ZoneLookupFile:
    return ZoneLookupFile.from_url("https://example.test/misc/taxi_zone_lookup.csv")
