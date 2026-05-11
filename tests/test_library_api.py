from fastapi.testclient import TestClient


def test_library_api_filters_and_requires_secret(monkeypatch, tmp_path):
    monkeypatch.setenv("GROQ_API_KEY", "test")
    monkeypatch.setenv("PROMPT_LIBRARY_STORAGE_PATH", str(tmp_path))
    monkeypatch.setenv("API_SECRET", "secret")

    from core.prompt_library.schema import LibraryEntry
    from core.prompt_library import store
    from main import app

    store.write_library(
        [
            LibraryEntry(
                id="entry-1",
                title="Hero Prompt",
                category="prompt_library",
                source_ids=["source-1"],
                source_urls=["https://example.com"],
                prompt="Create a hero section.",
                target_ai="v0",
                use_case="landing_page",
                tags=["hero"],
                visual_references=[],
                image_prompt="hero screenshot",
                negative_image_prompt="blurry",
                freshness_score=0.9,
                content_hash="hash",
                created_at="2026-05-11T00:00:00+00:00",
                updated_at="2026-05-11T00:00:00+00:00",
            )
        ],
        sources=[{"id": "source-1", "name": "Source One"}],
        last_run_id="run-1",
    )

    client = TestClient(app)
    assert client.get("/library", params={"q": "hero"}).json()["entries"][0]["id"] == "entry-1"
    assert client.get("/library/entry-1").json()["title"] == "Hero Prompt"
    assert client.post("/library/refresh", json={"dry_run": True}).status_code == 401
