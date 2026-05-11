from .adapters import collect_source_evidence
from .generator import generate_entries_from_evidence
from .schema import LibraryEntry, PromptSource, RefreshRun, ScrapedEvidence
from .source_loader import load_sources
from . import store
from .utils import stable_hash, utc_now


def _run_id(started_at: str) -> str:
    return f"run-{stable_hash({'started_at': started_at})[:12]}"


def _evidence_hash(evidence: list[ScrapedEvidence]) -> str:
    hashes = [item.content_hash for item in evidence]
    if len(hashes) == 1:
        return hashes[0]
    return stable_hash(hashes)


def _source_summary(source: PromptSource) -> dict:
    return {
        "id": source.id,
        "name": source.name,
        "adapter": source.adapter,
        "url": source.url,
        "category": source.category,
        "tags": source.tags,
        "enabled": source.enabled,
        "max_pages": source.max_pages,
        "refresh_days": source.refresh_days,
        "priority": source.priority,
        "crawl_mode": source.crawl_mode,
    }


def _preserve_created_at(entry: LibraryEntry, existing: dict[str, LibraryEntry]) -> LibraryEntry:
    previous = existing.get(entry.id)
    if not previous:
        return entry
    return entry.model_copy(update={"created_at": previous.created_at})


def refresh_prompt_library(
    dry_run: bool = True,
    limit_sources: int | None = None,
    source_id: str | None = None,
) -> RefreshRun:
    started_at = utc_now()
    run = RefreshRun(id=_run_id(started_at), started_at=started_at, dry_run=dry_run)
    sources = load_sources(enabled_only=True, source_id=source_id)
    if limit_sources is not None:
        sources = sources[: max(0, limit_sources)]

    run.source_ids = [source.id for source in sources]
    run.sources_considered = len(sources)

    state = store.load_state()
    source_state = state.setdefault("sources", {})
    original_entries = {entry.id: entry for entry in store.all_entries()}
    next_entries = dict(original_entries)
    changed_sources: set[str] = set()

    for source in sources:
        run.pages_attempted += source.max_pages
        try:
            adapter_result = collect_source_evidence(source)
        except Exception as exc:
            run.errors.append(f"{source.id}: adapter failed: {exc}")
            continue

        if adapter_result.errors:
            run.errors.extend(f"{source.id}: {error}" for error in adapter_result.errors)
        if adapter_result.skipped or not adapter_result.evidence:
            run.sources_skipped += 1
            if adapter_result.reason:
                run.errors.append(f"{source.id}: {adapter_result.reason}")
            continue

        run.pages_succeeded += len(adapter_result.evidence)
        content_hash = _evidence_hash(adapter_result.evidence)
        previous_state = source_state.get(source.id, {})
        previous_entry_ids = list(previous_state.get("entry_ids", []))
        if previous_state.get("content_hash") == content_hash and previous_entry_ids:
            run.sources_skipped += 1
            run.entries_skipped += len(previous_entry_ids)
            continue

        generation = generate_entries_from_evidence(adapter_result.evidence)
        if generation.errors:
            run.errors.extend(f"{source.id}: {error}" for error in generation.errors)
        if not generation.entries:
            run.sources_skipped += 1
            continue

        for previous_entry_id in previous_entry_ids:
            next_entries.pop(previous_entry_id, None)

        refreshed_entry_ids: list[str] = []
        for generated_entry in generation.entries:
            entry = _preserve_created_at(generated_entry, original_entries)
            if entry.id in original_entries:
                if original_entries[entry.id].content_hash != entry.content_hash:
                    run.entries_updated += 1
                else:
                    run.entries_skipped += 1
            else:
                run.entries_created += 1
            next_entries[entry.id] = entry
            refreshed_entry_ids.append(entry.id)

        run.sources_refreshed += 1
        changed_sources.add(source.id)
        source_state[source.id] = {
            "content_hash": content_hash,
            "entry_ids": refreshed_entry_ids,
            "last_refreshed_at": utc_now(),
            "evidence_count": len(adapter_result.evidence),
        }

        if not dry_run:
            store.save_evidence(
                source.id,
                [item.model_dump(mode="json") for item in adapter_result.evidence],
            )

    run.finished_at = utc_now()
    run_data = run.model_dump(mode="json")

    if not dry_run:
        if changed_sources:
            store.write_library(
                list(next_entries.values()),
                sources=[_source_summary(source) for source in load_sources(enabled_only=False)],
                last_run_id=run.id,
            )
        store.save_state(state)
        store.append_run(run_data)

    return run
