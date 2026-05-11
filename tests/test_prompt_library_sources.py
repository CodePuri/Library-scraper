from core.prompt_library.source_loader import load_sources, validate_source_packs


def test_default_source_registry_is_valid_and_plug_in_ready():
    sources = load_sources()
    assert len(sources) >= 37
    assert len({source.id for source in sources}) == len(sources)
    assert {
        "web_crawlee",
        "web_crawlee_playwright",
        "reddit_api",
        "rss",
        "sitemap",
        "json_api",
        "manual_seed",
    }.issuperset(
        {source.adapter for source in sources}
    )
    assert all(source.tags for source in sources)


def test_enabled_only_filters_disabled_sources(tmp_path):
    pack = tmp_path / "custom.json"
    pack.write_text(
        """
        {
          "sources": [
            {
              "id": "enabled-source",
              "name": "Enabled Source",
              "adapter": "web_crawlee",
              "url": "https://example.com",
              "category": "prompt_library",
              "tags": ["prompt"],
              "enabled": true
            },
            {
              "id": "disabled-source",
              "name": "Disabled Source",
              "adapter": "web_crawlee",
              "url": "https://example.org",
              "category": "prompt_library",
              "tags": ["prompt"],
              "enabled": false
            }
          ]
        }
        """,
        encoding="utf-8",
    )

    sources = load_sources(sources_dir=tmp_path, enabled_only=True)
    assert [source.id for source in sources] == ["enabled-source"]
    assert validate_source_packs(sources_dir=tmp_path)["source_count"] == 2
