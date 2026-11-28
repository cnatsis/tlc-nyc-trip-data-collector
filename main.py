import logging
import sys
from pathlib import Path
from time import perf_counter

from bs4 import BeautifulSoup
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By

from fetch import fetch_all
from store import LocalStore

logging.basicConfig(
    format='%(asctime)s %(levelname)-8s %(message)s',
    level=logging.INFO,
    datefmt='%Y-%m-%d %H:%M:%S')

TLC_URL = 'https://www1.nyc.gov/site/tlc/about/tlc-trip-record-data.page'
BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / 'data'
URL_LIST_FILE = BASE_DIR / 'tlc_nyc_data_url_list.txt'


def construct_url_list() -> set:
    """
    This method is used to scrap all the URLs of TLC Trip Data from the web and store them to a list

    :return: List of unique URLs that contain the parquet data files
    """
    url_list = set()

    chrome_options = Options()
    chrome_options.add_argument("--headless")
    chrome_options.add_argument("--no-sandbox")

    driver = webdriver.Chrome(options=chrome_options)
    driver.get(TLC_URL)
    link = driver.find_element(By.LINK_TEXT, 'Expand All')
    link.click()

    soup = BeautifulSoup(driver.page_source, 'html.parser')
    for u in soup.select('[class="faq-v1"] div'):
        for a in u.find_all('a', href=True):
            href: str = a.get('href')
            if href.startswith('https://'):
                url_list.add(href)
    driver.close()
    driver.quit()
    return url_list


def main() -> int:
    start = perf_counter()

    # Fetch URLs list from the web using scraper
    s3_urls = sorted(construct_url_list())

    # Flush URLs to file for future usage
    URL_LIST_FILE.write_text('\n'.join(s3_urls))

    # Fetch only the files the local store doesn't already hold as valid parquet
    store = LocalStore(DATA_DIR)
    missing = store.missing(s3_urls)
    logging.info('%d of %d files already in the local store, fetching %d',
                 len(s3_urls) - len(missing), len(s3_urls), len(missing))
    outcomes = fetch_all(missing, store)

    failed = [o for o in outcomes if o.kind != 'ok']
    for o in failed:
        logging.error("Failed: %s (%s %s)", o.url, o.kind, o.detail)
    logging.info('Fetched %d/%d files, %d failed. Total time: %.1fs',
                 len(outcomes) - len(failed), len(outcomes), len(failed), perf_counter() - start)
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
