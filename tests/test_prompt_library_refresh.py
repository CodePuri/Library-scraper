from core.prompt_library import refresh
from core.prompt_library.schema import AdapterResult, LibraryEntry, PromptSource, ScrapedEvidence


def _source(source_id="source-1"):
    return PromptSource(
        id=source_id,
        name="Source One",
        adapter="web_crawlee",
        url="https://example.com",
        category="prompt_library",
        tags=["prompt"],
        refresh_days=0,
    )


def _evidence(source_id="source-1", content_hash="hash-1"):
    return ScrapedEvidence(
        source_id=source_id,
        source_name="Source One",
        source_url="https://example.com",
        page_url="https://example.com",
        title="Source One",
        description="desc",
        headings=["Heading"],
        snippets=["Prompt: Create a useful UI component."],
        prompt_blocks=[],
        code_blocks=[],
        images=[],
        metadata={},
        content_hash=content_hash,
        fetched_at="2026-05-11T00:00:00+00:00",
    )


def _entry(source_id="source-1"):
    return LibraryEntry(
        id="entry-1",
        title="Generated Prompt",
        category="prompt_library",
        source_ids=[source_id],
        source_urls=["https://example.com"],
        prompt="Create a useful UI component.",
        target_ai="chatgpt",
        use_case="ui_generation",
        tags=["ui"],
        visual_references=[],
        image_prompt="UI component screenshot",
        negative_image_prompt="low quality",
        freshness_score=0.8,
        content_hash="entry-hash",
        created_at="2026-05-11T00:00:00+00:00",
        updated_at="2026-05-11T00:00:00+00:00",
    )


def test_refresh_dry_run_does_not_write(monkeypatch, tmp_path):
    monkeypatch.setenv("PROMPT_LIBRARY_STORAGE_PATH", str(tmp_path))
    monkeypatch.setattr(refresh, "load_sources", lambda enabled_only=True, source_id=None: [_source()])
    monkeypatch.setattr(refresh, "collect_source_evidence", lambda source: AdapterResult(source_id=source.id, evidence=[_evidence()]))
    monkeypatch.setattr(refresh, "generate_entries_from_evidence", lambda evidence: type("R", (), {"entries": [_entry()], "errors": []})())

    run = refresh.refresh_prompt_library(dry_run=True)

    assert run.entries_created == 1
    assert not (tmp_path / "index.json").exists()


def test_refresh_skips_unchanged_evidence_and_preserves_previous_library(monkeypatch, tmp_path):
    monkeypatch.setenv("PROMPT_LIBRARY_STORAGE_PATH", str(tmp_path))
    from core.prompt_library import store

    store.write_library([_entry()], sources=[{"id": "source-1"}], last_run_id="previous")
    store.save_state({"sources": {"source-1": {"content_hash": "hash-1", "entry_ids": ["entry-1"]}}})
    monkeypatch.setattr(refresh, "load_sources", lambda enabled_only=True, source_id=None: [_source()])
    monkeypatch.setattr(refresh, "collect_source_evidence", lambda source: AdapterResult(source_id=source.id, evidence=[_evidence()]))
    monkeypatch.setattr(refresh, "generate_entries_from_evidence", lambda evidence: (_ for _ in ()).throw(AssertionError("should not generate")))

    run = refresh.refresh_prompt_library(dry_run=False)

    assert run.sources_skipped == 1
    assert store.get_entry("entry-1").title == "Generated Prompt"
