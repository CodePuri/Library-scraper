import base64
import asyncio
import json
import logging
import os
import threading
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser
import xml.etree.ElementTree as ET
from datetime import timedelta
from collections import deque
from typing import Callable

from .extractor import extract_evidence_from_html
from .schema import AdapterResult, ImageReference, PromptSource, ScrapedEvidence
from .utils import compact_text, stable_hash, utc_now


class RateLimited(Exception):
    pass


def _quiet_crawlee_logging() -> None:
    for logger_name in ("crawlee", "impit"):
        logging.getLogger(logger_name).setLevel(logging.CRITICAL)


async def _run_crawler_quietly(crawler, start_urls: list[str]) -> None:
    previous_disable_level = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    try:
        await crawler.run(start_urls)
    finally:
        logging.disable(previous_disable_level)


def collect_source_evidence(source: PromptSource) -> AdapterResult:
    if source.adapter == "web_crawlee":
        return collect_web_crawlee_source(source)
    if source.adapter == "web_crawlee_playwright":
        return collect_web_crawlee_playwright_source(source)
    if source.adapter == "rss":
        return collect_rss_source(source)
    if source.adapter == "sitemap":
        return collect_sitemap_source(source)
    if source.adapter == "json_api":
        return collect_json_api_source(source)
    if source.adapter == "reddit_api":
        return collect_reddit_api_source(source)
    if source.adapter == "manual_seed":
        return collect_manual_seed_source(source)
    return AdapterResult(source_id=source.id, skipped=True, reason=f"Unsupported adapter: {source.adapter}")


def _run_async(coro):
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)

    if not loop.is_running():
        return loop.run_until_complete(coro)

    result = {}

    def runner() -> None:
        try:
            result["value"] = asyncio.run(coro)
        except Exception as exc:  # pragma: no cover - exercised by caller error handling.
            result["error"] = exc

    thread = threading.Thread(target=runner, daemon=True)
    thread.start()
    thread.join()
    if "error" in result:
        raise result["error"]
    return result.get("value")


def _robots_allowed(url: str) -> bool:
    parsed = urllib.parse.urlparse(url)
    robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
    parser = urllib.robotparser.RobotFileParser()
    parser.set_url(robots_url)
    try:
        parser.read()
    except Exception:
        return True
    return parser.can_fetch("VelocityPromptLibraryBot", url)


def _same_domain(url: str, root_url: str) -> bool:
    return urllib.parse.urlparse(url).netloc == urllib.parse.urlparse(root_url).netloc


def _crawler_rate_settings(source: PromptSource):
    from crawlee import ConcurrencySettings

    delay = max(float(source.crawl_delay_seconds or 0), 0)
    max_tasks_per_minute = 60 / delay if delay else float("inf")
    return ConcurrencySettings(
        min_concurrency=1,
        desired_concurrency=1,
        max_concurrency=1,
        max_tasks_per_minute=max_tasks_per_minute,
    )


def _collect_with_injected_fetcher(
    source: PromptSource,
    fetch_html: Callable[[str], str],
) -> AdapterResult:
    queue = deque([source.url])
    seen: set[str] = set()
    evidence: list[ScrapedEvidence] = []
    errors: list[str] = []

    while queue and len(evidence) < source.max_pages:
        url = queue.popleft()
        if url in seen or not _same_domain(url, source.url):
            continue
        seen.add(url)
        try:
            html = fetch_html(url)
            item = extract_evidence_from_html(source, html, url)
            evidence.append(item)
            for link in item.links:
                if len(seen) + len(queue) >= source.max_pages:
                    break
                if _same_domain(link, source.url) and link not in seen:
                    queue.append(link)
        except Exception as exc:
            errors.append(f"{url}: {exc}")

    return AdapterResult(
        source_id=source.id,
        evidence=evidence,
        skipped=not evidence,
        reason="No pages collected" if not evidence else "",
        errors=errors,
    )


