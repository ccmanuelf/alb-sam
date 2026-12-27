"""SPEC AC1 through the real wiring: HTTP to the API, the API to SQLite, and back, on the shared example files.

A sequence file that fails the format v1 reader is refused with messages naming each step; a valid one loads.
ALB-SAM never edits a sequence: a loaded version is kept as it came. Every valid example is loaded once, by a module
fixture, and each test asks for it, so any one of them can run alone.
"""

import http.client
import json
import sqlite3
from pathlib import Path

import pytest

from app.sequence_file import FORMAT_DIR, MAX_FILE_BYTES, SequenceFileError, read_sequence

VALID = sorted((FORMAT_DIR / "examples" / "valid").glob("*.json"))
INVALID = sorted((FORMAT_DIR / "examples" / "invalid").glob("*.json"))


def call(server: tuple[str, int], method: str, path: str, body: bytes | None = None) -> tuple[int, bytes]:
    host, port = server
    connection = http.client.HTTPConnection(host, port, timeout=10)
    try:
        headers = {} if body is None else {"content-type": "application/json"}
        connection.request(method, path, body=body, headers=headers)
        response = connection.getresponse()
        return response.status, response.read()
    finally:
        connection.close()


@pytest.fixture(scope="module")
def loaded(server: tuple[str, int]) -> dict[Path, bytes]:
    """Each valid example, loaded once for the whole module: new to the module's own database, so 201. The answers,
    by file."""
    answers = {}
    for path in VALID:
        status, body = call(server, "POST", "/api/sequences", path.read_bytes())
        assert status == 201, body
        answers[path] = body
    return answers


def stored(site: Path) -> int:
    db = sqlite3.connect(site.parent / "test.db")
    try:
        return db.execute("SELECT COUNT(*) FROM sequence").fetchone()[0]
    finally:
        db.close()


def test_the_shared_examples_are_there() -> None:
    assert len(VALID) == 2
    assert len(INVALID) == 21


@pytest.mark.parametrize("path", VALID, ids=lambda p: p.name)
def test_a_valid_file_loads_and_reads_back_unchanged(
        server: tuple[str, int], loaded: dict[Path, bytes], path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    answer = json.loads(loaded[path])
    assert answer == json.loads(text)
    key, version = answer["sequence"]["key"], answer["sequence"]["version"]
    status, body = call(server, "GET", f"/api/sequences/{key}/{version}")
    assert (status, body.decode()) == (200, text)


@pytest.mark.parametrize("path", VALID, ids=lambda p: p.name)
def test_the_same_content_loaded_twice_is_kept_once(
        server: tuple[str, int], loaded: dict[Path, bytes], path: Path) -> None:
    assert path in loaded
    respaced = json.dumps(json.loads(path.read_text(encoding="utf-8")), separators=(",", ":")).encode()
    status, _ = call(server, "POST", "/api/sequences", respaced)
    assert status == 200
    _, body = call(server, "GET", "/api/sequences")
    pairs = [(row["key"], row["version"]) for row in json.loads(body)]
    assert len(pairs) == len(set(pairs))


@pytest.mark.parametrize("path", INVALID, ids=lambda p: p.name)
def test_an_invalid_file_is_refused_with_the_readers_messages_and_nothing_kept(
        server: tuple[str, int], site: Path, path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    with pytest.raises(SequenceFileError) as expected:
        read_sequence(text)
    before = stored(site)
    status, body = call(server, "POST", "/api/sequences", path.read_bytes())
    assert status == 422
    assert json.loads(body) == {"errors": expected.value.errors}
    assert stored(site) == before


def test_a_refusal_names_the_step_at_fault(server: tuple[str, int]) -> None:
    status, body = call(server, "POST", "/api/sequences",
                        (FORMAT_DIR / "examples" / "invalid" / "blank-basic-time.json").read_bytes())
    assert status == 422
    assert json.loads(body)["errors"] == ["S20: basic_time_min: '' is not of type 'number'"]


def test_different_content_for_a_version_already_loaded_is_refused_and_the_first_stays(
        server: tuple[str, int], loaded: dict[Path, bytes]) -> None:
    assert VALID[0] in loaded
    data = json.loads(VALID[0].read_text(encoding="utf-8"))
    data["sequence"]["note"] = "Not what this version said"
    status, body = call(server, "POST", "/api/sequences", json.dumps(data, indent=2).encode())
    assert status == 409
    assert "already loaded with different content" in json.loads(body)["detail"]
    key, version = data["sequence"]["key"], data["sequence"]["version"]
    _, body = call(server, "GET", f"/api/sequences/{key}/{version}")
    assert body.decode() == VALID[0].read_text(encoding="utf-8")


def test_the_database_itself_refuses_to_edit_remove_or_replace_a_sequence(
        server: tuple[str, int], site: Path, loaded: dict[Path, bytes]) -> None:
    assert VALID[0] in loaded
    key = json.loads(VALID[0].read_text(encoding="utf-8"))["sequence"]["key"]
    db = sqlite3.connect(site.parent / "test.db")
    try:
        with pytest.raises(sqlite3.IntegrityError, match="never edited"):
            db.execute("UPDATE sequence SET file = '{}' WHERE product_key = ?", (key,))
        with pytest.raises(sqlite3.IntegrityError, match="never removed"):
            db.execute("DELETE FROM sequence WHERE product_key = ?", (key,))
        with pytest.raises(sqlite3.IntegrityError, match="never replaced"):
            db.execute("INSERT OR REPLACE INTO sequence (product_key, version, product_name, status, steps, loaded_at,"
                       " file) SELECT product_key, version, 'x', 'draft', 0, 'x', '{}' FROM sequence"
                       " WHERE product_key = ?", (key,))
    finally:
        db.close()


def test_bytes_that_are_not_utf8_are_refused_not_guessed(server: tuple[str, int]) -> None:
    latin1 = VALID[0].read_text(encoding="utf-8").replace("Product 1", "Pantalón 1").encode("latin-1")
    status, body = call(server, "POST", "/api/sequences", latin1)
    assert status == 422
    assert json.loads(body)["errors"][0].startswith("file: not UTF-8 text")


def test_a_file_that_starts_with_a_byte_order_mark_is_refused_in_words(server: tuple[str, int]) -> None:
    status, body = call(server, "POST", "/api/sequences", b"\xef\xbb\xbf" + VALID[0].read_bytes())
    assert status == 422
    assert json.loads(body)["errors"][0].startswith("file: not valid JSON")


def test_a_file_over_the_size_limit_is_refused(server: tuple[str, int]) -> None:
    status, body = call(server, "POST", "/api/sequences", b" " * (MAX_FILE_BYTES + 1))
    assert status == 422
    assert json.loads(body)["errors"] == ["file: larger than 5 MB"]


def test_a_version_not_loaded_is_not_found(server: tuple[str, int]) -> None:
    status, _ = call(server, "GET", "/api/sequences/product-1/99")
    assert status == 404


def test_the_list_shows_what_each_loaded_file_holds(server: tuple[str, int], loaded: dict[Path, bytes]) -> None:
    assert VALID[0] in loaded
    first = json.loads(VALID[0].read_text(encoding="utf-8"))
    _, body = call(server, "GET", "/api/sequences")
    row = next(r for r in json.loads(body) if r["key"] == first["sequence"]["key"])
    assert (row["product_name"], row["version"], row["status"], row["steps"]) == (
        first["sequence"]["product_name"], first["sequence"]["version"], first["sequence"]["status"],
        len(first["operations"]))
