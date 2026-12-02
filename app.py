"""Streamlit demo for the Quotes & Authors Scraper.

Shows the saved results in output/ and can run a small live scrape of the
practice site quotes.toscrape.com with the real scraper.py code.
    streamlit run app.py
"""
import time
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

import scraper

OUT = Path(__file__).parent / "output"
REPO = "https://github.com/FatimaShiraz05/quotes-scraper"
LIVE_PAGES = 2

st.set_page_config(page_title="Quotes & Authors Scraper", page_icon="🕸️", layout="wide")


@st.cache_data
def load():
    return pd.read_csv(OUT / "quotes.csv"), pd.read_csv(OUT / "authors.csv"), (OUT / "quotes.xlsx").read_bytes()


@st.cache_data(ttl=3600, show_spinner="Scraping quotes.toscrape.com...")
def live_scrape():
    """At most one small scrape per hour, shared by all visitors."""
    start = time.perf_counter()
    quotes = scraper.scrape_quotes(scraper.make_session(), f"{scraper.BASE_URL}/", LIVE_PAGES, 0.5)
    rows = [{"page": q.page, "text": q.text, "author": q.author, "tags": ", ".join(q.tags)} for q in quotes]
    return pd.DataFrame(rows), time.perf_counter() - start, time.strftime("%d %b %Y, %H:%M UTC", time.gmtime())


quotes, authors, xlsx = load()

st.title("🕸️ Quotes & Authors Scraper")
st.write("Collects every quote from a website, opens each author's page for the details, "
         "and delivers one clean Excel file.")
st.caption("The source is quotes.toscrape.com, a public site made for scraping practice.")

c1, c2, c3, c4 = st.columns(4)
c1.metric("Quotes", len(quotes))
c2.metric("Author profiles", len(authors))
c3.metric("Countries", authors["country"].nunique())
c4.metric("Different tags", quotes["tags"].dropna().str.split(", ").explode().nunique())

st.download_button("⬇️ Download the Excel file", xlsx, file_name="quotes.xlsx",
                   mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

tab1, tab2, tab3, tab4 = st.tabs(["📄 Quotes", "👤 Authors", "📊 Top tags", "⚡ Live scrape"])

with tab1:
    left, right = st.columns(2)
    word = left.text_input("Search in quotes")
    author = right.selectbox("Author", ["All"] + sorted(quotes["author"].unique()))
    q = quotes if author == "All" else quotes[quotes["author"] == author]
    if word:
        q = q[q["text"].str.contains(word, case=False, regex=False)]
    st.caption(f"{len(q)} of {len(quotes)} quotes")
    st.dataframe(q[["text", "author", "tags", "born_date", "country"]], hide_index=True, width="stretch",
                 column_config={"text": st.column_config.TextColumn("text", width="large")})

with tab2:
    st.dataframe(authors[["name", "born_date", "born_location", "country", "bio_words", "url"]],
                 hide_index=True, width="stretch", column_config={"url": st.column_config.LinkColumn("url")})

with tab3:
    tags = quotes["tags"].dropna().str.split(", ").explode().value_counts().head(10).reset_index()
    tags.columns = ["tag", "quotes"]
    st.altair_chart(alt.Chart(tags).mark_bar(color="#2E75B6").encode(
        x=alt.X("quotes:Q", title="Number of quotes", axis=alt.Axis(tickMinStep=1)),
        y=alt.Y("tag:N", sort="-x", title=None), tooltip=["tag", "quotes"]), width="stretch")

with tab4:
    st.write(f"Runs the real scraper on the first {LIVE_PAGES} pages. "
             "To stay polite, the result is reused for one hour.")
    if st.button("Run live scrape", type="primary"):
        try:
            rows, seconds, when = live_scrape()
            st.success(f"{len(rows)} quotes from {LIVE_PAGES} pages in {seconds:.1f} seconds (scraped {when})")
            st.dataframe(rows, hide_index=True, width="stretch")
        except Exception as e:
            st.error(f"The site did not answer right now ({type(e).__name__}). The saved results still work.")

st.divider()
st.caption(f"Built by Fatima Shiraz · Python, requests, BeautifulSoup, pandas, Streamlit · [Code on GitHub]({REPO})")