async def _collect_web_crawlee_source_async(source: PromptSource) -> AdapterResult:
    _quiet_crawlee_logging()
    if source.respect_robots and not _robots_allowed(source.url):
        return AdapterResult(source_id=source.id, skipped=True, reason=f"robots.txt disallows {source.url}")

    from crawlee.crawlers import BeautifulSoupCrawler, BeautifulSoupCrawlingContext

    evidence: list[ScrapedEvidence] = []
    errors: list[str] = []
    crawler = BeautifulSoupCrawler(
        parser="html.parser",
        max_requests_per_crawl=source.max_pages,
        max_request_retries=1,
        respect_robots_txt_file=source.respect_robots,
        concurrency_settings=_crawler_rate_settings(source),
        request_handler_timeout=timedelta(seconds=45),
        configure_logging=False,
    )

    @crawler.router.default_handler
    async def request_handler(context: BeautifulSoupCrawlingContext) -> None:
        url = str(context.request.loaded_url or context.request.url)
        try:
            item = extract_evidence_from_html(source, str(context.soup), url)
            evidence.append(item)
            remaining = max(0, source.max_pages - len(evidence))
            if remaining:
                await context.enqueue_links(strategy="same-hostname", limit=remaining)
            if source.crawl_delay_seconds:
                await asyncio.sleep(source.crawl_delay_seconds)
        except Exception as exc:
            errors.append(f"{url}: {exc}")

    try:
        await _run_crawler_quietly(crawler, [source.url])
    except Exception as exc:
        errors.append(str(exc))

    return AdapterResult(
        source_id=source.id,
        evidence=evidence,
        skipped=not evidence,
        reason="No pages collected" if not evidence else "",
        errors=errors,
    )


def collect_web_crawlee_source(
    source: PromptSource,
    fetch_html: Callable[[str], str] | None = None,
) -> AdapterResult:
    if fetch_html is not None:
        return _collect_with_injected_fetcher(source, fetch_html)
    return _run_async(_collect_web_crawlee_source_async(source))


async def _collect_web_crawlee_playwright_source_async(source: PromptSource) -> AdapterResult:
    _quiet_crawlee_logging()
    if source.crawl_mode != "playwright":
        return await _collect_web_crawlee_source_async(source)
    if source.respect_robots and not _robots_allowed(source.url):
        return AdapterResult(source_id=source.id, skipped=True, reason=f"robots.txt disallows {source.url}")

    try:
        from crawlee.crawlers import PlaywrightCrawler, PlaywrightCrawlingContext
    except Exception as exc:
        return AdapterResult(
            source_id=source.id,
            skipped=True,
            reason="Crawlee Playwright extra is not installed",
            errors=[str(exc)],
        )

    evidence: list[ScrapedEvidence] = []
    errors: list[str] = []
    crawler = PlaywrightCrawler(
        max_requests_per_crawl=source.max_pages,
        max_request_retries=1,
        respect_robots_txt_file=source.respect_robots,
        concurrency_settings=_crawler_rate_settings(source),
        request_handler_timeout=timedelta(seconds=60),
        configure_logging=False,
    )

    @crawler.router.default_handler
    async def request_handler(context: PlaywrightCrawlingContext) -> None:
        url = str(context.request.loaded_url or context.request.url)
        try:
            html = await context.page.content()
            item = extract_evidence_from_html(source, html, url)
            evidence.append(item)
            remaining = max(0, source.max_pages - len(evidence))
            if remaining:
                await context.enqueue_links(strategy="same-hostname", limit=remaining)
            if source.crawl_delay_seconds:
                await asyncio.sleep(source.crawl_delay_seconds)
        except Exception as exc:
            errors.append(f"{url}: {exc}")

    try:
        await _run_crawler_quietly(crawler, [source.url])
    except Exception as exc:
        errors.append(str(exc))

    return AdapterResult(
        source_id=source.id,
        evidence=evidence,
        skipped=not evidence,
        reason="No pages collected" if not evidence else "",
        errors=errors,
    )


def collect_web_crawlee_playwright_source(source: PromptSource) -> AdapterResult:
    return _run_async(_collect_web_crawlee_playwright_source_async(source))


