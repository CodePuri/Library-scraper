import asyncio
import inspect
import json
import threading
from pathlib import Path
from typing import Callable

from .schema import GenerationResult, LibraryEntry, ScrapedEvidence
from .utils import compact_text, slugify, stable_hash, utc_now


CompleteFunc = Callable[[str, str], str]


def _run_async(coro):
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)

    if not loop.is_running():
        return loop.run_until_complete(coro)

    result = {}

    def runner() -> None:
        try:
            result["value"] = asyncio.run(coro)
        except Exception as exc:  # pragma: no cover - covered by caller failure path.
            result["error"] = exc

    thread = threading.Thread(target=runner, daemon=True)
    thread.start()
    thread.join()
    if "error" in result:
        raise result["error"]
    return result.get("value")


def _system_prompt() -> str:
    return (Path(__file__).resolve().parents[1] / "prompts" / "library_refresh_system.md").read_text(
        encoding="utf-8"
    )


def _evidence_payload(evidence: list[ScrapedEvidence]) -> dict:
    return {
        "task": "Create grounded Velocity Prompt Library entries from this evidence.",
        "constraints": {
            "max_entries": min(8, max(1, len(evidence))),
            "must_use_source_ids": sorted({item.source_id for item in evidence}),
            "do_not_invent_source_urls": True,
        },
        "evidence": [
            {
                "source_id": item.source_id,
                "source_name": item.source_name,
                "source_url": item.source_url,
                "page_url": item.page_url,
                "category": item.metadata.get("category"),
                "tags": item.metadata.get("tags", []),
                "title": compact_text(item.title, 160),
                "description": compact_text(item.description, 240),
                "headings": [compact_text(value, 120) for value in item.headings[:8]],
                "snippets": [compact_text(value, 240) for value in item.snippets[:8]],
                "prompt_blocks": [compact_text(value, 360) for value in item.prompt_blocks[:5]],
                "code_blocks": [compact_text(value, 260) for value in item.code_blocks[:4]],
                "images": [image.model_dump(mode="json") for image in item.images[:5]],
            }
            for item in evidence[:12]
        ],
    }


def _call_complete(system_prompt: str, user_message: str) -> str:
    from core.llm import complete

    return _run_async(complete(system_prompt, user_message, temperature=0.25, max_tokens=4096))


def _parse_json_response(raw: str) -> dict:
    text = (raw or "").strip()
    if text.startswith("```"):
        text = text.strip("`")
        if text.lower().startswith("json"):
            text = text[4:].strip()
    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError("LLM response must be a JSON object")
    return data


def _entry_hash(raw: dict) -> str:
    return stable_hash(
        {
            "title": raw.get("title", ""),
            "category": raw.get("category", ""),
            "source_ids": sorted(raw.get("source_ids", [])),
            "source_urls": sorted(raw.get("source_urls", [])),
            "prompt": raw.get("prompt", ""),
            "target_ai": raw.get("target_ai", ""),
            "use_case": raw.get("use_case", ""),
            "tags": sorted(raw.get("tags", [])),
            "image_prompt": raw.get("image_prompt", ""),
            "negative_image_prompt": raw.get("negative_image_prompt", ""),
        }
    )


def _normalize_entry(raw: dict, evidence: list[ScrapedEvidence]) -> LibraryEntry:
    known_source_ids = {item.source_id for item in evidence}
    known_urls = {item.page_url for item in evidence} | {item.source_url for item in evidence}
    source_ids = [str(source_id) for source_id in raw.get("source_ids", []) if str(source_id).strip()]
    unknown = sorted(set(source_ids) - known_source_ids)
    if unknown:
        raise ValueError(f"entry uses unknown source ids: {', '.join(unknown)}")
    if not source_ids:
        raise ValueError("entry has no source_ids")

    source_urls = [str(url) for url in raw.get("source_urls", []) if str(url).strip()]
    if not source_urls:
        raise ValueError("entry has no source_urls")
    if not any(url in known_urls for url in source_urls):
        raise ValueError("entry source_urls are not grounded in evidence")

    content_hash = _entry_hash(raw)
    now = utc_now()
    title = compact_text(str(raw.get("title", "Prompt Library Entry")), 120)
    normalized = {
        **raw,
        "id": raw.get("id") or f"{slugify(title)}-{content_hash[:10]}",
        "title": title,
        "source_ids": source_ids,
        "source_urls": source_urls,
        "tags": [str(tag).strip().lower() for tag in raw.get("tags", []) if str(tag).strip()],
        "content_hash": content_hash,
        "created_at": raw.get("created_at") or now,
        "updated_at": now,
    }
    return LibraryEntry.model_validate(normalized)


def generate_entries_from_evidence(
    evidence: list[ScrapedEvidence],
    complete_func: CompleteFunc | None = None,
) -> GenerationResult:
    if not evidence:
        return GenerationResult()

    system_prompt = _system_prompt()
    user_message = json.dumps(_evidence_payload(evidence), ensure_ascii=False)
    errors: list[str] = []
    entries: list[LibraryEntry] = []

    try:
        if complete_func is None:
            raw_response = _call_complete(system_prompt, user_message)
        else:
            response = complete_func(system_prompt, user_message)
            raw_response = _run_async(response) if inspect.isawaitable(response) else response
        data = _parse_json_response(raw_response)
    except KeyError as exc:
        if str(exc).strip("'") == "GROQ_API_KEY":
            return GenerationResult(errors=["generation failed: GROQ_API_KEY is not configured"])
        return GenerationResult(errors=[f"generation failed: missing environment variable {exc}"])
    except Exception as exc:
        return GenerationResult(errors=[f"generation failed: {exc}"])

    raw_entries = data.get("entries", [])
    if not isinstance(raw_entries, list):
        return GenerationResult(errors=["LLM response entries must be a list"])

    for raw in raw_entries:
        if not isinstance(raw, dict):
            errors.append("entry is not a JSON object")
            continue
        try:
            entries.append(_normalize_entry(raw, evidence))
        except Exception as exc:
            errors.append(str(exc))

    return GenerationResult(entries=entries, errors=errors)
