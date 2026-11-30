"""Quotes & Authors scraper for https://quotes.toscrape.com

Collects every quote (text, author, tags) by following pagination, then visits
each unique author page (in parallel) for birth date, birthplace and bio.
Exports a styled Excel workbook plus CSV and JSON files.

Usage:
    python scraper.py                    # scrape everything
    python scraper.py --tag love         # only quotes with one tag
    python scraper.py --max-pages 3      # stop after N listing pages
    python scraper.py --out results      # choose output folder
"""
from __future__ import annotations

import argparse
import json
import logging
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from urllib.parse import urljoin

import pandas as pd
import requests
from bs4 import BeautifulSoup
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

BASE_URL = "https://quotes.toscrape.com"
HEADERS = {"User-Agent": "Mozilla/5.0 (portfolio scraper; polite, low-rate)"}
log = logging.getLogger("scraper")


@dataclass
class Quote:
    text: str
    author: str
    author_url: str
    tags: list[str] = field(default_factory=list)
    page: int = 0


@dataclass
class Author:
    name: str
    url: str
    born_date: str | None
    born_location: str | None
    country: str | None
    bio_words: int
    bio: str


def make_session() -> requests.Session:
    """Session that retries on timeouts and 429/5xx with exponential backoff."""
    retry = Retry(total=4, backoff_factor=0.8,
                  status_forcelist=(429, 500, 502, 503, 504),
                  allowed_methods=("GET",))
    s = requests.Session()
    s.headers.update(HEADERS)
    s.mount("https://", HTTPAdapter(max_retries=retry, pool_maxsize=16))
    return s


def fetch(session: requests.Session, url: str) -> BeautifulSoup:
    r = session.get(url, timeout=20)
    r.raise_for_status()
    return BeautifulSoup(r.text, "lxml")


# Site spells some countries oddly; normalise so groupings are clean.
COUNTRY_FIX = {
    "the Former Yugoslav Republic of": "North Macedonia",
    "Russian Federation": "Russia",
}


def normalise_country(loc: str | None) -> str | None:
    if not loc:
        return None
    raw = loc.split(",")[-1].strip()
    raw = COUNTRY_FIX.get(raw, raw)
    return re.sub(r"^The\s+", "", raw)


def clean_text(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip().strip("“”\"").strip()


def scrape_quotes(session, start_url: str, max_pages: int | None, delay: float) -> list[Quote]:
    quotes: list[Quote] = []
    url, page = start_url, 0
    while url and (max_pages is None or page < max_pages):
        page += 1
        soup = fetch(session, url)
        for q in soup.select("div.quote"):
            link = q.select_one("a[href^='/author/']")
            quotes.append(Quote(
                text=clean_text(q.select_one("span.text").get_text()),
                author=clean_text(q.select_one("small.author").get_text()),
                author_url=urljoin(BASE_URL, link["href"].rstrip("/") + "/") if link else "",
                tags=[t.get_text(strip=True) for t in q.select("a.tag")],
                page=page,
            ))
        log.info("page %d: %d quotes so far", page, len(quotes))
        nxt = soup.select_one("li.next > a")
        url = urljoin(url, nxt["href"]) if nxt else None
        time.sleep(delay)
    return quotes


def parse_author(session, name: str, url: str) -> Author:
    soup = fetch(session, url)
    raw_date = soup.select_one(".author-born-date")
    raw_loc = soup.select_one(".author-born-location")
    bio = clean_text(soup.select_one(".author-description").get_text())

    born_date = None
    if raw_date:
        try:
            born_date = datetime.strptime(raw_date.get_text(strip=True), "%B %d, %Y").date().isoformat()
        except ValueError:
            born_date = raw_date.get_text(strip=True)

    loc = raw_loc.get_text(strip=True).removeprefix("in ").strip() if raw_loc else None
    return Author(name, url, born_date, loc or None, normalise_country(loc), len(bio.split()), bio)


def scrape_authors(session, quotes: list[Quote], workers: int) -> tuple[list[Author], list[str]]:
    unique = {q.author_url: q.author for q in quotes if q.author_url}
    authors, failed = [], []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(parse_author, session, n, u): u for u, n in unique.items()}
        for fut in as_completed(futures):
            try:
                authors.append(fut.result())
            except Exception as e:  # keep going; report failures at the end
                failed.append(futures[fut])
                log.warning("author failed %s: %s", futures[fut], e)
    authors.sort(key=lambda a: a.name)
    return authors, failed


