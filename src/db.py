"""
SQLite database management & config parsing
"""

import json
import sqlite3
from enum import StrEnum

from typing import Literal

from ollama import Client
from pydantic import BaseModel, Field


from pydantic import BaseModel

# --- General CONFIG ----
DB_PATH = "data/db.sqlite"
CONFIG_PATH = "data/config.json"


def get_config(config_path: str = CONFIG_PATH) -> dict:
    """Load & return config"""
    with open(config_path, "r", encoding="utf-8") as file:
        config = json.load(file)
    return config


# --- SQLite DB Calls ----


CategoryType = Literal[
    "Espace & Sciences",
    "Tech & IA",
    "Géopolitique",
    "Institutions & Économie",
]


class ArticleIndex(BaseModel):
    score: int = Field(ge=1, le=10)
    category: CategoryType = Field(description="Rubrique principale de l'article.")
    keywords: list[str] = Field(
        min_length=3,
        max_length=6,
        description="3 à 6 mots-clés précis en français (domaine, concepts, entités).",
    )
    abstract: str = Field(description="Résumé factuel de 2 à 3 phrases en français.")


class ArticleStatus(StrEnum):
    RAW = "raw"  # Extrait, en attente d'indexation LLM
    EXTRACT_ERROR = "extract_error"  # Paywall ou échec trafilatura
    INDEXED = "indexed"  # Noté et résumé par Ollama, candidat à l'édition
    PUBLISHED = "published"  # Déjà inclus dans un EPUB quotidien


class Article(BaseModel):
    """Article Container"""

    id: int | None = None
    url: str | None = None
    raw_content: str | None = None
    title: str | None = None
    date: str | None = None
    published_at: str | None = None
    source: str | None = None
    abstract: str | None = None
    keywords: list[str] | None = None
    score: int | None = None
    status: ArticleStatus = ArticleStatus.RAW
    category: CategoryType | None = None


def init_db(db_path: str = DB_PATH):
    """Init database"""
    conn = sqlite3.connect(db_path)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS articles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            url TEXT UNIQUE,
            title TEXT,
            raw_markdown TEXT,
            score INTEGER,
            keywords TEXT,
            abstract TEXT,
            status TEXT DEFAULT 'raw',
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP, 
            published_at DATETIME DEFAULT CURRENT_TIMESTAMP, 
            source TEXT, 
            category TEXT
        )
    """)
    conn.commit()
    return conn


def url_exists(url: str, db_path: str = DB_PATH) -> bool:
    """Check if an URL is already stored before fetching full page"""
    with sqlite3.connect(db_path) as conn:
        cur = conn.execute("SELECT 1 FROM articles WHERE url = ?", (url,))
        return cur.fetchone() is not None


def insert_raw(art: Article, db_path: str = DB_PATH) -> None:
    """Insert raw Article container into SQLite database"""
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """
            INSERT OR IGNORE INTO articles 
            (url, source, title, published_at, raw_markdown, score, keywords, abstract, status)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                art.url,
                art.source,
                art.title,
                art.published_at,
                art.raw_content,
                art.score,
                json.dumps(art.keywords, ensure_ascii=False),
                art.abstract,
                art.status.value,
            ),
        )


def get_raw_articles(limit: int = 50, db_path: str = DB_PATH) -> list[Article]:
    """Fetch all articles with status 'raw'."""
    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT * FROM articles WHERE status = ? LIMIT ?",
            (ArticleStatus.RAW.value, limit),
        ).fetchall()
        return [
            Article(
                id=row["id"],
                url=row["url"],
                source=row["source"],
                title=row["title"],
                published_at=row["published_at"],
                raw_content=row["raw_markdown"],
                status=ArticleStatus(row["status"]),
            )
            for row in rows
        ]


def update_indexed_article(
    article_id: int,
    score: int,
    keywords: list[str],
    abstract: str,
    db_path: str = DB_PATH,
) -> None:
    """Update article metadata after Ollama indexing."""
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """
            UPDATE articles
            SET score = ?, keywords = ?, abstract = ?, status = ?
            WHERE id = ?
            """,
            (
                score,
                json.dumps(keywords, ensure_ascii=False),
                abstract,
                ArticleStatus.INDEXED.value,
                article_id,
            ),
        )


def get_candidates(
    min_score: int = 8, hours: int = 48, db_path: str = DB_PATH
) -> list[Article]:
    """Fetch recent indexed articles above min_score."""
    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            """
            SELECT * FROM articles
            WHERE status = ?
              AND score >= ?
              AND created_at >= datetime('now', ?)
            ORDER BY score DESC, published_at DESC
            """,
            (ArticleStatus.INDEXED.value, min_score, f"-{hours} hours"),
        ).fetchall()

        return [
            Article(
                id=row["id"],
                url=row["url"],
                source=row["source"],
                title=row["title"],
                published_at=row["published_at"],
                raw_content=row["raw_markdown"],
                abstract=row["abstract"],
                keywords=json.loads(row["keywords"]) if row["keywords"] else [],
                score=row["score"],
                status=ArticleStatus(row["status"]),
            )
            for row in rows
        ]


def mark_published(article_ids: list[int], db_path: str = DB_PATH) -> None:
    """Mark selected articles as published."""
    if not article_ids:
        return
    placeholders = ",".join("?" for _ in article_ids)
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            f"UPDATE articles SET status = ? WHERE id IN ({placeholders})",
            [ArticleStatus.PUBLISHED.value, *article_ids],
        )
