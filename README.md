# Clutch Directory Scraper

## Why this scraper exists

Clutch pages can show many companies. Reading every card and copying its details by hand takes a long time. This scraper collects the information already shown on the page and puts it in a CSV file. A spreadsheet can open that file, so you can sort and compare the companies.

## What it collects

For each visible company card, the scraper saves its name, Clutch profile link, rating, review count, project minimum, hourly rate, team size, location, services, summary, website link, and visible card text.

## How to use it

1. Open a terminal in this folder and install the package it needs:

   ```bash
   python3 -m pip install -r requirements.txt
   ```

2. Start Chrome with remote debugging turned on at port `9222`.
3. In that Chrome window, open the Clutch results page you want to collect.
4. Run the scraper:

   ```bash
   python3 clutch_scraper.py
   ```

5. Enter how many pages to collect. Enter `0` to collect pages until Clutch has no new page.

The script connects to Chrome that is already open. It does not open Chrome or sign in for you. The CSV is saved beside the script, and it is updated after each page so collected rows are kept if the run stops early. If Chrome uses another debugging address, set `PLAYWRIGHT_CDP_ENDPOINT` before running the script.

## Example files

The [`examples/`](./examples/) folder explains the sample data. It includes four CSV files made from earlier Clutch directory runs. Each CSV shows the columns and rows the scraper can save.

## Use with care

The scraper reads information shown on Clutch result cards. It does not open hidden company details or bypass a login, CAPTCHA, or access check. Follow Clutch’s rules and your organization’s data-handling rules.
