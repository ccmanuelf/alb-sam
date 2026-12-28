"""Loaded sequence files in SQLite: one row per product version, holding the file exactly as it was loaded. And the
rate card (SPEC S7, D5; app/costing.py), one row per version, append-only like a sequence's versions: the same three
triggers refuse an UPDATE, a DELETE and a second row with the same version (an INSERT OR REPLACE included, since SQLite
runs no DELETE trigger when it replaces a row). And the install's settings, one row each, of which team mode's switch
is the one so far (app/accounts.py, which keeps the accounts beside them). The schema runs at every start, so an older
database gets any table or trigger it lacks then.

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
import json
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
CREATE TABLE IF NOT EXISTS rate_card (
    version INTEGER PRIMARY KEY,
    currency TEXT NOT NULL,
    rates TEXT NOT NULL,
    saved_at TEXT NOT NULL
);
CREATE TRIGGER IF NOT EXISTS rate_card_is_never_edited BEFORE UPDATE ON rate_card
BEGIN SELECT RAISE(ABORT, 'a saved rate card is never edited'); END;
CREATE TRIGGER IF NOT EXISTS rate_card_is_never_removed BEFORE DELETE ON rate_card
BEGIN SELECT RAISE(ABORT, 'a saved rate card is never removed'); END;
CREATE TRIGGER IF NOT EXISTS rate_card_is_never_replaced BEFORE INSERT ON rate_card
WHEN EXISTS (SELECT 1 FROM rate_card WHERE version = NEW.version)
BEGIN SELECT RAISE(ABORT, 'a saved rate card is never replaced'); END;
CREATE TABLE IF NOT EXISTS install_setting (
    name TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    changed_at TEXT NOT NULL
);
"""


class NotFound(LookupError):
    pass


class Conflict(ValueError):
    pass


class Full(Exception):
    """A write refused because the database reached the size it may have (Storage's max_bytes): the public demo's cap
    on a visitor's copy (app/demo.py, MAX_COPY_BYTES). Nothing of the refused write is kept."""

    def __init__(self, max_bytes: int):
        super().__init__(f"the database is at its limit of {max_bytes} bytes")
        self.max_bytes = max_bytes


class StaleCard(ValueError):
    """A rate card save based on a version that is no longer the newest: saving it would quietly undo the newer one."""

    def __init__(self, base: int | None, newest: int):
        super().__init__(f"the card was based on version {base}, but version {newest} is the newest")
        self.base = base
        self.newest = newest


def _now() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


class Storage:
    def __init__(self, path: Path, max_bytes: int | None = None):
        """max_bytes, when given, is the most the database file may hold: a write past it is refused with Full."""
        self.path = path
        self.max_bytes = max_bytes
        # The rows kept by this object since it opened the file: a loaded sequence or a saved rate card each count one.
        self.writes = 0
        path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.executescript(SCHEMA)

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self.path, isolation_level=None)
        try:
            if self.max_bytes is not None:
                page = db.execute("PRAGMA page_size").fetchone()[0]
                db.execute(f"PRAGMA max_page_count = {max(1, self.max_bytes // page)}")
            yield db
        except sqlite3.OperationalError as exc:
            if self.max_bytes is not None and exc.sqlite_errorcode == sqlite3.SQLITE_FULL:
                raise Full(self.max_bytes) from exc
            raise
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
                # A full database has already rolled the transaction back.
                if db.in_transaction:
                    db.execute("ROLLBACK")
                raise
        if found is None:
            self.writes += 1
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

    def rate_card(self) -> dict[str, Any] | None:
        """The rate card's latest version, or None when none was ever saved."""
        with self._connect() as db:
            row = db.execute("SELECT version, currency, rates, saved_at FROM rate_card ORDER BY version DESC LIMIT 1").fetchone()
        if row is None:
            return None
        return {"version": row[0], "currency": row[1], "rates": json.loads(row[2]), "saved_at": row[3],
                "placeholder": False}

    def save_rate_card(self, card: dict[str, Any]) -> tuple[dict[str, Any], bool]:
        """Keep a checked rate card (app/costing.py, read_card) as the next version. A card the same as the latest, its
        currency and its rates in the same order, keeps no new version: the latest comes back, with False.

        The card names the version it was edited from (base_version, None for no card yet). When that is no longer the
        newest, StaleCard is raised and nothing is kept, so a save from a page opened before another save never quietly
        undoes it."""
        rates = json.dumps(card["rates"], ensure_ascii=False, separators=(",", ":"))
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                row = db.execute("SELECT version, currency, rates FROM rate_card ORDER BY version DESC LIMIT 1").fetchone()
                if row is not None and card["base_version"] != row[0]:
                    raise StaleCard(card["base_version"], row[0])
                if row is None and card["base_version"] is not None:
                    raise NotFound(f"no version {card['base_version']} of the rate card is saved")
                new = row is None or (row[1], row[2]) != (card["currency"], rates)
                if new:
                    db.execute("INSERT INTO rate_card (version, currency, rates, saved_at) VALUES (?, ?, ?, ?)",
                               ((row[0] if row else 0) + 1, card["currency"], rates, _now()))
                db.execute("COMMIT")
            except BaseException:
                # A full database has already rolled the transaction back.
                if db.in_transaction:
                    db.execute("ROLLBACK")
                raise
        if new:
            self.writes += 1
        kept = self.rate_card()
        assert kept is not None
        return kept, new
