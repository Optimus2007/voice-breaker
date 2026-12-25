from pathlib import Path

import pytest

from voicebreaker.ledger import LLM, PRISM, SAARAS, TTS, BudgetExceeded, Ledger, Usage


def make(tmp_path: Path, tts: int = 2, total: int = 4) -> Ledger:
    return Ledger(tmp_path / "ledger.sqlite", tts, total)


def test_tts_cap(tmp_path: Path) -> None:
    ledger = make(tmp_path)
    ledger.reserve(TTS, "/t", "a")
    ledger.reserve(TTS, "/t", "b")
    with pytest.raises(BudgetExceeded):
        ledger.reserve(TTS, "/t", "c")
    ledger.reserve(PRISM, "/p", "d")


def test_total_cap_survives_a_restart(tmp_path: Path) -> None:
    ledger = make(tmp_path, total=2)
    ledger.reserve(PRISM, "/p", "a")
    ledger.reserve(SAARAS, "/s", "b")
    with pytest.raises(BudgetExceeded):
        make(tmp_path, total=2).reserve(LLM, "/l", "c")


def test_busy_responses_do_not_use_up_the_cap(tmp_path: Path) -> None:
    ledger = make(tmp_path, tts=1)
    ledger.finish(ledger.reserve(TTS, "/t", "a"), "http_429", 0.1)
    assert ledger.count(TTS) == 0
    ledger.finish(ledger.reserve(TTS, "/t", "a"), "http_504", 0.1)
    assert ledger.count(TTS) == 1


def test_cost_uses_every_unit(tmp_path: Path) -> None:
    ledger = make(tmp_path)
    usage = Usage(input_tokens=1_000_000, output_tokens=1_000_000)
    ledger.finish(ledger.reserve(LLM, "/l", "a"), "ok", 1.0, usage)
    assert ledger.summary()[0]["est_cost"] == pytest.approx(35)


def test_setting_a_price_recosts_old_calls(tmp_path: Path) -> None:
    ledger = make(tmp_path)
    ledger.finish(ledger.reserve(TTS, "/t", "a"), "ok", 1.0, Usage(chars=200, seconds=12))
    assert ledger.summary()[0]["est_cost"] is None
    ledger.set_price(TTS, "chars", 0.005, "test")
    assert ledger.summary()[0]["est_cost"] == pytest.approx(1.0)
    # A restart must not put the published price back.
    assert make(tmp_path).summary()[0]["est_cost"] == pytest.approx(1.0)
