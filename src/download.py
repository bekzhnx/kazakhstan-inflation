"""Save weekly NBK feeds intact for later selection of USD, EUR, RUB and CNY."""

import logging
import ssl
import time
from collections.abc import Iterator
from datetime import date
from http.client import HTTPException
from pathlib import Path
from urllib.request import urlopen

import truststore

if __package__:
    from . import config
else:
    import config

logger = logging.getLogger(__name__)


def mondays_through(end: date) -> Iterator[date]:
    """Yield each scheduled date, including the end date if it is a Monday."""
    day = config.FIRST_MONDAY
    while day <= end:
        yield day
        day += config.ONE_WEEK


def fetch_rates(day: date) -> bytes | None:
    """Return the original response bytes, or None after all attempts fail."""
    url = config.NBK_URL.format(date=day.strftime(config.NBK_DATE_FORMAT))
    context = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    attempts = config.MAX_RETRIES + 1
    for attempt in range(1, attempts + 1):
        time.sleep(config.REQUEST_DELAY_SECONDS)
        try:
            with urlopen(
                url, timeout=config.TIMEOUT_SECONDS, context=context
            ) as response:
                if response.headers.get_content_type() == "text/html":
                    raise ValueError("Received HTML instead of XML")
                data = response.read()
                if not data:
                    raise ValueError("Empty response")
                return data
        except (OSError, HTTPException, ValueError) as error:
            logger.warning("%s attempt %d/%d failed: %s", day, attempt, attempts, error)
    logger.error("Could not download %s", day)
    return None


def save_rates(path: Path, data: bytes) -> None:
    """Keep interrupted writes out of the completed XML files."""
    temporary = path.with_suffix(".xml.part")
    temporary.write_bytes(data)
    temporary.rename(path)


def download_rates() -> int:
    """Save missing Mondays through today and return the number of failures."""
    config.NBK_RAW_DIR.mkdir(parents=True, exist_ok=True)
    saved = skipped = failed = 0
    for day in mondays_through(date.today()):
        path = config.NBK_RAW_DIR / f"{day.isoformat()}.xml"
        if path.exists():
            skipped += 1
            continue

        data = fetch_rates(day)
        if data is None:
            failed += 1
            continue

        try:
            save_rates(path, data)
            saved += 1
        except OSError as error:
            logger.error("Could not save %s: %s", path, error)
            failed += 1
    logger.info("Saved %d, skipped %d, failed %d", saved, skipped, failed)
    return failed


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    raise SystemExit(download_rates() > 0)
