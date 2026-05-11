import hashlib
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def stable_hash(value: Any) -> str:
    text = repr(value).encode("utf-8")
    return hashlib.sha256(text).hexdigest()


def slugify(value: str, fallback: str = "entry") -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return slug or fallback


def compact_text(value: str, limit: int = 280) -> str:
    text = re.sub(r"\s+", " ", value or "").strip()
    if len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + "…"

