# Progress

How to resume: read this file and `git log`, then carry on from "Next".

| Day | Date | Work | Status |
| --- | --- | --- | --- |
| 1 | 25 Dec | Phase 1, Phase 2 steps 1–2 | done |
| 2 | 26 Dec | Rest of Phase 2, with the labelling checkpoint | |
| 3 | 27 Dec | Phase 3 | |
| 4 | 28 Dec | Phase 4 | |
| 5 | 29 Dec | Phase 5 | |

## Done

- Repo, `.gitignore`, `scripts/check_secrets.sh` and local git hooks.
- Package scaffold. `clients.py` is the only path to the APIs: cached, capped,
  retried, and logged to `data/ledger.sqlite`.
- Smoke test passed on 25 Dec: all four products returned 200, no warnings.
- Approved caps set in `.env`: 1,600 TTS calls, 6,000 in total. Split: pilot 80,
  search 400, baseline 400, shrinking 375, game clips 60, demo 40, reserve 244.
  Stop and ask if the estimated spend reaches 800 credits.
- Phase 2 step 1: `normalize.py` and `numerals.py`, with tests.
- Phase 2 step 2: the oracle (`oracle.py`), the store (`store.py`), the end-to-end
  `pipeline.py` and local Whisper (`local_asr.py`).
- Tried on 5 real clips: all passed. The same audio against 2 deliberately wrong
  references failed both times, one of them with only the amount changed. This is
  a sanity check, not a measurement of the oracle's accuracy.

## Next (Day 2, 26 Dec)

1. Ask for the credit balance and re-check the TTS price.
2. Phase 2 step 3: generators for all six categories.
3. Step 4: pilot of about 60 cases, then pick the emotion check. Run the API calls
   for several cases at once (the limit is 150 a minute) and Whisper one at a time.
4. Step 5, **checkpoint:** `scripts/label.py`, then wait for about 40 labels.

## Calls so far

TTS 6, total 22.

## Decisions

- `check_secrets.sh` reads the confidential strings from `.confidential-patterns`,
  which is git-ignored, because writing them in a public script would leak them.
  The pre-commit hook fails if that file is missing.
- Every attempt is logged. Only 429 and 503 do not count towards the caps, since
  the service refused them before doing any work.
- A deliberate repeat of the same text uses a `take` number, which is part of the
  cache key. That is how the 3 syntheses per failure get different audio.
- Published prices (excluding GST): Saaras ₹0.49 a minute, Prism ₹4 per 1M input
  tokens, 105B ₹10 in and ₹25 out per 1M tokens. The TTS price is
  measured and kept only in the local ledger, because it is not public.

- Local Whisper is `whisper-large-v3-turbo-q4` on MLX (464 MB), not `small`. It
  takes 1.8 s for a 14.5 s clip, about the same as `small`, and `small` garbled
  several Hindi words that turbo got right. faster-whisper `small` took 3.4 s.
- A wrong number counts as "differs from the reference" whatever the CER is, since
  one wrong digit barely changes the CER. For the same reason, a pass needs all
  the numbers to match.
- "आह" in both transcripts gives "uncertain", not "fail": a real sigh is often
  transcribed that way. A human decides.
- Prism judges the Saaras transcript only, one call per clip.
- Starting thresholds: CER pass 0.10, CER fail 0.15, p fail 0.3, p pass 0.8. They
  are tuned after labelling.

## To handle later

- Script matching compares consonants only, so a vowel mispronounced in a name can
  slip through. Names need a good share of the labelling sample.
- The TTS model sometimes warns that audio "could not be quality-checked". Check
  whether those clips fail more often.

## Local setup notes

- The project drive is ExFAT. `.venv` is a link to a virtualenv on the internal
  disk, git's automatic gc is off, and `._*` files are ignored.
- SQLite cannot write to a new empty file on ExFAT, so the ledger builds its
  database in a temporary folder and copies it into place.
