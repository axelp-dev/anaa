# Anaa - Daily Journal Generation 

*A RSS feed parser & LLM-assisted Markdown/EPUB journal generation.*

## Key Features 

- RSS-feed parser & export using `trafilatura`. 
- SQLite article database for rich article containers. 
- Ollama based article parsing & evaluation. 
- Daily journal generation from parsed articles choosen by Ollama model. 
- Markdown & EPUB export. 

## Project Structure 

```text 
.
├── data
│   ├── config.json     # Ollama config & RSS feeds 
│   └── db.sqlite       # Articles database
├── main.py             # CLI wrapper
├── README.md
├── requirements.txt
└── src
    ├── builder.py      # Journal builder 
    ├── db.py           # SQLite DB I/O
    ├── provider.py     # RSS-feed provider
    └── reader.py       # LLM calls for articles parsing
```


## Prerequisites & Setup

1. Clone the repository 
```bash 
git clone https://github.com/axelp-dev/operon.git
```

2. Install Python virtual environment
```bash 
python -m venv .venv 
source .venv/bin/activate 
pip install -r requirements.txt
```

3. Pull Ollama models for article evaluation & journal building 
```bash 
# Launch ollama backend (on MacOS)
brew services start ollama 
ollama pull qwen:2.5:7b
```

4. Edit configuration file into `data/config.json` by adding your Ollama model & wanted RSS feeds. 

## Database Management

Local database (`data/db.sqlite`) stores all extracted articles and their current state in the pipeline (`raw`, `extract_error`, `indexed`, `published`).

### Inspect & Statistics

```bash
# Count number of articles by status
sqlite3 data/db.sqlite "SELECT status, COUNT(*) AS total FROM articles GROUP BY status;"

# Display theme repartition & average note
sqlite3 data/db.sqlite "SELECT category, COUNT(*) AS nb, ROUND(AVG(score), 1) AS note_moy FROM articles WHERE score IS NOT NULL GROUP BY category;"

# List top 15 articles for the next edition 
sqlite3 data/db.sqlite "SELECT id, score, category, source, title FROM articles WHERE status = 'indexed' ORDER BY score DESC, published_at DESC LIMIT 15;"

# Check side articles (score < 6)
sqlite3 data/db.sqlite "SELECT id, score, source, title FROM articles WHERE status = 'indexed' AND score < 6 ORDER BY score DESC;"
```

### Reinit & Cleanup 

```bash 
# Force complete reindex
sqlite3 data/db.sqlite "UPDATE articles SET status = 'raw', score = NULL, keywords = NULL, abstract = NULL, category = NULL WHERE status != 'extract_error';"

# Re-generate daily EPUB without downloading more articles
python -m src.cli reset indexed && python -m src.cli build
```
