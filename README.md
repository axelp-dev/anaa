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

## CLI Usage 

> TODO : Write this section
