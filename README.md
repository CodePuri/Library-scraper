# Library Scraper
Library Scraper is a FastAPI + Crawlee pipeline that collects prompt evidence from configured sources and writes grounded prompt-library entries to JSON storage.

## Scope
The active codebase now focuses only on scraping, evidence extraction, prompt-library generation, and the `/library*` API surface.
Legacy prompt-enhancement UI, MCP server code, and old build artifacts were moved to `outdated/` and documented in `outdated/index.md`.

## Quickstart
Use Python 3.11 or 3.12.

```bash
python3.11 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

Create a local `.env` file:

```bash
GROQ_API_KEY=...
LLM_MODEL=llama-3.3-70b-versatile
API_SECRET=local-refresh-secret
STORAGE_PATH=storage/data
```

Start the API:

```bash
.venv/bin/python -m uvicorn main:app --reload --port 8000
```

## Run the scraper refresh
Validate source packs:

```bash
.venv/bin/python scripts/refresh_prompt_library.py --validate-sources
```

Dry run:

```bash
.venv/bin/python scripts/refresh_prompt_library.py --dry-run --limit-sources 2
```

Write refresh output:

```bash
.venv/bin/python scripts/refresh_prompt_library.py --write
```

Query results:

```bash
curl -s http://localhost:8000/library | python3 -m json.tool
curl -s http://localhost:8000/library/sources | python3 -m json.tool
curl -s http://localhost:8000/library/runs/latest | python3 -m json.tool
```

More operational details are in `docs/prompt-library-refresh.md`.
