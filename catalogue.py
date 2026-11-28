"""
The catalogue: which files the TLC Trip Record Data page currently lists.

discover() takes the page's HTML, so the link rules are testable offline against a fixture;
fetch_catalogue_page() is the production source of that HTML.
"""
import logging
from typing import List

import requests
from bs4 import BeautifulSoup

from trip_record import ZONE_LOOKUP_NAME, CatalogueFile, TripRecordFile, ZoneLookupFile

TLC_URL = "https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page"
# The site answers 403 to the default python-requests User-Agent.
USER_AGENT = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36"


def fetch_catalogue_page(url: str = TLC_URL) -> str:
    response = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=(10, 60))
    response.raise_for_status()
    return response.text


def discover(page_source: str) -> List[CatalogueFile]:
    """
    Files linked from the page: Trip Record Files (one per name, sorted by trip type then month),
    followed by the zone lookup CSV if the page links it.
    Parquet links that don't follow the TLC naming convention are logged and skipped.
    """
    soup = BeautifulSoup(page_source, "html.parser")
    trip_files = {}
    zone_lookup = None
    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        if not href.startswith("https://"):
            continue
        if href.endswith(".parquet"):
            try:
                file = TripRecordFile.from_url(href)
            except ValueError as e:
                logging.warning("Skipping link: %s", e)
                continue
            trip_files.setdefault(file.name, file)
        elif zone_lookup is None and href.rsplit("/", 1)[-1] == ZONE_LOOKUP_NAME:
            zone_lookup = ZoneLookupFile.from_url(href)
    if zone_lookup is None:
        logging.warning("Catalogue page does not link %s", ZONE_LOOKUP_NAME)
    return sorted(trip_files.values()) + ([zone_lookup] if zone_lookup else [])
