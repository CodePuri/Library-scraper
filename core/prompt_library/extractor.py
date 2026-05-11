from html.parser import HTMLParser
from urllib.parse import urljoin

from .schema import ImageReference, PromptSource, ScrapedEvidence
from .utils import compact_text, stable_hash, utc_now


CAPTURE_TAGS = {"title", "h1", "h2", "h3", "p", "li", "code", "pre"}
PROMPT_MARKERS = ("prompt:", "create ", "build ", "generate ", "design ", "write ")


class _PromptLibraryHTMLParser(HTMLParser):
    def __init__(self, page_url: str):
        super().__init__(convert_charrefs=True)
        self.page_url = page_url
        self.title = ""
        self.description = ""
        self.canonical_url = ""
        self.og_image = ""
        self.images: list[ImageReference] = []
        self.links: list[str] = []
        self.headings: list[str] = []
        self.snippets: list[str] = []
        self.code_blocks: list[str] = []
        self.prompt_blocks: list[str] = []
        self._captures: list[tuple[str, list[str]]] = []

    def handle_starttag(self, tag: str, attrs):
        attrs_dict = {key.lower(): value or "" for key, value in attrs}
        tag = tag.lower()
        if tag in CAPTURE_TAGS:
            self._captures.append((tag, []))
        if tag == "meta":
            key = (attrs_dict.get("name") or attrs_dict.get("property") or "").lower()
            content = compact_text(attrs_dict.get("content", ""), 500)
            if key == "description":
                self.description = content
            if key == "og:image" and content:
                self.og_image = urljoin(self.page_url, content)
        if tag == "link" and "canonical" in attrs_dict.get("rel", "").lower():
            self.canonical_url = urljoin(self.page_url, attrs_dict.get("href", ""))
        if tag == "img" and attrs_dict.get("src"):
            self.images.append(
                ImageReference(
                    url=urljoin(self.page_url, attrs_dict["src"]),
                    alt=compact_text(attrs_dict.get("alt", ""), 160),
                    source_page_url=self.page_url,
                    kind="inline_image",
                )
            )
        if tag == "a" and attrs_dict.get("href"):
            self.links.append(urljoin(self.page_url, attrs_dict["href"]))

    def handle_data(self, data: str):
        if not self._captures:
            return
        for _, parts in self._captures:
            parts.append(data)

    def handle_endtag(self, tag: str):
        tag = tag.lower()
        for i in range(len(self._captures) - 1, -1, -1):
            capture_tag, parts = self._captures[i]
            if capture_tag != tag:
                continue
            del self._captures[i]
            text = compact_text(" ".join(parts), 500)
            if not text:
                return
            if tag == "title":
                self.title = text
            elif tag in {"h1", "h2", "h3"}:
                self._add_unique(self.headings, text, 20)
            elif tag in {"code", "pre"}:
                self._add_unique(self.code_blocks, text, 20)
            else:
                self._add_unique(self.snippets, compact_text(text), 24)
                if self._looks_like_prompt(text):
                    self._add_unique(self.prompt_blocks, compact_text(text, 500), 16)
            return

    @staticmethod
    def _add_unique(items: list[str], value: str, limit: int) -> None:
        if value and value not in items and len(items) < limit:
            items.append(value)

    @staticmethod
    def _looks_like_prompt(text: str) -> bool:
        lowered = text.lower()
        return any(marker in lowered for marker in PROMPT_MARKERS)


def extract_evidence_from_html(source: PromptSource, html: str, page_url: str) -> ScrapedEvidence:
    parser = _PromptLibraryHTMLParser(page_url)
    parser.feed(html or "")

    images: list[ImageReference] = []
    if parser.og_image:
        images.append(
            ImageReference(
                url=parser.og_image,
                alt="",
                source_page_url=page_url,
                kind="og_image",
            )
        )
    seen_images = {image.url for image in images}
    for image in parser.images:
        if image.url not in seen_images:
            images.append(image)
            seen_images.add(image.url)

    links = []
    seen_links = set()
    for link in parser.links:
        if link not in seen_links:
            links.append(link)
            seen_links.add(link)

    page = parser.canonical_url or page_url
    content_hash = stable_hash(
        {
            "source_id": source.id,
            "page_url": page,
            "title": parser.title,
            "description": parser.description,
            "headings": parser.headings,
            "snippets": parser.snippets,
            "prompt_blocks": parser.prompt_blocks,
            "code_blocks": parser.code_blocks,
            "images": [image.url for image in images],
        }
    )

    return ScrapedEvidence(
        source_id=source.id,
        source_name=source.name,
        source_url=source.url,
        page_url=page,
        title=parser.title,
        description=parser.description,
        headings=parser.headings,
        snippets=parser.snippets,
        prompt_blocks=parser.prompt_blocks,
        code_blocks=parser.code_blocks,
        images=images,
        links=links,
        metadata={"adapter": source.adapter, "category": source.category, "tags": source.tags},
        content_hash=content_hash,
        fetched_at=utc_now(),
    )

