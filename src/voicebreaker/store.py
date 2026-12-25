"""SQLite store of cases, clips, transcripts and every oracle signal."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from contextlib import closing
from dataclasses import asdict, dataclass
from pathlib import Path

from .cases import TestCase
from .ledger import create_database
from .oracle import Signals, signals_from_dict

SCHEMA = """
CREATE TABLE IF NOT EXISTS cases (id TEXT PRIMARY KEY, data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS clips (
    case_id TEXT NOT NULL REFERENCES cases(id),
    take INTEGER NOT NULL,
    audio TEXT NOT NULL,
    seconds REAL NOT NULL,
    request_id TEXT,
    warnings TEXT NOT NULL,
    saaras_text TEXT NOT NULL,
    whisper_text TEXT NOT NULL,
    signals TEXT NOT NULL,
    PRIMARY KEY (case_id, take)
);
"""


@dataclass(frozen=True)
class Clip:
    """One synthesis of a case, with everything the oracle saw."""

    case: TestCase
    take: int
    audio: str
    seconds: float
    request_id: str | None
    warnings: list[str]
    saaras_text: str
    whisper_text: str
    signals: Signals


def _case_from_json(blob: str) -> TestCase:
    data = json.loads(blob)
    return TestCase(**{**data, "expected_tags": tuple(data["expected_tags"])})


class Store:
    def __init__(self, path: Path) -> None:
        self.path = path
        create_database(path, SCHEMA)

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path, timeout=30)
        db.row_factory = sqlite3.Row
        return db

    def save(self, clip: Clip) -> None:
        with closing(self._connect()) as db, db:
            db.execute(
                "INSERT OR REPLACE INTO cases VALUES (?, ?)",
                (clip.case.id, json.dumps(asdict(clip.case), ensure_ascii=False)),
            )
            db.execute(
                "INSERT OR REPLACE INTO clips VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    clip.case.id,
                    clip.take,
                    clip.audio,
                    clip.seconds,
                    clip.request_id,
                    json.dumps(clip.warnings, ensure_ascii=False),
                    clip.saaras_text,
                    clip.whisper_text,
                    json.dumps(asdict(clip.signals)),
                ),
            )

    def clips(self) -> Iterator[Clip]:
        with closing(self._connect()) as db:
            rows = db.execute(
                "SELECT clips.*, cases.data FROM clips JOIN cases ON cases.id = clips.case_id"
                " ORDER BY case_id, take"
            ).fetchall()
        for row in rows:
            yield Clip(
                case=_case_from_json(row["data"]),
                take=row["take"],
                audio=row["audio"],
                seconds=row["seconds"],
                request_id=row["request_id"],
                warnings=json.loads(row["warnings"]),
                saaras_text=row["saaras_text"],
                whisper_text=row["whisper_text"],
                signals=signals_from_dict(json.loads(row["signals"])),
            )
