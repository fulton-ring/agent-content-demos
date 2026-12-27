"""List the Daily Operations Briefing copies that only a browser could reach from where this spike was built.

Two sources need a browser here: the Wayback Machine's CDX index (which GovDelivery briefing URLs it saw) and
disastercenter.com's yearly archive pages (which copies it hosts, and whether each still downloads). The worker
sandbox couldn't open either site directly, so this script drives a browser: a local Chromium by default, or a
remote one if BROWSER_CDP_URL is set. It writes CSVs to sources/, which the notebook reads. Years already written
are skipped, so it can be run again after a session ends.

    uv run collect_sources.py
"""

import csv
import os
import sys
import time
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

HERE = Path(__file__).parent
SOURCES = HERE / "sources"
YEARS = range(2012, 2027)
# The Data Liberation Project logs every briefing link from September 29, 2022, so the Wayback index is only
# needed before that.
WAYBACK_YEARS = range(2012, 2023)
CDX = (
    "https://web.archive.org/cdx/search/cdx?url=content.govdelivery.com/attachments/USDHSFEMA/{year}/"
    "&matchType=prefix&collapse=urlkey&fl=original,timestamp,statuscode,mimetype"
    "&filter=original:.*[Bb][Rr][Ii][Ee][Ff].*"
)
DISASTERCENTER = "https://disastercenter.com/FEMA%20Daily%20Situation%20Report%20Archive%20{year}.html"
ATTEMPTS = 6

# Checks every link from a page on the same site with a HEAD request, eight at a time, inside the browser.
HEAD_CHECK = """async (urls) => {
  const out = new Array(urls.length); let next = 0;
  async function worker() {
    while (next < urls.length) {
      const i = next++;
      try {
        const r = await fetch(urls[i], {method: 'HEAD'});
        out[i] = [r.status, r.headers.get('content-type') || ''];
      }
      catch (e) { out[i] = [0, String(e).slice(0, 60)]; }
    }
  }
  await Promise.all(Array.from({length: 8}, worker));
  return out;
}"""


def wayback_year(page: Page, year: int) -> list[list[str]] | None:
    """The CDX rows for one year of FEMA GovDelivery attachments whose name contains 'brief', or None."""
    for attempt in range(ATTEMPTS):
        try:
            response = page.goto(CDX.format(year=year), timeout=180_000)
        except Exception as e:  # the index often drops slow queries; wait and ask again
            print(f"wayback {year}: {type(e).__name__}", flush=True)
            time.sleep(10 * (attempt + 1))
            continue
        if response is not None and response.status == 200:
            return [line.split(" ") for line in page.inner_text("body").splitlines() if line.strip()]
        print(f"wayback {year}: HTTP {response.status if response else '?'}", flush=True)
        time.sleep(20 * (attempt + 1))
    return None


def disastercenter_year(page: Page, year: int) -> list[list[str]] | None:
    """Every PDF link on disastercenter.com's archive page for one year, with its HEAD status, or None."""
    # The 2013 page is the one without a year in its name.
    url = DISASTERCENTER.replace("%20{year}", "") if year == 2013 else DISASTERCENTER.format(year=year)
    try:
        response = page.goto(url, timeout=120_000)
    except Exception as e:  # a dropped connection is a year to retry on the next run
        print(f"disastercenter {year}: {type(e).__name__}", flush=True)
        return None
    if response is None or response.status != 200:
        print(f"disastercenter {year}: HTTP {response.status if response else '?'}", flush=True)
        return None
    links = page.eval_on_selector_all("a", "as => as.map(a => [a.innerText.trim(), a.href])")
    pdfs = [(label, url) for label, url in links if url.lower().endswith(".pdf")]
    unique = list(dict.fromkeys(url for _, url in pdfs))
    labels = {url: label for label, url in reversed(pdfs) if label}
    statuses = page.evaluate(HEAD_CHECK, unique)
    return [[str(year), labels.get(url, ""), url, str(s), t] for url, (s, t) in zip(unique, statuses, strict=True)]


def main() -> None:
    SOURCES.mkdir(exist_ok=True)
    with sync_playwright() as p:
        cdp = os.environ.get("BROWSER_CDP_URL")
        browser = p.chromium.connect_over_cdp(cdp) if cdp else p.chromium.launch()
        context = browser.contexts[0] if browser.contexts else browser.new_context()
        page = context.pages[0] if context.pages else context.new_page()
        for year in range(2013, YEARS.stop):  # its archive starts in 2013
            out = SOURCES / f"disastercenter_{year}.csv"
            if out.exists():
                continue
            rows = disastercenter_year(page, year)
            if rows is not None:
                with out.open("w", newline="") as f:
                    csv.writer(f).writerows([["year", "label", "url", "head_status", "content_type"], *rows])
                print(f"disastercenter {year}: {len(rows)} links", flush=True)
        for year in WAYBACK_YEARS:
            out = SOURCES / f"wayback_{year}.csv"
            if out.exists():
                continue
            rows = wayback_year(page, year)
            if rows is None:
                print(f"wayback {year}: gave up; run again to retry", flush=True)
                continue
            with out.open("w", newline="") as f:
                csv.writer(f).writerows([["original", "timestamp", "statuscode", "mimetype"], *rows])
            print(f"wayback {year}: {len(rows)} rows", flush=True)
            time.sleep(8)
        browser.close()
    missing = [y for y in WAYBACK_YEARS if not (SOURCES / f"wayback_{y}.csv").exists()]
    sys.exit(1 if missing else 0)


if __name__ == "__main__":
    main()
