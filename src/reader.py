"""
LLM reader: scores, tags, and abstracts 'raw' articles via Ollama
"""

from ollama import Client

from src.db import (
    ArticleIndex,
    get_config,
    get_raw_articles,
    update_indexed_article,
)

SYSTEM_PROMPT = """Tu es un rédacteur en chef exigeant qui trie et classe des articles de fond pour un quotidien personnel.

RUBRIQUES AUTORISÉES (champ 'category') :
- "Espace & Sciences" : Astrophysique, exploration spatiale, physique fondamentale, mathématiques, géophysique, climat et découvertes scientifiques majeures.
- "Tech & IA" : Informatique, intelligence artificielle, modélisation, calcul scientifique, cybersécurité et souveraineté numérique.
- "Géopolitique" : Relations internationales, stratégie, défense, conflits, diplomatie et grands équilibres mondiaux.
- "Institutions & Économie" : Fonctionnement des institutions françaises et européennes (droit constitutionnel, lois, finances publiques), macroéconomie, commerce international, industrie et énergie.

BARÈME DE NOTATION (champ 'score' de 1 à 10) :
- 9-10 : Article de fond dense et rigoureux en plein cœur d'une des 4 rubriques.
- 7-8 : Analyse sérieuse et bien documentée dans l'une des 4 rubriques.
- 5-6 : Vulgarisation légère ou sujet connexe secondaire.
- 1-4 : Hors-sujet (à éliminer).

EXCLUSIONS STRICTES (toujours noter entre 1 et 4) :
- Politique politicienne : petites phrases, sondages, polémiques de partis, campagnes électorales locales.
- Biologie animale ou botanique descriptive (ex: comportement des iguanes, espèces d'oiseaux), santé grand public (rhume, nutrition), faits divers, sport, culture/médias.

EXEMPLES DE CALIBRATION :
- "La mission PLATO scrute les exoplanètes" -> score: 9, category: "Espace & Sciences"
- "49-3 : faudrait-il renforcer le Parlement face à l'exécutif ?" -> score: 8, category: "Institutions & Économie"
- "Pourquoi les marchés financiers ne récompensent pas les politiques climatiques" -> score: 8, category: "Institutions & Économie"
- "Les iguanes peuvent perdre un quart de leur taille pour s'adapter" -> score: 3, category: "Espace & Sciences"
- "Toux, nez qui coule : pourquoi certains symptômes s'attardent ?" -> score: 2, category: "Espace & Sciences"

RÈGLES DE SORTIE :
- Rédige TOUJOURS 'keywords' et 'abstract' en français, même si l'article source est en anglais.
- L'abstract doit aller droit au but (2 à 3 phrases factuelles, sans formule creuse comme "Cet article présente...")."""


def run_reader(limit: int = 30) -> None:
    config = get_config()
    ollama_cfg = config.get("ollama", {})
    host = ollama_cfg.get("host", "http://localhost:11434")
    model = ollama_cfg.get("model", "qwen2.5:7b")

    client = Client(host=host)
    raw_articles = get_raw_articles(limit=limit)

    if not raw_articles:
        print("Aucun article 'raw' à traiter.")
        return

    print(f"Indexation de {len(raw_articles)} articles avec {model} ({host})...\n")

    for art in raw_articles:
        # On limite à ~12 000 caractères pour rester bien dans le contexte
        excerpt = (art.raw_content or "")[:12000]
        user_prompt = (
            f"Titre : {art.title}\nSource : {art.source}\n\nContenu :\n{excerpt}"
        )

        try:
            response = client.chat(
                model=model,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": user_prompt},
                ],
                format=ArticleIndex.model_json_schema(),
                options={
                    "temperature": 0,
                    "num_ctx": 8192,  # Garantit une fenêtre suffisante pour les longs articles Quanta
                },
            )

            parsed = ArticleIndex.model_validate_json(response.message.content)
            update_indexed_article(
                article_id=art.id,
                score=parsed.score,
                keywords=parsed.keywords,
                abstract=parsed.abstract,
            )
            print(f"  [{parsed.score:2d}/10] {art.title}")
            print(f"          Tags : {', '.join(parsed.keywords)}")

        except Exception as e:
            print(f"  [!] Erreur sur l'article {art.id} ({art.title}) : {e}")


if __name__ == "__main__":
    run_reader()
