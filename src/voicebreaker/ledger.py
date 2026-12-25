"""SQLite ledger of every API call, with spending caps and a price table."""

from __future__ import annotations

import json
import sqlite3
import tempfile
from contextlib import closing
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from .cache import write_atomic

TTS = "tts"
SAARAS = "saaras"
PRISM = "prism"
LLM = "llm"

# Rejected before any work was done, so these do not use up a cap.
NOT_COUNTED = ("http_429", "http_503")

SCHEMA = """
CREATE TABLE IF NOT EXISTS calls (
    id INTEGER PRIMARY KEY,
    started_at TEXT NOT NULL,
    product TEXT NOT NULL,
    endpoint TEXT NOT NULL,
    request_hash TEXT NOT NULL,
    status TEXT NOT NULL,
    latency_s REAL,
    request_id TEXT,
    warnings TEXT NOT NULL DEFAULT '[]',
    error TEXT,
    chars INTEGER NOT NULL DEFAULT 0,
    seconds REAL NOT NULL DEFAULT 0,
    input_tokens INTEGER NOT NULL DEFAULT 0,
    output_tokens INTEGER NOT NULL DEFAULT 0,
    est_cost REAL
);
CREATE TABLE IF NOT EXISTS prices (
    product TEXT NOT NULL,
    unit TEXT NOT NULL,
    price REAL,
    source TEXT NOT NULL,
    PRIMARY KEY (product, unit)
);
"""

# Rupees per single unit, excluding GST, from the public pricing page.
# A price of None means it is not published yet.
PUBLISHED_PRICES: list[tuple[str, str, float | None, str]] = [
    (TTS, "chars", None, "not published"),
    (SAARAS, "seconds", 0.49 / 60, "pricing page"),
    (PRISM, "input_tokens", 4 / 1_000_000, "pricing page"),
    (LLM, "input_tokens", 10 / 1_000_000, "pricing page"),
    (LLM, "output_tokens", 25 / 1_000_000, "pricing page"),
]


class BudgetExceeded(RuntimeError):
    """The next call would go past a cap set in .env."""


@dataclass(frozen=True)
class Usage:
    chars: int = 0
    seconds: float = 0.0
    input_tokens: int = 0
    output_tokens: int = 0


def create_database(path: Path, schema: str) -> None:
    """Create the tables, building a new file in a temporary folder first.

    On ExFAT an empty file changes its inode at the first write, and SQLite then
    refuses to write because the file looks as if it was replaced.
    """
    if path.exists() and path.stat().st_size > 0:
        with closing(sqlite3.connect(path)) as db, db:
            db.executescript(schema)
        return
    with tempfile.TemporaryDirectory() as folder:
        temporary = Path(folder) / "new.sqlite"
        with closing(sqlite3.connect(temporary)) as db, db:
            db.executescript(schema)
        write_atomic(path, temporary.read_bytes())


class Ledger:
    def __init__(self, path: Path, max_tts_calls: int, max_total_calls: int) -> None:
        self.path = path
        create_database(path, SCHEMA)
        self.max_tts_calls = max_tts_calls
        self.max_total_calls = max_total_calls
        with closing(self._connect()) as db, db:
            db.executemany("INSERT OR IGNORE INTO prices VALUES (?, ?, ?, ?)", PUBLISHED_PRICES)

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path, timeout=30)
        db.row_factory = sqlite3.Row
        return db

    @staticmethod
    def _count(db: sqlite3.Connection, product: str | None) -> int:
        marks = ",".join("?" * len(NOT_COUNTED))
        query = f"SELECT COUNT(*) FROM calls WHERE status NOT IN ({marks})"
        args: tuple[str, ...] = NOT_COUNTED
        if product:
            query += " AND product = ?"
            args += (product,)
        return db.execute(query, args).fetchone()[0]

    def count(self, product: str | None = None) -> int:
        """Calls that count towards the caps, for one product or for all."""
        with closing(self._connect()) as db:
            return self._count(db, product)

    def reserve(self, product: str, endpoint: str, request_hash: str) -> int:
        """Record a call before it is sent, or refuse it if a cap is reached.

        The row exists while the call is in flight, so a crash cannot hide it.
        """
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if product == TTS and self._count(db, TTS) >= self.max_tts_calls:
                raise BudgetExceeded(f"MAX_TTS_CALLS={self.max_tts_calls} reached.")
            if self._count(db, None) >= self.max_total_calls:
                raise BudgetExceeded(f"MAX_TOTAL_CALLS={self.max_total_calls} reached.")
            cursor = db.execute(
                "INSERT INTO calls (started_at, product, endpoint, request_hash, status)"
                " VALUES (?, ?, ?, ?, 'pending')",
                (datetime.now(UTC).isoformat(), product, endpoint, request_hash),
            )
            return int(cursor.lastrowid or 0)

    def finish(
        self,
        call_id: int,
        status: str,
        latency_s: float,
        usage: Usage = Usage(),
        request_id: str | None = None,
        warnings: list[str] | None = None,
        error: str | None = None,
    ) -> None:
        with closing(self._connect()) as db, db:
            product = db.execute("SELECT product FROM calls WHERE id=?", (call_id,)).fetchone()[0]
            db.execute(
                "UPDATE calls SET status=?, latency_s=?, request_id=?, warnings=?, error=?,"
                " chars=?, seconds=?, input_tokens=?, output_tokens=?, est_cost=? WHERE id=?",
                (
                    status,
                    latency_s,
                    request_id,
                    json.dumps(warnings or [], ensure_ascii=False),
                    error,
                    usage.chars,
                    usage.seconds,
                    usage.input_tokens,
                    usage.output_tokens,
                    self._cost(db, product, usage) if status == "ok" else None,
                    call_id,
                ),
            )

    @staticmethod
    def _cost(db: sqlite3.Connection, product: str, usage: Usage) -> float | None:
        """Estimated cost in rupees, or None while a price is unknown."""
        rows = db.execute("SELECT unit, price FROM prices WHERE product=?", (product,)).fetchall()
        if not rows or any(row["price"] is None for row in rows):
            return None
        return sum(getattr(usage, row["unit"]) * row["price"] for row in rows)

    def set_price(self, product: str, unit: str, price: float, source: str) -> None:
        """Store a measured price and re-cost the calls already made."""
        with closing(self._connect()) as db, db:
            db.execute(
                "INSERT OR REPLACE INTO prices VALUES (?, ?, ?, ?)", (product, unit, price, source)
            )
            calls = db.execute(
                "SELECT * FROM calls WHERE product=? AND status='ok'", (product,)
            ).fetchall()
            for call in calls:
                usage = Usage(
                    call["chars"], call["seconds"], call["input_tokens"], call["output_tokens"]
                )
                db.execute(
                    "UPDATE calls SET est_cost=? WHERE id=?",
                    (self._cost(db, product, usage), call["id"]),
                )

    def summary(self) -> list[dict[str, object]]:
        """Per product: calls, usage and estimated cost."""
        with closing(self._connect()) as db:
            rows = db.execute(
                "SELECT product, COUNT(*) AS calls, SUM(status='ok') AS ok, SUM(chars) AS chars,"
                " ROUND(SUM(seconds), 1) AS seconds, SUM(input_tokens) AS input_tokens,"
                " SUM(output_tokens) AS output_tokens, SUM(est_cost) AS est_cost"
                " FROM calls GROUP BY product ORDER BY product"
            ).fetchall()
            return [dict(row) for row in rows]
