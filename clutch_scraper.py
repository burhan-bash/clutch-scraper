"""Collect visible provider cards from a Clutch directory page."""

from __future__ import annotations

import csv
import os
import re
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import Browser, Page, sync_playwright

PAGE_DELAY_MS = 5_000
OUTPUT_DIR = Path(__file__).parent
RUN_TIMESTAMP = datetime.now().astimezone().strftime("%Y-%m-%d_%H-%M-%S_%z")
OUTPUT_CSV = OUTPUT_DIR / f"clutch_results_{RUN_TIMESTAMP}.csv"
FIELDS = [
    "Page Number", "Company Name", "Profile URL", "Rating", "Review Count",
    "Minimum Project Size", "Hourly Rate", "Employee Range", "Location",
    "Services", "Summary", "Website URL", "Visible Text",
]


def prompt_page_limit() -> int:
    while True:
        try:
            limit = int(input("How many pages do you want to scrape? (Enter 0 for all pages): ").strip())
            if limit >= 0:
                return limit
        except ValueError:
            pass
        print("Please enter a non-negative whole number.")


def find_clutch_page(browser: Browser) -> Page:
    for context in browser.contexts:
        for page in reversed(context.pages):
            if (urlparse(page.url).hostname or "").lower().endswith("clutch.co"):
                return page
    raise RuntimeError("No Clutch tab found. Open the desired Clutch directory page in the connected browser.")


def check_access(page: Page) -> None:
    body = page.locator("body").inner_text().lower()
    if re.search(r"access denied|verify you are human|captcha|unusual traffic", body):
        raise RuntimeError("Clutch presented an access challenge; this scraper does not bypass it.")


def scrape_page(page: Page, page_number: int) -> list[dict[str, str | int]]:
    cards = page.locator("li.provider-list-item")
    cards.first.wait_for(state="visible", timeout=30_000)
    return page.locator("li.provider-list-item").evaluate_all(
        """(cards, pageNumber) => {
          const clean = value => (value || '').replace(/\\s+/g, ' ').trim();
          const visibleCards = cards.filter(card => card.getClientRects().length);
          return visibleCards.map(card => {
            const text = clean(card.innerText);
            const lines = card.innerText.split('\\n').map(clean).filter(Boolean);
            const profile = card.querySelector('a[href*="/profile/"]');
            const company = card.querySelector('h3, h2');
            const ratingIndex = lines.findIndex(line => /^\\d\\.\\d$/.test(line));
            const reviewLine = lines.find(line => /^\\d+ reviews?$/.test(line)) || '';
            const employeeIndex = lines.findIndex(line => /^\\d[\\d,]*\\s*-\\s*[\\d,]+$/.test(line));
            const serviceIndex = Math.max(lines.indexOf('SERVICES PROVIDED'), lines.indexOf('SERVICES'));
            const services = [];
            let summaryStart = serviceIndex + 1;
            while (serviceIndex >= 0 && summaryStart < lines.length && /^\\d+%\\s/.test(lines[summaryStart])) {
              services.push(lines[summaryStart]);
              summaryStart++;
            }
            const summaryEnd = lines.findIndex((line, index) => index >= summaryStart &&
              (line === 'Show More' || line === 'Read more' || /^See all \\d+ projects$/.test(line)));
            const summary = serviceIndex < 0 ? '' :
              lines.slice(summaryStart, summaryEnd < 0 ? undefined : summaryEnd).join(' ');
            const minimumIndex = lines.findIndex(line => /^\\$[\\d,]+\\+?$/.test(line));
            const hourlyRate = lines.slice(minimumIndex < 0 ? 0 : minimumIndex + 1)
              .find(line => line.includes('/ hr') || line === 'Undisclosed') || '';
            const website = [...card.querySelectorAll('a[href]')].find(a => /visit website/i.test(a.innerText));
            return {
              'Page Number': pageNumber,
              'Company Name': clean(company?.innerText || profile?.innerText),
              'Profile URL': profile?.href || '',
              'Rating': ratingIndex < 0 ? '' : lines[ratingIndex],
              'Review Count': reviewLine.replace(/ reviews?$/, ''),
              'Minimum Project Size': minimumIndex < 0 ? '' : lines[minimumIndex],
              'Hourly Rate': hourlyRate,
              'Employee Range': employeeIndex < 0 ? '' : lines[employeeIndex],
              'Location': employeeIndex < 0 || !lines[employeeIndex + 1] ||
                /^(SERVICES|\\d+%)/.test(lines[employeeIndex + 1]) ? '' : lines[employeeIndex + 1],
              'Services': services.join('; '),
              'Summary': summary,
              'Website URL': website?.href || '',
              'Visible Text': text,
            };
          });
        }""",
        page_number,
    )


def next_page_url(page: Page) -> str | None:
    link = page.locator('a[aria-label="Go to Next Page"]')
    if not link.count() or not link.is_visible():
        return None
    href = link.get_attribute("href")
    if not href:
        return None
    from urllib.parse import urljoin
    return urljoin(page.url, href)


def comparable_page_url(url: str) -> str:
    """Drop fragments so a self-link to the last page is recognized."""
    return urlparse(url)._replace(fragment="").geturl().rstrip("?")


def save(rows: list[dict[str, str | int]]) -> None:
    with OUTPUT_CSV.open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    local_node = OUTPUT_DIR.parent / ".tools" / "node-v22.23.5-darwin-x64" / "bin" / "node"
    if local_node.is_file():
        os.environ.setdefault("PLAYWRIGHT_NODEJS_PATH", str(local_node))
    endpoint = os.environ.get("PLAYWRIGHT_CDP_ENDPOINT", "http://127.0.0.1:9222")
    try:
        limit = prompt_page_limit()
        with sync_playwright() as playwright:
            browser = playwright.chromium.connect_over_cdp(endpoint)
            page = find_clutch_page(browser)
            rows: list[dict[str, str | int]] = []
            seen: set[str] = set()
            visited_pages: set[str] = set()
            page_number = 1
            while limit == 0 or page_number <= limit:
                current_page = comparable_page_url(page.url)
                if current_page in visited_pages:
                    print("This results page was already collected; stopping.")
                    break
                visited_pages.add(current_page)
                check_access(page)
                current = scrape_page(page, page_number)
                fresh = [row for row in current if row["Profile URL"] not in seen]
                rows.extend(fresh)
                seen.update(str(row["Profile URL"]) for row in fresh)
                save(rows)
                print(f"Page {page_number}: saved {len(fresh)} providers (total {len(rows)}).")
                if limit and page_number >= limit:
                    break
                following = next_page_url(page)
                if not following or comparable_page_url(following) == current_page:
                    break
                page.wait_for_timeout(PAGE_DELAY_MS)
                page.goto(following, wait_until="domcontentloaded")
                page.locator("li.provider-list-item").first.wait_for(state="visible", timeout=30_000)
                page_number += 1
            print(f"Saved {len(rows)} providers to {OUTPUT_CSV}")
            browser.close()
        return 0
    except Exception as error:
        print(str(error), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
