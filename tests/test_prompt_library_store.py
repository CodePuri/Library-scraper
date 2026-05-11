from core.prompt_library import store
from core.prompt_library.schema import LibraryEntry


def _entry(entry_id="entry-1"):
    return LibraryEntry(
        id=entry_id,
        title="Hero Prompt",
        category="prompt_library",
        source_ids=["source-1"],
        source_urls=["https://example.com"],
        prompt="Create a SaaS hero section.",
        target_ai="v0",
        use_case="landing_page",
        tags=["hero"],
        visual_references=[],
        image_prompt="Clean SaaS dashboard hero screenshot",
        negative_image_prompt="blurry, illegible text",
        freshness_score=0.9,
        content_hash="abc123",
        created_at="2026-05-11T00:00:00+00:00",
        updated_at="2026-05-11T00:00:00+00:00",
    )


def test_partitioned_storage_round_trips_entries(monkeypatch, tmp_path):
    monkeypatch.setenv("PROMPT_LIBRARY_STORAGE_PATH", str(tmp_path))

    store.write_library([_entry()], sources=[{"id": "source-1"}], last_run_id="run-1")

    assert (tmp_path / "index.json").exists()
    assert (tmp_path / "entries" / "entry-1.json").exists()
    assert store.get_entry("entry-1").title == "Hero Prompt"
    assert store.search_entries(q="hero")[0].id == "entry-1"


def test_run_and_state_files_are_persisted(monkeypatch, tmp_path):
    monkeypatch.setenv("PROMPT_LIBRARY_STORAGE_PATH", str(tmp_path))

    store.append_run({"id": "run-1", "entries_created": 1})
    state = store.load_state()
    state["sources"] = {"source-1": {"content_hash": "abc"}}
    store.save_state(state)

    assert store.latest_run()["id"] == "run-1"
    assert store.load_state()["sources"]["source-1"]["content_hash"] == "abc"
