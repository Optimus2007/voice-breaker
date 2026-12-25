"""The only place that talks to Sarvam's APIs.

Every call is cached, counted against the caps, retried when the service is
busy, and written to the ledger.
"""

from __future__ import annotations

import base64
import hashlib
import io
import json
import random
import time
import wave
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx
from sarvamai import SarvamAI
from sarvamai.core.api_error import ApiError

from .cache import ResponseCache, request_hash
from .cases import text_problems
from .config import Settings
from .ledger import LLM, PRISM, SAARAS, TTS, Ledger, Usage

RETRY_STATUSES = (429, 503, 504)
MAX_ATTEMPTS = 5
MAX_WAIT_S = 60.0
TIMEOUT_S = 90
SAARAS_MAX_SECONDS = 30.0

SAARAS_MODEL = "saaras:v4"
PRISM_MODEL = "sarvam-prism"
LLM_MODEL = "sarvam-105b"


class CallFailed(RuntimeError):
    """An API call failed for good. `status` is the HTTP code, or None."""

    def __init__(self, product: str, status: int | None, message: str) -> None:
        super().__init__(f"{product} call failed ({status or 'no response'}): {message}")
        self.product = product
        self.status = status


@dataclass(frozen=True)
class CallResult:
    payload: dict[str, Any]
    request_id: str | None
    warnings: list[str] = field(default_factory=list)
    latency_s: float = 0.0
    cached: bool = False
    audio_path: Path | None = None


def wav_seconds(audio: bytes) -> float:
    with wave.open(io.BytesIO(audio)) as clip:
        # Count real bytes: a streamed WAV header can hold a wrong length.
        frames = len(clip.readframes(clip.getnframes())) / (
            clip.getsampwidth() * clip.getnchannels()
        )
        return frames / clip.getframerate()


def join_wavs(chunks: list[bytes]) -> bytes:
    """Join WAV chunks of one response into a single file."""
    if len(chunks) == 1:
        return chunks[0]
    out = io.BytesIO()
    with wave.open(out, "wb") as joined:
        for i, chunk in enumerate(chunks):
            with wave.open(io.BytesIO(chunk)) as part:
                if i == 0:
                    joined.setparams(part.getparams())
                joined.writeframes(part.readframes(part.getnframes()))
    return out.getvalue()


def retry_wait(headers: dict[str, str] | None, attempt: int) -> float:
    """Seconds to wait: Retry-After if given, else exponential with jitter."""
    value = {k.lower(): v for k, v in (headers or {}).items()}.get("retry-after", "")
    try:
        return min(max(float(value), 0.0), MAX_WAIT_S)
    except ValueError:
        return min(2.0**attempt + random.random(), MAX_WAIT_S)


