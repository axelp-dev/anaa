"""
CLI entrypoint for the personal press pipeline
"""

import argparse
import sqlite3

from src.builder import run_builder
from src.db import DB_PATH, ArticleStatus
from src.provider import run_provider
from src.reader import run_reader

# --- SQLITE HELPER ----------------------------------


def print_stats(db_path: str = DB_PATH) -> None:
    with sqlite3.connect(db_path) as conn:
        rows = conn.execute(
            "SELECT status, COUNT(*) FROM articles GROUP BY status"
        ).fetchall()
        print("--- État de la base ---")
        for status, count in rows:
            print(f"  {status:<15} : {count}")


def reset_status(target: str, db_path: str = DB_PATH) -> None:
    with sqlite3.connect(db_path) as conn:
        if target == "raw":
            conn.execute(
                "UPDATE articles SET status = ?, score = NULL, keywords = NULL, abstract = NULL WHERE status != ?",
                (ArticleStatus.RAW.value, ArticleStatus.EXTRACT_ERROR.value),
            )
            print("Tous les articles valides ont été repassés en 'raw'.")
        elif target == "indexed":
            conn.execute(
                "UPDATE articles SET status = ? WHERE status = ?",
                (ArticleStatus.INDEXED.value, ArticleStatus.PUBLISHED.value),
            )
            print("Les articles 'published' ont été repassés en 'indexed'.")


# --- MAIN ----------------------------------


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="anaa-press",
        description="Agrégateur RSS, indexation Ollama et génération EPUB quotidienne.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    # 1. fetch
    p_fetch = subparsers.add_parser("fetch", help="Récupère les nouveaux articles RSS")
    p_fetch.add_argument("--max", type=int, default=15, help="Max d'articles par flux")

    # 2. index
    p_index = subparsers.add_parser(
        "index", help="Analyse et note les articles 'raw' via Ollama"
    )
    p_index.add_argument(
        "--limit", type=int, default=50, help="Nombre max d'articles à traiter"
    )

    # 3. build
    subparsers.add_parser(
        "build", help="Sélectionne les articles et compile l'EPUB du jour"
    )

    # 4. run (pipeline complet)
    p_run = subparsers.add_parser(
        "run", help="Exécute fetch -> index -> build à la chaîne"
    )
    p_run.add_argument("--max", type=int, default=15, help="Max d'articles par flux")
    p_run.add_argument(
        "--limit", type=int, default=100, help="Limite d'indexation Ollama"
    )

    # 5. stats & reset
    subparsers.add_parser("stats", help="Affiche les statistiques de la base SQLite")
    p_reset = subparsers.add_parser("reset", help="Réinitialise les statuts en base")
    p_reset.add_argument("target", choices=["raw", "indexed"], help="Statut cible")

    args = parser.parse_args()

    if args.command == "fetch":
        run_provider(max_per_feed=args.max)
    elif args.command == "index":
        run_reader(limit=args.limit)
    elif args.command == "build":
        run_builder()
    elif args.command == "run":
        run_provider(max_per_feed=args.max)
        run_reader(limit=args.limit)
        run_builder()
    elif args.command == "stats":
        print_stats()
    elif args.command == "reset":
        reset_status(args.target)


if __name__ == "__main__":
    main()
