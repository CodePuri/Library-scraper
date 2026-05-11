import json
import os
from pathlib import Path
from typing import Any

from .schema import LibraryEntry
from .utils import repo_root, utc_now


def library_root() -> Path:
    explicit = os.getenv("PROMPT_LIBRARY_STORAGE_PATH", "").strip()
    if explicit:
        return Path(explicit)

    base_env = os.getenv("STORAGE_PATH", "").strip()
    if base_env:
        base = Path(base_env)
        if not base.is_absolute():
            base = repo_root() / base
    else:
        base = repo_root() / "storage" / "data"
    return base / "prompt_library"


def _read_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")
    tmp.replace(path)


def _entry_path(entry_id: str) -> Path:
    return library_root() / "entries" / f"{entry_id}.json"


def load_index() -> dict:
    return _read_json(
        library_root() / "index.json",
        {"version": 1, "updated_at": "", "entries": [], "sources": [], "last_run_id": ""},
    )


def write_library(entries: list[LibraryEntry], sources: list[dict], last_run_id: str) -> None:
    root = library_root()
    root.mkdir(parents=True, exist_ok=True)
    entry_data = []
    for entry in sorted(entries, key=lambda item: item.id):
        data = entry.model_dump(mode="json")
        _write_json(_entry_path(entry.id), data)
        entry_data.append(data)

    _write_json(
        root / "index.json",
        {
            "version": 1,
            "updated_at": utc_now(),
            "entries": entry_data,
            "sources": sources,
            "last_run_id": last_run_id,
        },
    )


def get_entry(entry_id: str) -> LibraryEntry | None:
    path = _entry_path(entry_id)
    if path.exists():
        return LibraryEntry.model_validate(_read_json(path, {}))
    for raw in load_index().get("entries", []):
        if raw.get("id") == entry_id:
            return LibraryEntry.model_validate(raw)
    return None


def all_entries() -> list[LibraryEntry]:
    entries = []
    for raw in load_index().get("entries", []):
        entry = get_entry(raw.get("id", ""))
        if entry:
            entries.append(entry)
    return entries


def search_entries(
    category: str | None = None,
    tag: str | None = None,
    target_ai: str | None = None,
    q: str | None = None,
    limit: int = 50,
) -> list[LibraryEntry]:
    query = (q or "").lower().strip()
    results = []
    for entry in all_entries():
        if category and entry.category != category:
            continue
        if tag and tag.lower() not in {item.lower() for item in entry.tags}:
            continue
        if target_ai and entry.target_ai.lower() != target_ai.lower():
            continue
        haystack = " ".join([entry.title, entry.prompt, entry.use_case, " ".join(entry.tags)]).lower()
        if query and query not in haystack:
            continue
        results.append(entry)
    return results[: max(1, min(limit, 200))]


def save_evidence(source_id: str, evidence: list[dict]) -> None:
    _write_json(library_root() / "evidence" / source_id / "latest.json", {"updated_at": utc_now(), "evidence": evidence})


def load_state() -> dict:
    return _read_json(library_root() / "state.json", {"sources": {}})


def save_state(state: dict) -> None:
    _write_json(library_root() / "state.json", state)


def append_run(run: dict) -> None:
    run_id = run.get("id") or f"run-{utc_now()}"
    run = {**run, "id": run_id}
    _write_json(library_root() / "runs" / f"{run_id}.json", run)
    index = _read_json(library_root() / "runs" / "index.json", {"runs": []})
    runs = [item for item in index.get("runs", []) if item.get("id") != run_id]
    runs.insert(0, {"id": run_id, "finished_at": run.get("finished_at", ""), "entries_created": run.get("entries_created", 0)})
    _write_json(library_root() / "runs" / "index.json", {"runs": runs[:100]})


def latest_run() -> dict:
    index = _read_json(library_root() / "runs" / "index.json", {"runs": []})
    if not index.get("runs"):
        return {}
    run_id = index["runs"][0]["id"]
    return _read_json(library_root() / "runs" / f"{run_id}.json", {})