class SarvamGateway:
    def __init__(
        self,
        settings: Settings,
        ledger: Ledger | None = None,
        cache: ResponseCache | None = None,
        sdk: Any = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.settings = settings
        self.ledger = ledger or Ledger(
            settings.data_dir / "ledger.sqlite", settings.max_tts_calls, settings.max_total_calls
        )
        self.cache = cache or ResponseCache(settings.data_dir)
        self.sdk = sdk or SarvamAI(api_subscription_key=settings.api_key, timeout=TIMEOUT_S)
        self._sleep = sleep

    def _redact(self, text: str) -> str:
        for secret in (self.settings.api_key, self.settings.tts_model):
            text = text.replace(secret, "[hidden]")
        return text[:500]

    def _call(
        self,
        product: str,
        endpoint: str,
        request: dict[str, Any],
        send: Callable[[dict[str, Any]], Any],
        usage_of: Callable[[dict[str, Any], bytes | None], Usage],
        take: int = 0,
    ) -> CallResult:
        """Send one request. `send` receives the SDK options and returns a raw response."""
        key = request_hash(product, request, take)
        is_tts = product == TTS
        entry = self.cache.get(product, key, needs_audio=is_tts)
        if entry is not None:
            return CallResult(
                payload=entry["payload"],
                request_id=entry["request_id"],
                warnings=entry["warnings"],
                latency_s=entry["latency_s"],
                cached=True,
                audio_path=self.cache.audio_path(key) if is_tts else None,
            )

        # The SDK's own retries are off, so that every attempt reaches the ledger.
        options = {"max_retries": 0, "timeout_in_seconds": TIMEOUT_S}
        for attempt in range(1, MAX_ATTEMPTS + 1):
            call_id = self.ledger.reserve(product, endpoint, key)
            started = time.monotonic()
            try:
                response = send(options)
            except ApiError as error:
                latency = time.monotonic() - started
                message = self._redact(str(error.body))
                self.ledger.finish(call_id, f"http_{error.status_code}", latency, error=message)
                if error.status_code in RETRY_STATUSES and attempt < MAX_ATTEMPTS:
                    self._sleep(retry_wait(error.headers, attempt))
                    continue
                raise CallFailed(product, error.status_code, message) from None
            except httpx.HTTPError as error:
                # The request may have been billed, so try once more at most.
                latency = time.monotonic() - started
                message = self._redact(f"{type(error).__name__}: {error}")
                self.ledger.finish(call_id, "network_error", latency, error=message)
                if attempt < 2:
                    self._sleep(retry_wait(None, attempt))
                    continue
                raise CallFailed(product, None, message) from None
            break

        latency = time.monotonic() - started
        payload = json.loads(response.data.json())
        headers = {k.lower(): v for k, v in response.headers.items()}
        request_id = payload.get("request_id") or headers.get("x-request-id") or payload.get("id")
        warnings = [str(item) for item in payload.get("warnings") or []]
        audio = None
        if is_tts:
            audio = join_wavs([base64.b64decode(chunk) for chunk in payload.pop("audios")])
        self.ledger.finish(call_id, "ok", latency, usage_of(payload, audio), request_id, warnings)
        entry = {
            "payload": payload,
            "request_id": request_id,
            "warnings": warnings,
            "latency_s": latency,
        }
        self.cache.put(product, key, entry, audio)
        return CallResult(
            payload=payload,
            request_id=request_id,
            warnings=warnings,
            latency_s=latency,
            audio_path=self.cache.audio_path(key) if is_tts else None,
        )

    def tts(
        self, text: str, language_code: str, speaker: str, take: int = 0, **options: float
    ) -> CallResult:
        """Synthesise one clip. Raise `take` to get a fresh clip of the same text."""
        problems = text_problems(text)
        if problems:
            raise ValueError("; ".join(problems))
        request = {
            "model": self.settings.tts_model,
            "text": text,
            "language_code": language_code,
            "speaker": speaker,
            "speech_sample_rate": 16000,
            "output_audio_codec": "wav",
            **options,
        }
        return self._call(
            TTS,
            "/text-to-speech",
            request,
            lambda opts: self.sdk.text_to_speech.with_raw_response.convert(
                **request, request_options=opts
            ),
            lambda _, audio: Usage(chars=len(text), seconds=wav_seconds(audio or b"")),
            take,
        )

    def transcribe(
        self, audio_path: Path, language_code: str, mode: str = "verbatim"
    ) -> CallResult:
        audio = audio_path.read_bytes()
        seconds = wav_seconds(audio)
        if seconds > SAARAS_MAX_SECONDS:
            raise ValueError(f"clip is {seconds:.1f} s; the limit is {SAARAS_MAX_SECONDS:.0f} s")
        params = {"model": SAARAS_MODEL, "mode": mode, "language_code": language_code}
        return self._call(
            SAARAS,
            "/speech-to-text",
            {**params, "audio_sha256": hashlib.sha256(audio).hexdigest()},
            lambda opts: self.sdk.speech_to_text.with_raw_response.transcribe(
                file=("clip.wav", audio, "audio/wav"), **params, request_options=opts
            ),
            lambda _payload, _audio: Usage(seconds=seconds),
        )

    def decide(self, state: Any, questions: dict[str, dict[str, Any]]) -> CallResult:
        """Ask Sarvam Prism. Answers are in payload["answers"], keyed by question ID."""
        request = {"model": PRISM_MODEL, "state": state, "questions": questions}
        return self._call(
            PRISM,
            "/v2/systemone",
            request,
            lambda opts: self.sdk.decisions.with_raw_response.create(
                **request, request_options=opts
            ),
            _token_usage,
        )

    def chat(
        self,
        messages: list[dict[str, str]],
        max_tokens: int = 2000,
        take: int = 0,
        **options: Any,
    ) -> CallResult:
        request = {
            "model": LLM_MODEL,
            "messages": messages,
            "max_tokens": max_tokens,
            **options,
        }
        return self._call(
            LLM,
            "/v2/chat/completions",
            request,
            lambda opts: self.sdk.chat.with_raw_response.completions_v2(
                **request, request_options=opts
            ),
            _token_usage,
            take,
        )


def _token_usage(payload: dict[str, Any], _audio: bytes | None) -> Usage:
    usage = payload.get("usage") or {}
    return Usage(
        input_tokens=usage.get("input_tokens") or usage.get("prompt_tokens") or 0,
        output_tokens=usage.get("output_tokens") or usage.get("completion_tokens") or 0,
    )
