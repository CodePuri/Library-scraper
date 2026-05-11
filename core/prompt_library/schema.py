from typing import Any, Literal
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field, field_validator


SourceAdapter = Literal[
    "web_crawlee",
    "web_crawlee_playwright",
    "sitemap",
    "rss",
    "json_api",
    "reddit_api",
    "manual_seed",
]
SourceCategory = Literal[
    "component_library",
    "motion_library",
    "block_library",
    "ai_ui_builder",
    "prompt_library",
]


class ExtractionHints(BaseModel):
    model_config = ConfigDict(extra="forbid")

    include_patterns: list[str] = Field(default_factory=list)
    exclude_patterns: list[str] = Field(default_factory=list)
    keywords: list[str] = Field(default_factory=list)


class PromptSource(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    name: str
    adapter: SourceAdapter
    url: str
    category: SourceCategory
    tags: list[str]
    enabled: bool = True
    max_pages: int = 4
    refresh_days: int = 7
    priority: int = 100
    crawl_mode: Literal["static", "playwright"] = "static"
    respect_robots: bool = True
    crawl_delay_seconds: float = 1.0
    extraction_hints: ExtractionHints = Field(default_factory=ExtractionHints)
    params: dict[str, Any] = Field(default_factory=dict)
    notes: str = ""

    @field_validator("id")
    @classmethod
    def valid_id(cls, value: str) -> str:
        if not value or not all(ch.islower() or ch.isdigit() or ch == "-" for ch in value):
            raise ValueError("source id must be lowercase kebab-case")
        return value

    @field_validator("url")
    @classmethod
    def valid_http_url(cls, value: str) -> str:
        parsed = urlparse(value)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError("url must be an http(s) URL")
        return value

    @field_validator("tags")
    @classmethod
    def tags_required(cls, value: list[str]) -> list[str]:
        tags = [tag.strip().lower() for tag in value if tag.strip()]
        if not tags:
            raise ValueError("at least one tag is required")
        return tags


class ImageReference(BaseModel):
    model_config = ConfigDict(extra="forbid")

    url: str
    alt: str = ""
    source_page_url: str
    kind: Literal["og_image", "inline_image", "icon", "screenshot_candidate"] = "inline_image"


class ScrapedEvidence(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_id: str
    source_name: str
    source_url: str
    page_url: str
    title: str = ""
    description: str = ""
    headings: list[str] = Field(default_factory=list)
    snippets: list[str] = Field(default_factory=list)
    prompt_blocks: list[str] = Field(default_factory=list)
    code_blocks: list[str] = Field(default_factory=list)
    images: list[ImageReference] = Field(default_factory=list)
    links: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)
    content_hash: str
    fetched_at: str


class AdapterResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_id: str
    evidence: list[ScrapedEvidence] = Field(default_factory=list)
    skipped: bool = False
    reason: str = ""
    errors: list[str] = Field(default_factory=list)


class LibraryEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    title: str
    category: str
    source_ids: list[str]
    source_urls: list[str]
    prompt: str
    target_ai: str
    use_case: str
    tags: list[str]
    visual_references: list[ImageReference] = Field(default_factory=list)
    image_prompt: str
    negative_image_prompt: str
    freshness_score: float
    content_hash: str
    created_at: str
    updated_at: str


class GenerationResult(BaseModel):
    entries: list[LibraryEntry] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)


class RefreshRun(BaseModel):
    id: str
    started_at: str
    finished_at: str = ""
    dry_run: bool = False
    source_ids: list[str] = Field(default_factory=list)
    sources_considered: int = 0
    sources_refreshed: int = 0
    sources_skipped: int = 0
    pages_attempted: int = 0
    pages_succeeded: int = 0
    entries_created: int = 0
    entries_updated: int = 0
    entries_skipped: int = 0
    errors: list[str] = Field(default_factory=list)
