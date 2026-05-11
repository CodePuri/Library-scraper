from pathlib import Path

from core.prompt_library.adapters import RateLimited, collect_reddit_api_source, collect_rss_source, collect_web_crawlee_source
from core.prompt_library.schema import PromptSource


FIXTURES = Path(__file__).parent / "fixtures" / "prompt_library"


def test_web_crawlee_adapter_uses_injected_fetcher_and_follows_same_domain_links():
    pages = {
        "https://example.com/components": (FIXTURES / "component_page.html").read_text(encoding="utf-8"),
        "https://example.com/components/pricing": "<html><head><title>Pricing</title></head><body><h1>Pricing block</h1></body></html>",
    }
    source = PromptSource(
        id="web-fixture",
        name="Web Fixture",
        adapter="web_crawlee",
        url="https://example.com/components",
        category="component_library",
        tags=["react"],
        max_pages=2,
    )

    result = collect_web_crawlee_source(source, fetch_html=lambda url: pages[url])

    assert not result.skipped
    assert [item.page_url for item in result.evidence] == [
        "https://example.com/components",
        "https://example.com/components/pricing",
    ]


def test_rss_adapter_converts_feed_items_to_evidence():
    source = PromptSource(
        id="rss-fixture",
        name="RSS Fixture",
        adapter="rss",
        url="https://example.com/feed.xml",
        category="prompt_library",
        tags=["prompt"],
        max_pages=1,
    )

    result = collect_rss_source(
        source,
        fetch_text=lambda url: (FIXTURES / "feed.xml").read_text(encoding="utf-8"),
    )

    assert not result.skipped
    assert result.evidence[0].title == "Dashboard prompt pattern"
    assert result.evidence[0].source_id == "rss-fixture"


def test_reddit_adapter_skips_without_credentials(monkeypatch):
    monkeypatch.delenv("REDDIT_CLIENT_ID", raising=False)
    monkeypatch.delenv("REDDIT_CLIENT_SECRET", raising=False)
    monkeypatch.delenv("REDDIT_USER_AGENT", raising=False)
    source = PromptSource(
        id="reddit-prompts",
        name="Reddit Prompts",
        adapter="reddit_api",
        url="https://www.reddit.com/r/PromptEngineering",
        category="prompt_library",
        tags=["reddit"],
    )

    result = collect_reddit_api_source(source)

    assert result.skipped
    assert "credentials" in result.reason.lower()


def test_reddit_adapter_reports_rate_limit(monkeypatch):
    monkeypatch.setenv("REDDIT_CLIENT_ID", "client")
    monkeypatch.setenv("REDDIT_CLIENT_SECRET", "secret")
    monkeypatch.setenv("REDDIT_USER_AGENT", "velocity-test")
    source = PromptSource(
        id="reddit-prompts",
        name="Reddit Prompts",
        adapter="reddit_api",
        url="https://www.reddit.com/r/PromptEngineering",
        category="prompt_library",
        tags=["reddit"],
        params={"subreddit": "PromptEngineering", "query": "ui prompt"},
    )

    result = collect_reddit_api_source(
        source,
        token_fetcher=lambda: "token",
        request_json=lambda url, token, user_agent: (_ for _ in ()).throw(RateLimited("reddit 429")),
    )

    assert result.skipped
    assert "429" in result.reason
