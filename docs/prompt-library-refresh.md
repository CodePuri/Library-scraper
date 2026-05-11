# Prompt Library Refresh Automation

This system refreshes the Velocity Prompt Library from plug-and-play source packs. Crawlee handles website crawling, while FastAPI, Groq, and JSON files remain the product boundary.

## Install

Use Python 3.11 or 3.12 for the pinned FastAPI/Pydantic stack.

```bash
python3.11 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

For dynamic Crawlee sources only:

```bash
.venv/bin/python -m pip install "crawlee[playwright]==1.6.3"
.venv/bin/python -m playwright install
```

## Environment

Required:

```bash
GROQ_API_KEY=...
LLM_MODEL=llama-3.3-70b-versatile
API_SECRET=local-refresh-secret
STORAGE_PATH=storage/data
```

Optional Reddit API ingestion:

```bash
REDDIT_CLIENT_ID=...
REDDIT_CLIENT_SECRET=...
REDDIT_USER_AGENT=VelocityPromptLibraryBot/1.0
```

Optional prompt-library storage override:

```bash
PROMPT_LIBRARY_STORAGE_PATH=/absolute/path/to/prompt_library
```

## Run

Validate source packs:

```bash
.venv/bin/python scripts/refresh_prompt_library.py --validate-sources
```

Dry-run two enabled sources:

```bash
.venv/bin/python scripts/refresh_prompt_library.py --dry-run --limit-sources 2
```

Write a refresh:

```bash
.venv/bin/python scripts/refresh_prompt_library.py --write
```

Run one source:

```bash
.venv/bin/python scripts/refresh_prompt_library.py --write --source shadcn-ui
```

Start FastAPI and query the library:

```bash
.venv/bin/python -m uvicorn main:app --reload --port 8000
curl -s http://localhost:8000/library | python3 -m json.tool
curl -s http://localhost:8000/library/sources | python3 -m json.tool
curl -s http://localhost:8000/library/runs/latest | python3 -m json.tool
```

`POST /library/refresh` requires `X-API-Secret` when `API_SECRET` is set.

## Weekly Automation

Keep scheduling outside FastAPI. Recommended cron/Codex job:

```bash
cd /Users/totem/Desktop/Code/Velo
.venv/bin/python scripts/refresh_prompt_library.py --write
```

The refresh job writes `storage/data/prompt_library/index.json`, per-entry JSON files, evidence snapshots, run reports, and incremental state.

## Add A Source

Add a JSON object in `core/prompt_library/sources/custom.json`:

```json
{
  "sources": [
    {
      "id": "example-ui-library",
      "name": "Example UI Library",
      "adapter": "web_crawlee",
      "url": "https://example.com/components",
      "category": "component_library",
      "tags": ["react", "tailwind", "components"],
      "enabled": true,
      "max_pages": 6,
      "refresh_days": 7,
      "priority": 500,
      "crawl_mode": "static"
    }
  ]
}
```

For JS-heavy sites, set `adapter` to `web_crawlee_playwright` and `crawl_mode` to `playwright`, then install the Playwright extra and browser binaries.

For Reddit, use `adapter: "reddit_api"` and configure official Reddit credentials. Do not scrape Reddit HTML.

## Source Contract

Each source supports:

```json
{
  "id": "lowercase-kebab-id",
  "name": "Human Name",
  "adapter": "web_crawlee",
  "url": "https://example.com",
  "category": "component_library",
  "tags": ["prompt", "ui"],
  "enabled": true,
  "max_pages": 4,
  "refresh_days": 7,
  "priority": 100,
  "crawl_mode": "static",
  "params": {},
  "extraction_hints": {}
}
```

Supported adapters: `web_crawlee`, `web_crawlee_playwright`, `rss`, `sitemap`, `json_api`, `reddit_api`, and `manual_seed`.

## Troubleshooting

Python 3.13 may fail with the current pinned FastAPI/Pydantic stack. Use Python 3.11 or 3.12.

Playwright browser install is only needed for dynamic sources. Static sources use `crawlee[beautifulsoup]`.

Failed sources appear in the latest run report and do not delete prior library entries.

If a source produces no new evidence, check robots.txt, crawl permissions, the source URL, and whether the page needs the Playwright adapter.
