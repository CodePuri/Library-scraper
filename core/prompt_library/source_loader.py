import json
from pathlib import Path

from .schema import PromptSource


DEFAULT_SOURCES_DIR = Path(__file__).parent / "sources"


def _source_files(sources_dir: Path) -> list[Path]:
    return sorted(path for path in sources_dir.glob("*.json") if path.is_file())


def load_sources(
    sources_dir: str | Path | None = None,
    enabled_only: bool = False,
    source_id: str | None = None,
) -> list[PromptSource]:
    root = Path(sources_dir) if sources_dir is not None else DEFAULT_SOURCES_DIR
    sources: list[PromptSource] = []
    seen: set[str] = set()

    for path in _source_files(root):
        data = json.loads(path.read_text(encoding="utf-8"))
        raw_sources = data.get("sources", data if isinstance(data, list) else [])
        for item in raw_sources:
            source = PromptSource.model_validate(item)
            if source.id in seen:
                raise ValueError(f"duplicate prompt library source id: {source.id}")
            seen.add(source.id)
            if enabled_only and not source.enabled:
                continue
            if source_id and source.id != source_id:
                continue
            sources.append(source)

    sources.sort(key=lambda item: (item.priority, item.id))
    return sources


def validate_source_packs(sources_dir: str | Path | None = None) -> dict:
    sources = load_sources(sources_dir=sources_dir)
    return {
        "source_count": len(sources),
        "enabled_count": sum(1 for source in sources if source.enabled),
        "adapters": sorted({source.adapter for source in sources}),
        "categories": sorted({source.category for source in sources}),
    }

