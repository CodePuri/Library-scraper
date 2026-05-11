import os

from fastapi import APIRouter, Header, HTTPException
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from core.prompt_library import store
from core.prompt_library.refresh import refresh_prompt_library
from core.prompt_library.source_loader import load_sources


router = APIRouter(tags=["library"])


class RefreshRequest(BaseModel):
    dry_run: bool = True
    limit_sources: int | None = Field(default=None, ge=1)
    source: str | None = None


@router.get("/library")
def list_library(
    category: str | None = None,
    tag: str | None = None,
    target_ai: str | None = None,
    q: str | None = None,
    limit: int = 50,
):
    entries = store.search_entries(category=category, tag=tag, target_ai=target_ai, q=q, limit=limit)
    return {
        "count": len(entries),
        "entries": [entry.model_dump(mode="json") for entry in entries],
    }


@router.get("/library/sources")
def list_sources():
    sources = load_sources(enabled_only=False)
    return {"count": len(sources), "sources": [source.model_dump(mode="json") for source in sources]}


@router.get("/library/runs/latest")
def latest_run():
    return store.latest_run()


@router.post("/library/refresh")
async def refresh_library(
    request: RefreshRequest,
    x_api_secret: str | None = Header(default=None, alias="X-API-Secret"),
):
    expected_secret = os.getenv("API_SECRET", "").strip()
    if expected_secret and x_api_secret != expected_secret:
        raise HTTPException(status_code=401, detail="Invalid API secret")

    run = await run_in_threadpool(
        refresh_prompt_library,
        dry_run=request.dry_run,
        limit_sources=request.limit_sources,
        source_id=request.source,
    )
    return run.model_dump(mode="json")


@router.get("/library/{entry_id}")
def get_library_entry(entry_id: str):
    entry = store.get_entry(entry_id)
    if not entry:
        raise HTTPException(status_code=404, detail="Library entry not found")
    return entry.model_dump(mode="json")
