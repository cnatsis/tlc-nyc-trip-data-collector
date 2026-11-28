import logging
import sys
from pathlib import Path
from time import perf_counter

from catalogue import discover, fetch_catalogue_page
from fetch import fetch_all
from store import LocalStore

logging.basicConfig(
    format='%(asctime)s %(levelname)-8s %(message)s',
    level=logging.INFO,
    datefmt='%Y-%m-%d %H:%M:%S')

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / 'data'
URL_LIST_FILE = BASE_DIR / 'tlc_nyc_data_url_list.txt'


def main() -> int:
    start = perf_counter()

    # Discover the files the TLC page currently lists (Trip Record Files + zone lookup)
    files = discover(fetch_catalogue_page())
    logging.info('Catalogue lists %d files', len(files))

    # Flush URLs to file for future usage
    URL_LIST_FILE.write_text('\n'.join(f.url for f in files) + '\n')

    # Fetch only the files the local store doesn't already hold as valid copies
    store = LocalStore(DATA_DIR)
    missing = store.missing(files)
    logging.info('%d of %d files already in the local store, fetching %d',
                 len(files) - len(missing), len(files), len(missing))
    outcomes = fetch_all(missing, store)

    failed = [o for o in outcomes if o.kind != 'ok']
    for o in failed:
        logging.error("Failed: %s (%s %s)", o.file.url, o.kind, o.detail)
    logging.info('Fetched %d/%d files, %d failed. Total time: %.1fs',
                 len(outcomes) - len(failed), len(outcomes), len(failed), perf_counter() - start)
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
