# Progress

How to resume: read this file and `git log`, then carry on from "Next".

| Day | Date | Work | Status |
| --- | --- | --- | --- |
| 1 | 25 Dec | Phase 1, Phase 2 steps 1–2 | in progress |
| 2 | 26 Dec | Rest of Phase 2, with the labelling checkpoint | |
| 3 | 27 Dec | Phase 3 | |
| 4 | 28 Dec | Phase 4 | |
| 5 | 29 Dec | Phase 5 | |

## Done

- Repo, `.gitignore`, `scripts/check_secrets.sh` and local git hooks.
- Package scaffold. `clients.py` is the only path to the APIs: cached, capped,
  retried, and logged to `data/ledger.sqlite`.
- Smoke test passed on 25 Dec: all four products returned 200, no warnings.

## Next

1. **Checkpoint, waiting:** approval of the project budget (1,600 TTS calls,
   6,000 in total). Then set the caps in `.env`.
2. Re-check the TTS price against the credit balance after the pilot.
3. Phase 2 step 1 (`normalize.py`) and step 2 (the oracle).

## Calls so far

TTS 1, total 4.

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

## To handle later

- Saaras takes at most 30 s of audio. Text near 500 characters can run longer, so
  the oracle must split those clips at a pause.
- Saaras `codemix` writes numbers as digits and `verbatim` writes them as words.
  `normalize.py` has to treat both forms as equal.

- `verbatim` writes English words in Devanagari (order became ऑर्डर), so Hinglish
  needs `codemix`, or script-insensitive comparison.

## Local setup notes

- The project drive is ExFAT. `.venv` is a link to a virtualenv on the internal
  disk, git's automatic gc is off, and `._*` files are ignored.
- SQLite cannot write to a new empty file on ExFAT, so the ledger builds its
  database in a temporary folder and copies it into place.
