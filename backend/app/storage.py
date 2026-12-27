"""Loaded sequence files in SQLite: one row per product version, holding the file exactly as it was loaded.

ALB-SAM never edits a sequence (SPEC › Expectations): it reads a saved version from the Sequence builder. No code here
updates or deletes a row, and three triggers refuse an UPDATE, a DELETE and a second row with the same product and
number. A file is checked by the format v1 reader before it is kept; one that fails is refused with the reader's
messages, each naming the step at fault.
"""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.sequence_file import read_sequence

SCHEMA = """
CREATE TABLE IF NOT EXISTS sequence (
    product_key TEXT NOT NULL,
    version INTEGER NOT NULL,
    product_name TEXT NOT NULL,
    status TEXT NOT NULL,
    steps INTEGER NOT NULL,
    loaded_at TEXT NOT NULL,
    file TEXT NOT NULL,
    PRIMARY KEY (product_key, version)
);
CREATE TRIGGER IF NOT EXISTS sequence_is_never_edited BEFORE UPDATE ON sequence
BEGIN SELECT RAISE(ABORT, 'a loaded sequence is never edited'); END;
CREATE TRIGGER IF NOT EXISTS sequence_is_never_removed BEFORE DELETE ON sequence
BEGIN SELECT RAISE(ABORT, 'a loaded sequence is never removed'); END;
CREATE TRIGGER IF NOT EXISTS sequence_is_never_replaced BEFORE INSERT ON sequence
WHEN EXISTS (SELECT 1 FROM sequence WHERE product_key = NEW.product_key AND version = NEW.version)
BEGIN SELECT RAISE(ABORT, 'a loaded sequence is never replaced'); END;
"""


class NotFound(LookupError):
    pass


class Conflict(ValueError):
    pass


def _now() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


class Storage:
    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.executescript(SCHEMA)

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self.path, isolation_level=None)
        try:
            yield db
        finally:
            db.close()

    def load(self, text: str) -> tuple[dict[str, Any], bool]:
        """Check and keep a sequence file. Returns the file and whether it was new.

        The same content loaded twice is kept once, as first loaded; spacing and key order don't make it different.
        Different content for a product version already loaded is refused and the first file stays: the Sequence
        builder never changes a saved version, so two contents for one version mean one of them is not what it says.
        """
        data = read_sequence(text)
        key, version = data["sequence"]["key"], data["sequence"]["version"]
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                found = db.execute(
                    "SELECT file FROM sequence WHERE product_key = ? AND version = ?", (key, version)
                ).fetchone()
                if found is None:
                    # What the list shows is kept beside the file, so listing never depends on reading every file again.
                    db.execute(
                        "INSERT INTO sequence (product_key, version, product_name, status, steps, loaded_at, file)"
                        " VALUES (?, ?, ?, ?, ?, ?, ?)",
                        (key, version, data["sequence"]["product_name"], data["sequence"]["status"],
                         len(data["operations"]), _now(), text),
                    )
                db.execute("COMMIT")
            except BaseException:
                db.execute("ROLLBACK")
                raise
        if found is None:
            return data, True
        kept = read_sequence(found[0])
        if kept != data:
            raise Conflict(
                f"version {version} of {key!r} is already loaded with different content;"
                " a saved version never changes, so check which file is the right one"
            )
        return kept, False

    def sequences(self) -> list[dict[str, Any]]:
        """Every loaded sequence, by product and then newest version first."""
        with self._connect() as db:
            rows = db.execute(
                "SELECT product_key, product_name, version, status, steps, loaded_at FROM sequence"
                " ORDER BY product_key, version DESC"
            ).fetchall()
        names = ("key", "product_name", "version", "status", "steps", "loaded_at")
        return [dict(zip(names, row, strict=True)) for row in rows]

    def file(self, key: str, version: int) -> str:
        with self._connect() as db:
            row = db.execute(
                "SELECT file FROM sequence WHERE product_key = ? AND version = ?", (key, version)
            ).fetchone()
        if row is None:
            raise NotFound(f"no version {version} of {key!r} is loaded")
        return row[0]
