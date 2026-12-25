"""Disk cache for API responses, keyed by a hash of the request."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any


def request_hash(product: str, request: dict[str, Any], take: int = 0) -> str:
    """Hash a request. `take` separates deliberate repeats of the same request."""
    blob = json.dumps(
        {"product": product, "request": request, "take": take},
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def write_atomic(path: Path, data: bytes) -> None:
    """Write through a temporary file, so a crash never leaves half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_bytes(data)
    os.replace(temporary, path)


class ResponseCache:
    def __init__(self, data_dir: Path) -> None:
        self.json_dir = data_dir / "cache"
        self.audio_dir = data_dir / "audio"

    def _json_path(self, product: str, key: str) -> Path:
        return self.json_dir / product / f"{key}.json"

    def audio_path(self, key: str) -> Path:
        return self.audio_dir / f"{key}.wav"

    def get(self, product: str, key: str, needs_audio: bool = False) -> dict[str, Any] | None:
        path = self._json_path(product, key)
        if not path.exists() or (needs_audio and not self.audio_path(key).exists()):
            return None
        return json.loads(path.read_text(encoding="utf-8"))

    def put(
        self, product: str, key: str, entry: dict[str, Any], audio: bytes | None = None
    ) -> None:
        # Audio goes first: an entry must never point at audio that is missing.
        if audio is not None:
            write_atomic(self.audio_path(key), audio)
        blob = json.dumps(entry, ensure_ascii=False, indent=1)
        write_atomic(self._json_path(product, key), blob.encode("utf-8"))