def export(quotes: list[Quote], authors: list[Author], out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    qdf = pd.DataFrame([asdict(q) for q in quotes])
    qdf["tag_count"] = qdf["tags"].str.len()
    qdf["tags"] = qdf["tags"].str.join(", ")
    qdf["quote_length"] = qdf["text"].str.len()
    adf = pd.DataFrame([asdict(a) for a in authors],
                       columns=[f.name for f in Author.__dataclass_fields__.values()])

    # merge author details onto quotes for a one-sheet "flat" view
    flat = qdf.merge(adf[["name", "born_date", "country"]], left_on="author",
                     right_on="name", how="left").drop(columns="name")

    tag_summary = (qdf.assign(tag=qdf["tags"].str.split(", ")).explode("tag")
                   .query("tag != ''").groupby("tag")
                   .agg(quotes=("text", "count"), authors=("author", "nunique"))
                   .sort_values(["quotes", "authors"], ascending=False).reset_index())
    author_summary = (flat.groupby(["author", "country"], dropna=False)
                      .agg(quotes=("text", "count"), avg_quote_length=("quote_length", "mean"))
                      .round(1).sort_values("quotes", ascending=False).reset_index())
    country_summary = (adf.groupby("country", dropna=False)
                       .agg(authors=("name", "count")).sort_values("authors", ascending=False)
                       .reset_index())

    flat.to_csv(out / "quotes.csv", index=False, encoding="utf-8-sig")
    adf.to_csv(out / "authors.csv", index=False, encoding="utf-8-sig")
    (out / "quotes.json").write_text(json.dumps(
        {"quotes": [asdict(q) for q in quotes], "authors": [asdict(a) for a in authors]},
        ensure_ascii=False, indent=2), encoding="utf-8")

    sheets = {"Quotes": flat, "Authors": adf, "Top Tags": tag_summary,
              "By Author": author_summary, "By Country": country_summary}
    widths = {"text": 70, "bio": 80, "tags": 35, "author_url": 40, "url": 40,
              "born_location": 35}
    with pd.ExcelWriter(out / "quotes.xlsx", engine="xlsxwriter") as xw:
        wb = xw.book
        head = wb.add_format({"bold": True, "font_color": "white", "bg_color": "#1F4E78",
                              "border": 1, "text_wrap": True, "valign": "top"})
        wrap = wb.add_format({"text_wrap": True, "valign": "top"})
        for name, df in sheets.items():
            df.to_excel(xw, sheet_name=name, index=False)
            ws = xw.sheets[name]
            for i, col in enumerate(df.columns):
                ws.write(0, i, col, head)
                w = widths.get(col, max(12, min(30, len(col) + 4)))
                ws.set_column(i, i, w, wrap if w >= 35 else None)
            ws.freeze_panes(1, 0)
            ws.autofilter(0, 0, len(df), len(df.columns) - 1)

        # bar chart of the 10 most used tags
        ws = xw.sheets["Top Tags"]
        n = min(10, len(tag_summary))
        chart = wb.add_chart({"type": "bar"})
        chart.add_series({"name": "Quotes", "categories": ["Top Tags", 1, 0, n, 0],
                          "values": ["Top Tags", 1, 1, n, 1], "fill": {"color": "#2E75B6"}})
        chart.set_title({"name": "Top 10 tags"})
        chart.set_y_axis({"reverse": True})
        chart.set_legend({"none": True})
        ws.insert_chart("E2", chart, {"x_scale": 1.3, "y_scale": 1.3})


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--tag", help="only scrape quotes with this tag (e.g. love, life)")
    p.add_argument("--max-pages", type=int, help="limit listing pages")
    p.add_argument("--workers", type=int, default=6, help="parallel author requests")
    p.add_argument("--delay", type=float, default=0.3, help="seconds between listing pages")
    p.add_argument("--out", default="output", help="output folder")
    args = p.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    start = f"{BASE_URL}/tag/{args.tag}/" if args.tag else f"{BASE_URL}/"
    t0 = time.perf_counter()
    session = make_session()
    quotes = scrape_quotes(session, start, args.max_pages, args.delay)
    if not quotes:
        raise SystemExit("No quotes found - check the tag name.")
    authors, failed = scrape_authors(session, quotes, args.workers)
    export(quotes, authors, Path(args.out))
    log.info("done: %d quotes, %d authors, %d failed, %.1fs -> %s/",
             len(quotes), len(authors), len(failed), time.perf_counter() - t0, args.out)


if __name__ == "__main__":
    main()
