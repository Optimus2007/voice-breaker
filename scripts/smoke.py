"""Smoke test: one call to each Sarvam product, about 200 characters of speech.

uv run python scripts/smoke.py
"""

from __future__ import annotations

import shutil
import sys

from voicebreaker.audio import wav_seconds
from voicebreaker.cases import strip_tags
from voicebreaker.clients import CallFailed, CallResult, SarvamGateway
from voicebreaker.config import ConfigError, load_settings

# Long enough for the cost to show up clearly in the credit balance.
TEXT = (
    "<happy> नमस्ते, मैं रूपा बोल रही हूँ। आपका order confirm हो गया है। "
    "कुल रकम ₹4,50,000 है, और delivery 3 November को शाम पाँच बजे तक हो जाएगी। "
    "अगर कोई सवाल हो, तो हमें फ़ोन कीजिए। आपका दिन शुभ हो, धन्यवाद।"
)
PRESERVED = (
    "Does the transcript preserve the meaning and every number, name and amount of the reference?"
)


def show(name: str, result: CallResult, detail: str) -> None:
    source = "cache" if result.cached else "live"
    print(f"\n{name}: ok ({source})")
    print(f"  latency     {result.latency_s:.2f} s")
    print(f"  request_id  {result.request_id}")
    print(f"  warnings    {result.warnings or 'none'}")
    print(f"  {detail}")


def main() -> int:
    gateway = SarvamGateway(load_settings())
    out = gateway.settings.data_dir / "audio" / "smoke.wav"

    clip = gateway.tts(TEXT, "hi-IN", "roopa_hi_conversational")
    assert clip.audio_path is not None
    shutil.copyfile(clip.audio_path, out)
    seconds = wav_seconds(clip.audio_path.read_bytes())
    show("Text to speech", clip, f"{len(TEXT)} characters, {seconds:.1f} s, saved to {out}")

    heard = gateway.transcribe(clip.audio_path, "hi-IN")[0]
    transcript = heard.payload["transcript"]
    show("Saaras", heard, f"transcript: {transcript}")

    verdict = gateway.decide(
        {"reference": strip_tags(TEXT), "transcript": transcript},
        {"preserved": {"type": "noul", "instructions": PRESERVED}},
    )
    show("Prism", verdict, f"p_preserved = {verdict.payload['answers']['preserved']['noul']}")

    reply = gateway.chat([{"role": "user", "content": 'Reply with only this JSON: {"ok": true}'}])
    show("Sarvam 105B", reply, f"reply: {reply.payload['choices'][0]['message']['content']}")

    print("\nLedger:")
    for row in gateway.ledger.summary():
        print(f"  {row}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except CallFailed as error:
        print(f"\n{error}", file=sys.stderr)
        if error.product == "tts" and error.status == 422:
            print(
                "The TTS model is not enabled for this key. Ask Sarvam to enable it.",
                file=sys.stderr,
            )
        sys.exit(1)
    except ConfigError as error:
        sys.exit(str(error))
