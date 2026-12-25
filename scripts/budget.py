"""Show API usage, or work out the TTS price from the credit balance.

uv run python scripts/budget.py
uv run python scripts/budget.py --before 1000 --after 998.9
"""

from __future__ import annotations

import argparse

from voicebreaker.config import load_settings
from voicebreaker.ledger import TTS, Ledger


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--before", type=float, help="credit balance before the smoke test")
    parser.add_argument("--after", type=float, help="credit balance after the smoke test")
    args = parser.parse_args()

    settings = load_settings()
    ledger = Ledger(
        settings.data_dir / "ledger.sqlite", settings.max_tts_calls, settings.max_total_calls
    )
    if args.before is not None and args.after is not None:
        rows = {str(row["product"]): row for row in ledger.summary()}
        # Everything except TTS has a published price, so TTS is what is left over.
        others = sum(float(r["est_cost"] or 0) for name, r in rows.items() if name != TTS)
        price = (args.before - args.after - others) / int(rows[TTS]["chars"])
        if price <= 0:
            raise SystemExit("The balance change is too small to give a TTS price.")
        ledger.set_price(TTS, "chars", price, "measured from credit balance")
        print(f"TTS: about {price * 1000:.2f} credits per 1,000 characters")

    print(f"TTS calls:   {ledger.count(TTS)} of {settings.max_tts_calls}")
    print(f"Total calls: {ledger.count()} of {settings.max_total_calls}")
    for row in ledger.summary():
        print(row)


if __name__ == "__main__":
    main()
