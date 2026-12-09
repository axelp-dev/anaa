"""
Editorial builder: groups selected daily articles by section, adds reading time,
abstract callouts, and compiles a structured EPUB via Pandoc.
"""

import subprocess
from collections import defaultdict
from datetime import datetime
from pathlib import Path

from ollama import Client
from pydantic import BaseModel, Field

from src.db import Article, get_candidates, get_config, mark_published

OUTPUT_DIR = Path("data/output")

SECTION_ORDER = [
    "Espace & Sciences",
    "Tech & IA",
    "Géopolitique",
    "Institutions & Économie",
]


class DailyEdition(BaseModel):
    selected_ids: list[int] = Field(
        min_length=1,
        max_length=15,
        description="IDs des articles retenus, équilibrés entre les rubriques et sans doublon.",
    )
    daily_abstract: str = Field(
        description="Édito de 4 à 6 phrases en français présentant les grands thèmes de l'édition du jour."
    )


CURATOR_PROMPT = """Tu es le rédacteur en chef d'un quotidien de fond.
À partir des articles candidats (ID, rubrique, titre, source, note, mots-clés, abstract) :
1. Retiens les meilleurs articles du jour en veillant à équilibrer les rubriques et en éliminant les doublons de sujet.
2. Rédige un édito fluide en français (4 à 6 phrases) qui introduit les sujets majeurs du numéro."""


def estimate_reading_minutes(text: str | None) -> int:
    """Estimate reading minutes for an article"""
    if not text:
        return 1
    words = len(text.split())
    return max(1, round(words / 230))


def format_candidates_for_llm(candidates: list[Article]) -> str:
    """Format Article container into str lines for LLM call"""
    lines = []
    for art in candidates:
        tags = ", ".join(art.keywords or [])
        lines.append(
            f"- ID: {art.id} | Rubrique: {art.category} | Score: {art.score}/10 | Source: {art.source}\n"
            f"  Titre: {art.title}\n"
            f"  Mots-clés: {tags}\n"
            f"  Abstract: {art.abstract}"
        )
    return "\n\n".join(lines)


def build_markdown(
    edition_date: str, daily_abstract: str, articles: list[Article]
) -> str:
    """Builb Markdown daily journal"""
    # Process journal reading time
    total_minutes = sum(estimate_reading_minutes(a.raw_content) for a in articles)

    parts = [
        "---",
        f'title: "Dyson Journal - Édition du {edition_date}"',
        f'subtitle: "{len(articles)} articles — ~{total_minutes} min de lecture"',
        'author: "ANAA - Veille RSS"',
        "lang: fr",
        "---",
        "",
        "# Édito du jour",
        "",
        daily_abstract,
        "",
        f"*Numéro composé de {len(articles)} articles (temps de lecture total estimé : {total_minutes} min).*",
        "",
        "---",
        "",
    ]

    # Grouping articles by themes
    grouped: dict[str, list[Article]] = defaultdict(list)
    for art in articles:
        grouped[art.category or "Divers"].append(art)

    ordered_sections = [s for s in SECTION_ORDER if s in grouped] + [
        s for s in grouped if s not in SECTION_ORDER
    ]

    for section in ordered_sections:
        section_articles = sorted(
            grouped[section], key=lambda a: a.score or 0, reverse=True
        )
        parts.extend([f"# {section}", ""])

        for art in section_articles:
            read_time = estimate_reading_minutes(art.raw_content)
            tags = ", ".join(art.keywords or [])

            parts.extend(
                [
                    f"## [{read_time} min] {art.title}",
                    "",
                    f"**Source :** {art.source} | **Pertinence :** {art.score}/10  ",
                    f"**Mots-clés :** *{tags}*",
                    "",
                    f"> **En bref :** {art.abstract}",
                    "",
                    art.raw_content or "",
                    "",
                    "---",
                    "",
                ]
            )

    return "\n".join(parts)


def compile_epub(md_path: Path, epub_path: Path) -> None:
    """Render Markdown journal to .epub file"""
    cmd = [
        "pandoc",
        str(md_path),
        "-o",
        str(epub_path),
        "--toc",
        "--toc-depth=2",
    ]
    subprocess.run(cmd, check=True)


def run_builder() -> Path | None:
    """Wrapper for article building"""
    # Load config
    config = get_config()
    min_score = config.get("min_score", 6)
    max_articles = config.get("max_articles_per_edition", 15)

    # Load candidates articles
    candidates = get_candidates(min_score=min_score, hours=48)
    if not candidates:
        print(f"Aucun article candidat avec un score >= {min_score}.")
        return None

    # Instanciate ollama process
    ollama_cfg = config.get("ollama", {})
    client = Client(host=ollama_cfg.get("host", "http://localhost:11434"))
    model = ollama_cfg.get("model", "qwen2.5:7b")

    # Ask ollama for article selection
    response = client.chat(
        model=model,
        messages=[
            {"role": "system", "content": CURATOR_PROMPT},
            {
                "role": "user",
                "content": f"Sélectionne jusqu'à {max_articles} articles parmi :\n\n{format_candidates_for_llm(candidates)}",
            },
        ],
        format=DailyEdition.model_json_schema(),
        options={"temperature": 0.2, "num_ctx": 4096},
    )

    edition = DailyEdition.model_validate_json(response.message.content)
    valid_map = {art.id: art for art in candidates}
    selected_articles = [valid_map[i] for i in edition.selected_ids if i in valid_map]

    if not selected_articles:
        print("Aucun ID valide retourné par le curateur.")
        return None

    # Build Markdown journal
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    today_str = datetime.now().strftime("%Y-%m-%d")
    md_path = OUTPUT_DIR / f"edition_{today_str}.md"
    epub_path = OUTPUT_DIR / f"edition_{today_str}.epub"

    md_content = build_markdown(today_str, edition.daily_abstract, selected_articles)
    md_path.write_text(md_content, encoding="utf-8")

    # Compile to EPUB
    compile_epub(md_path, epub_path)
    mark_published([art.id for art in selected_articles])

    print(f"Édition générée : {epub_path} ({len(selected_articles)} articles)")
    return epub_path


if __name__ == "__main__":
    run_builder()
