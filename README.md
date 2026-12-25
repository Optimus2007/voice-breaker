# voice-breaker

A stress-tester that searches for inputs where Sarvam's latest TTS model fails,
then shrinks each failure to the shortest text that still breaks it.

Status: day 1 done, oracle pipeline working, search coming next.

## Setup

Needs [uv](https://docs.astral.sh/uv/) and a Mac with Apple silicon, because the local
speech recogniser runs on MLX.

```bash
uv sync
cp .env.example .env   # then fill in the key and the model ID
uv run pytest
```
