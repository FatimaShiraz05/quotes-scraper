# Quotes & Authors Scraper

**🔴 Live demo: [fatima-quotes-scraper.streamlit.app](https://fatima-quotes-scraper.streamlit.app)**

A Python scraper that collects every quote from [quotes.toscrape.com](https://quotes.toscrape.com), a site built for scraping practice. It follows pagination, then visits each author's profile page to add their birth date, birthplace and bio. It saves everything as a styled Excel report, CSV and JSON.

**Result:** 100 quotes and 50 author profiles with 0 failed requests. The last run took 13.6 seconds on a normal laptop.

## What a client gets

`output/quotes.xlsx` has 5 sheets:

| Sheet | Contents |
|---|---|
| **Quotes** | Every quote with author, tags, birth date and country (one flat table) |
| **Authors** | Each author's birth date (ISO format), birthplace, country and full bio |
| **Top Tags** | How many quotes and authors use each tag, with a bar chart of the top 10 |
| **By Author** | Quote count and average quote length per author |
| **By Country** | How many authors come from each country |

Each sheet has a styled header row, a frozen top row and filters. The same data is also saved as `quotes.csv`, `authors.csv` and `quotes.json`.

Sample rows:

| Quote | Author | Tags | Born | Country |
|---|---|---|---|---|
| The world as we have created it is a process of our thi… | Albert Einstein | change, deep-thoughts, thinking, world | 1879-03-14 | Germany |
| It is our choices, Harry, that show what we truly are, … | J.K. Rowling | abilities, choices | 1965-07-31 | United Kingdom |
| There are only two ways to live your life. One is as th… | Albert Einstein | inspirational, life, live, miracle, miracles | 1879-03-14 | Germany |

## Features

- **Pagination:** follows the site's "Next" links until the last page.
- **Parallel requests:** author pages are fetched concurrently, and each author is fetched only once.
- **Reliable:** automatic retries with backoff on timeouts and 429/5xx errors. One failed page is logged and does not stop the run.
- **Clean data:** removes extra whitespace and curly quotes, converts dates like "March 14, 1879" to `1879-03-14`, and normalises country names (for example "The United States" becomes "United States").
- **Polite:** adds a small delay between listing pages and sends a clear User-Agent.
- **Configurable:** filter by tag, limit the number of pages, and set the worker count and output folder.

## How to run

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows  (macOS/Linux: source .venv/bin/activate)
pip install -r requirements.txt

python scraper.py                     # everything
python scraper.py --tag love          # only quotes tagged "love"
python scraper.py --max-pages 3       # first 3 pages
python scraper.py --out my_results    # different output folder
streamlit run app.py                  # dashboard at http://localhost:8501
```

## Adapting it for your site

The same structure works for product catalogues, business directories, job boards and real-estate listings: a listing page, then a detail page per item, then an Excel report. Usually only the CSS selectors and the summary sheets need to change. I only scrape publicly available data and respect each site's terms and rate limits.

**Tech:** Python, requests, BeautifulSoup and lxml, pandas, XlsxWriter.
