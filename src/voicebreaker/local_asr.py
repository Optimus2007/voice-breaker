"""Local Whisper: the second opinion, independent of Sarvam's own ASR."""

from __future__ import annotations

import hashlib

from .audio import samples
from .cache import ResponseCache, request_hash

WHISPER_REPO = "mlx-community/whisper-large-v3-turbo-q4"
WHISPER_RATE = 16000


class WhisperAsr:
    """Runs on Apple silicon through MLX. Transcripts are cached like API responses."""

    def __init__(self, cache: ResponseCache, repo: str = WHISPER_REPO) -> None:
        self.cache = cache
        self.repo = repo

    def transcribe(self, audio: bytes, language: str) -> str:
        request = {
            "repo": self.repo,
            "language": language,
            "audio_sha256": hashlib.sha256(audio).hexdigest(),
        }
        key = request_hash("whisper", request)
        entry = self.cache.get("whisper", key)
        if entry is None:
            entry = {"text": self._run(audio, language)}
            self.cache.put("whisper", key, entry)
        return entry["text"]

    def _run(self, audio: bytes, language: str) -> str:
        try:
            import mlx_whisper
        except ImportError as error:
            raise RuntimeError("The local Whisper check needs a Mac with Apple silicon.") from error
        signal, rate = samples(audio)
        if rate != WHISPER_RATE:
            raise ValueError(f"expected {WHISPER_RATE} Hz audio, got {rate}")
        # A fixed temperature and no carried-over context keep the output repeatable.
        result = mlx_whisper.transcribe(
            signal,
            path_or_hf_repo=self.repo,
            language=language,
            temperature=0.0,
            condition_on_previous_text=False,
        )
        return str(result["text"]).strip()