def _fetch_text(url: str) -> str:
    request = urllib.request.Request(url, headers={"User-Agent": "VelocityPromptLibraryBot/1.0"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read().decode("utf-8", errors="replace")


def collect_rss_source(
    source: PromptSource,
    fetch_text: Callable[[str], str] | None = None,
) -> AdapterResult:
    fetcher = fetch_text or _fetch_text
    try:
        xml_text = fetcher(source.url)
        root = ET.fromstring(xml_text)
    except Exception as exc:
        return AdapterResult(source_id=source.id, skipped=True, reason=str(exc), errors=[str(exc)])

    evidence: list[ScrapedEvidence] = []
    for item in root.findall(".//item")[: source.max_pages]:
        title = compact_text(item.findtext("title", ""))
        link = compact_text(item.findtext("link", source.url), 500) or source.url
        description = compact_text(item.findtext("description", ""))
        evidence.append(
            ScrapedEvidence(
                source_id=source.id,
                source_name=source.name,
                source_url=source.url,
                page_url=link,
                title=title,
                description=description,
                headings=[title] if title else [],
                snippets=[description] if description else [],
                prompt_blocks=[description] if "prompt" in description.lower() else [],
                code_blocks=[],
                images=[],
                links=[],
                metadata={"adapter": "rss", "category": source.category, "tags": source.tags},
                content_hash=stable_hash({"source_id": source.id, "title": title, "link": link, "description": description}),
                fetched_at=utc_now(),
            )
        )

    return AdapterResult(source_id=source.id, evidence=evidence, skipped=not evidence, reason="" if evidence else "No feed items")


def collect_sitemap_source(source: PromptSource, fetch_text: Callable[[str], str] | None = None) -> AdapterResult:
    fetcher = fetch_text or _fetch_text
    try:
        root = ET.fromstring(fetcher(source.url))
    except Exception as exc:
        return AdapterResult(source_id=source.id, skipped=True, reason=str(exc), errors=[str(exc)])
    urls = [node.text.strip() for node in root.findall(".//{*}loc") if node.text and node.text.strip()]
    if not urls:
        return AdapterResult(source_id=source.id, skipped=True, reason="No sitemap URLs")
    evidence: list[ScrapedEvidence] = []
    for url in urls[: source.max_pages]:
        pseudo = PromptSource(
            **{**source.model_dump(), "url": url, "adapter": "web_crawlee", "max_pages": 1}
        )
        result = collect_web_crawlee_source(pseudo)
        evidence.extend(result.evidence)
    return AdapterResult(source_id=source.id, evidence=evidence, skipped=not evidence, reason="" if evidence else "No sitemap pages")


def collect_json_api_source(source: PromptSource, fetch_text: Callable[[str], str] | None = None) -> AdapterResult:
    fetcher = fetch_text or _fetch_text
    try:
        data = json.loads(fetcher(source.url))
    except Exception as exc:
        return AdapterResult(source_id=source.id, skipped=True, reason=str(exc), errors=[str(exc)])

    raw_items = data.get("items") if isinstance(data, dict) else data
    if not isinstance(raw_items, list):
        return AdapterResult(source_id=source.id, skipped=True, reason="JSON payload has no items list")

    evidence: list[ScrapedEvidence] = []
    for item in raw_items[: source.max_pages]:
        if not isinstance(item, dict):
            continue
        title = compact_text(str(item.get("title", "")))
        page_url = str(item.get("url") or item.get("link") or source.url)
        description = compact_text(str(item.get("description") or item.get("summary") or ""))
        image_url = item.get("image") or item.get("image_url")
        images = []
        if image_url:
            images.append(ImageReference(url=str(image_url), alt=title, source_page_url=page_url))
        evidence.append(
            ScrapedEvidence(
                source_id=source.id,
                source_name=source.name,
                source_url=source.url,
                page_url=page_url,
                title=title,
                description=description,
                headings=[title] if title else [],
                snippets=[description] if description else [],
                prompt_blocks=[description] if "prompt" in description.lower() else [],
                code_blocks=[],
                images=images,
                links=[],
                metadata={"adapter": "json_api", "raw_keys": sorted(item.keys())},
                content_hash=stable_hash({"source_id": source.id, "item": item}),
                fetched_at=utc_now(),
            )
        )
    return AdapterResult(source_id=source.id, evidence=evidence, skipped=not evidence, reason="" if evidence else "No JSON items")


def collect_manual_seed_source(source: PromptSource) -> AdapterResult:
    items = source.params.get("items", [])
    evidence: list[ScrapedEvidence] = []
    for item in items[: source.max_pages]:
        title = compact_text(str(item.get("title", source.name)))
        page_url = str(item.get("url", source.url))
        text = compact_text(str(item.get("text", item.get("description", ""))))
        evidence.append(
            ScrapedEvidence(
                source_id=source.id,
                source_name=source.name,
                source_url=source.url,
                page_url=page_url,
                title=title,
                description=text,
                headings=[title],
                snippets=[text] if text else [],
                prompt_blocks=[text] if "prompt" in text.lower() else [],
                code_blocks=[],
                images=[],
                links=[],
                metadata={"adapter": "manual_seed"},
                content_hash=stable_hash({"source_id": source.id, "item": item}),
                fetched_at=utc_now(),
            )
        )
    return AdapterResult(source_id=source.id, evidence=evidence, skipped=not evidence, reason="" if evidence else "No manual seed items")


def _reddit_subreddit(source: PromptSource) -> str:
    if source.params.get("subreddit"):
        return str(source.params["subreddit"]).strip("/")
    path = urllib.parse.urlparse(source.url).path.strip("/").split("/")
    if len(path) >= 2 and path[0].lower() == "r":
        return path[1]
    return "PromptEngineering"


def _fetch_reddit_token() -> str:
    client_id = os.getenv("REDDIT_CLIENT_ID", "")
    client_secret = os.getenv("REDDIT_CLIENT_SECRET", "")
    user_agent = os.getenv("REDDIT_USER_AGENT", "VelocityPromptLibraryBot/1.0")
    auth = base64.b64encode(f"{client_id}:{client_secret}".encode()).decode()
    request = urllib.request.Request(
        "https://www.reddit.com/api/v1/access_token",
        data=urllib.parse.urlencode({"grant_type": "client_credentials"}).encode(),
        headers={"Authorization": f"Basic {auth}", "User-Agent": user_agent},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))["access_token"]


def _request_reddit_json(url: str, token: str, user_agent: str) -> dict:
    request = urllib.request.Request(
        url,
        headers={"Authorization": f"Bearer {token}", "User-Agent": user_agent},
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code == 429:
            raise RateLimited("reddit 429 rate limit") from exc
        raise


def collect_reddit_api_source(
    source: PromptSource,
    token_fetcher: Callable[[], str] | None = None,
    request_json: Callable[[str, str, str], dict] | None = None,
) -> AdapterResult:
    client_id = os.getenv("REDDIT_CLIENT_ID")
    client_secret = os.getenv("REDDIT_CLIENT_SECRET")
    user_agent = os.getenv("REDDIT_USER_AGENT")
    if not (client_id and client_secret and user_agent):
        return AdapterResult(source_id=source.id, skipped=True, reason="Reddit API credentials are not configured")

    token_getter = token_fetcher or _fetch_reddit_token
    requester = request_json or _request_reddit_json
    subreddit = _reddit_subreddit(source)
    limit = max(1, min(int(source.params.get("limit", source.max_pages)), 100))
    query = str(source.params.get("query", "prompt library UI prompt"))
    sort = str(source.params.get("sort", "relevance"))
    params = urllib.parse.urlencode({"q": query, "restrict_sr": "1", "sort": sort, "limit": limit})
    url = f"https://oauth.reddit.com/r/{subreddit}/search?{params}"

    try:
        token = token_getter()
        data = requester(url, token, user_agent)
    except RateLimited as exc:
        return AdapterResult(source_id=source.id, skipped=True, reason=str(exc), errors=[str(exc)])
    except Exception as exc:
        return AdapterResult(source_id=source.id, skipped=True, reason=str(exc), errors=[str(exc)])

    children = data.get("data", {}).get("children", [])
    evidence: list[ScrapedEvidence] = []
    for child in children[:limit]:
        post = child.get("data", {})
        title = compact_text(post.get("title", ""))
        selftext = compact_text(post.get("selftext", ""), 500)
        permalink = post.get("permalink") or ""
        page_url = urllib.parse.urljoin("https://www.reddit.com", permalink) if permalink else source.url
        evidence.append(
            ScrapedEvidence(
                source_id=source.id,
                source_name=source.name,
                source_url=source.url,
                page_url=page_url,
                title=title,
                description=selftext,
                headings=[title] if title else [],
                snippets=[selftext] if selftext else [],
                prompt_blocks=[selftext] if "prompt" in selftext.lower() else [],
                code_blocks=[],
                images=[],
                links=[],
                metadata={
                    "adapter": "reddit_api",
                    "subreddit": subreddit,
                    "score": post.get("score"),
                    "created_utc": post.get("created_utc"),
                    "attribution": f"reddit/r/{subreddit}",
                    "usage_note": "Do not use Reddit data to train or fine-tune models.",
                },
                content_hash=stable_hash({"source_id": source.id, "id": post.get("id"), "title": title, "text": selftext}),
                fetched_at=utc_now(),
            )
        )
    return AdapterResult(source_id=source.id, evidence=evidence, skipped=not evidence, reason="" if evidence else "No Reddit posts")
