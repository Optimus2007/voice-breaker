import base64
import io
import json
import wave
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
from sarvamai.core.api_error import ApiError

from voicebreaker.clients import CallFailed, SarvamGateway, join_wavs, retry_wait, wav_seconds
from voicebreaker.config import Settings
from voicebreaker.ledger import TTS, BudgetExceeded


def wav(seconds: float) -> bytes:
    out = io.BytesIO()
    with wave.open(out, "wb") as clip:
        clip.setnchannels(1)
        clip.setsampwidth(2)
        clip.setframerate(16000)
        clip.writeframes(b"\0\0" * int(16000 * seconds))
    return out.getvalue()


class FakeTTS:
    """Plays back a list of outcomes: an exception to raise, or None for success."""

    def __init__(self, outcomes: list[Exception | None], seconds: float = 1.0) -> None:
        self.outcomes = outcomes
        self.seconds = seconds
        self.calls = 0
        self.with_raw_response = self

    def convert(self, **request: Any) -> SimpleNamespace:
        assert request["request_options"]["max_retries"] == 0
        outcome = self.outcomes[self.calls] if self.calls < len(self.outcomes) else None
        self.calls += 1
        if outcome:
            raise outcome
        body = {
            "request_id": f"r{self.calls}",
            "audios": [base64.b64encode(wav(self.seconds)).decode()],
            "warnings": ["tag changed"],
        }
        return SimpleNamespace(headers={}, data=SimpleNamespace(json=lambda: json.dumps(body)))


def make(
    tmp_path: Path, outcomes: list[Exception | None], cap: int = 20, seconds: float = 1.0
) -> tuple[SarvamGateway, FakeTTS, list[float]]:
    settings = Settings("secret-key", "secret-model", cap, cap, tmp_path)
    tts = FakeTTS(outcomes, seconds)
    waits: list[float] = []
    sdk = SimpleNamespace(text_to_speech=tts)
    return SarvamGateway(settings, sdk=sdk, sleep=waits.append), tts, waits


def busy(status: int, **headers: str) -> ApiError:
    return ApiError(status_code=status, headers=headers, body="busy")


def test_repeat_is_served_from_cache_and_take_is_not(tmp_path: Path) -> None:
    gateway, tts, _ = make(tmp_path, [])
    first = gateway.tts("hello", "en-IN", "v")
    again = gateway.tts("hello", "en-IN", "v")
    assert (first.cached, again.cached, tts.calls) == (False, True, 1)
    assert again.warnings == ["tag changed"] and again.request_id == "r1"
    assert again.audio_path and again.audio_path.read_bytes() == wav(1.0)
    assert not gateway.tts("hello", "en-IN", "v", take=1).cached


def test_retry_after_is_honoured_and_every_attempt_is_logged(tmp_path: Path) -> None:
    gateway, _, waits = make(tmp_path, [busy(429, **{"Retry-After": "7"}), busy(503)])
    gateway.tts("hello", "en-IN", "v")
    assert waits[0] == 7 and len(waits) == 2
    assert gateway.ledger.summary()[0]["calls"] == 3
    assert gateway.ledger.count(TTS) == 1


@pytest.mark.parametrize("status", [400, 402, 403, 422])
def test_permanent_errors_are_not_retried(tmp_path: Path, status: int) -> None:
    gateway, tts, waits = make(tmp_path, [busy(status)])
    with pytest.raises(CallFailed) as caught:
        gateway.tts("hello", "en-IN", "v")
    assert caught.value.status == status and tts.calls == 1 and not waits


def test_timeouts_are_retried_once(tmp_path: Path) -> None:
    gateway, tts, _ = make(tmp_path, [httpx.ReadTimeout("slow")] * 5)
    with pytest.raises(CallFailed):
        gateway.tts("hello", "en-IN", "v")
    assert tts.calls == 2


def test_cap_stops_calls_but_not_cached_ones(tmp_path: Path) -> None:
    gateway, tts, _ = make(tmp_path, [], cap=1)
    gateway.tts("hello", "en-IN", "v")
    with pytest.raises(BudgetExceeded):
        gateway.tts("other", "en-IN", "v")
    assert gateway.tts("hello", "en-IN", "v").cached and tts.calls == 1


def test_secrets_are_hidden_in_errors_and_repr(tmp_path: Path) -> None:
    body = "secret-model is not enabled for secret-key"
    gateway, _, _ = make(tmp_path, [ApiError(status_code=422, body=body)])
    with pytest.raises(CallFailed) as caught:
        gateway.tts("hello", "en-IN", "v")
    assert "secret" not in str(caught.value)
    shown = repr(gateway.settings)
    assert "secret-key" not in shown and "secret-model" not in shown


def test_long_clips_are_not_sent_to_saaras(tmp_path: Path) -> None:
    gateway, _, _ = make(tmp_path, [], seconds=31)
    clip = gateway.tts("hello", "en-IN", "v")
    assert clip.audio_path
    with pytest.raises(ValueError, match="31.0 s"):
        gateway.transcribe(clip.audio_path, "en-IN")


def test_wav_helpers() -> None:
    assert wav_seconds(join_wavs([wav(1.0), wav(0.5)])) == pytest.approx(1.5)


def test_backoff_grows_and_is_capped() -> None:
    assert retry_wait(None, 1) < retry_wait(None, 3)
    assert retry_wait({"retry-after": "9999"}, 1) == 60
