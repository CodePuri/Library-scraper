from pathlib import Path

from core.prompt_library.extractor import extract_evidence_from_html
from core.prompt_library.schema import PromptSource


FIXTURES = Path(__file__).parent / "fixtures" / "prompt_library"


def test_extracts_page_metadata_images_and_prompt_blocks():
    source = PromptSource(
        id="fixture-source",
        name="Fixture Source",
        adapter="web_crawlee",
        url="https://example.com/components",
        category="component_library",
        tags=["react"],
    )
    evidence = extract_evidence_from_html(
        source,
        (FIXTURES / "component_page.html").read_text(encoding="utf-8"),
        "https://example.com/components",
    )

    assert evidence.title == "Acme UI Components"
    assert evidence.description == "Copy-paste React and Tailwind components for product teams."
    assert "Animated dashboard components" in evidence.headings
    assert evidence.images[0].url == "https://example.com/og/acme-ui.png"
    assert any(image.url == "https://example.com/images/hero.png" for image in evidence.images)
    assert any("npx shadcn" in block for block in evidence.code_blocks)
    assert evidence.content_hash


def test_detects_prompt_like_text_and_truncates_snippets():
    source = PromptSource(
        id="prompt-fixture",
        name="Prompt Fixture",
        adapter="web_crawlee",
        url="https://example.com/prompts",
        category="prompt_library",
        tags=["prompt"],
    )
    evidence = extract_evidence_from_html(
        source,
        (FIXTURES / "prompt_page.html").read_text(encoding="utf-8"),
        "https://example.com/prompts",
    )

    assert any(block.startswith("Prompt: Create a conversion-focused hero") for block in evidence.prompt_blocks)
    assert all(len(snippet) <= 280 for snippet in evidence.snippets)
    assert evidence.images[0].url == "https://cdn.example.com/prompt-card.jpg"
