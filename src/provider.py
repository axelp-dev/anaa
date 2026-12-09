"""
RSS feeds fetcher and full-text Markdown extractor
"""

import time
from datetime import UTC, datetime

import feedparser
import trafilatura

from src.db import (
    Article,
    ArticleStatus,
    get_config,
    init_db,
    insert_raw,
    url_exists,
)


def parse_entry_date(entry) -> str:
    """Extract ISO-8601 date from RSS entry, fallback to current UTC time."""
    parsed = getattr(entry, "published_parsed", None) or getattr(
        entry, "updated_parsed", None
    )
    if parsed:
        dt = datetime.fromtimestamp(time.mktime(parsed), tz=UTC)
        return dt.isoformat()
    return datetime.now(UTC).isoformat()


def extract_markdown(url: str) -> str | None:
    """Download page and extract clean Markdown body."""
    downloaded = trafilatura.fetch_url(url)
    if not downloaded:
        return None

    return trafilatura.extract(
        downloaded,
        output_format="markdown",
        include_links=False,
        include_images=False,
        include_tables=True,
        favor_precision=True,
    )


def run_provider(max_per_feed: int = 15) -> None:
    """Fetch all configured RSS feeds and insert new articles into SQLite."""
    init_db()
    config = get_config()
    feeds = config.get("feeds", [])

    inserted_count = 0
    error_count = 0

    for feed_cfg in feeds:
        source_name = feed_cfg["name"]
        feed_url = feed_cfg["url"]
        print(f"Fetching [{source_name}]...")

        parsed_feed = feedparser.parse(feed_url)
        entries = parsed_feed.entries[:max_per_feed]

        for entry in entries:
            url = getattr(entry, "link", None)
            if not url or url_exists(url):
                continue

            title = getattr(entry, "title", "Sans titre").strip()
            published_at = parse_entry_date(entry)

            raw_md = extract_markdown(url)

            # Si l'extraction échoue ou renvoie trop peu de texte (ex: paywall / vidéo)
            if not raw_md or len(raw_md.strip()) < 300:
                article = Article(
                    url=url,
                    source=source_name,
                    title=title,
                    published_at=published_at,
                    raw_content=raw_md,
                    status=ArticleStatus.EXTRACT_ERROR,
                )
                insert_raw(article)
                error_count += 1
                print(f"  [!] Extraction vide/trop courte : {title}")
                continue

            article = Article(
                url=url,
                source=source_name,
                title=title,
                published_at=published_at,
                raw_content=raw_md,
                status=ArticleStatus.RAW,
            )
            insert_raw(article)
            inserted_count += 1
            print(f"  [+] Ajouté : {title}")

            # Petite pause courtoise pour éviter le rate-limiting des serveurs
            time.sleep(0.5)

    print(
        f"\nTerminé : {inserted_count} nouveaux articles 'raw', {error_count} erreurs d'extraction."
    )


if __name__ == "__main__":
    run_provider()
