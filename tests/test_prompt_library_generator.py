from core.prompt_library.generator import generate_entries_from_evidence
from core.prompt_library.schema import ScrapedEvidence


def _evidence():
    return ScrapedEvidence(
        source_id="source-1",
        source_name="Source One",
        source_url="https://example.com",
        page_url="https://example.com/page",
        title="Hero Components",
        description="Prompt evidence",
        headings=["Hero Components"],
        snippets=["Build a compact SaaS hero with product screenshot and CTA"],
        prompt_blocks=[],
        code_blocks=[],
        images=[],
        metadata={},
        content_hash="hash-1",
        fetched_at="2026-05-11T00:00:00+00:00",
    )


def test_generator_validates_mocked_llm_output_and_adds_stable_ids():
    def complete(system_prompt, user_message):
        return """
        {
          "entries": [
            {
              "title": "SaaS Hero Prompt",
              "category": "prompt_library",
              "source_ids": ["source-1"],
              "source_urls": ["https://example.com/page"],
              "prompt": "Create a compact SaaS hero section with a product screenshot.",
              "target_ai": "v0",
              "use_case": "landing_page",
              "tags": ["hero", "saas"],
              "visual_references": [],
              "image_prompt": "Clean SaaS product hero screenshot",
              "negative_image_prompt": "blurry, distorted typography",
              "freshness_score": 0.9
            }
          ]
        }
        """

    result = generate_entries_from_evidence([_evidence()], complete_func=complete)

    assert result.errors == []
    assert result.entries[0].id.startswith("saas-hero-prompt-")
    assert result.entries[0].content_hash


def test_generator_rejects_source_free_hallucinated_entries():
    def complete(system_prompt, user_message):
        return """
        {
          "entries": [
            {
              "title": "Unsourced Prompt",
              "category": "prompt_library",
              "source_ids": ["missing-source"],
              "source_urls": [],
              "prompt": "Invented prompt",
              "target_ai": "chatgpt",
              "use_case": "unknown",
              "tags": ["bad"],
              "visual_references": [],
              "image_prompt": "image",
              "negative_image_prompt": "bad",
              "freshness_score": 0.5
            }
          ]
        }
        """

    result = generate_entries_from_evidence([_evidence()], complete_func=complete)

    assert result.entries == []
    assert any("unknown source" in error.lower() for error in result.errors)
