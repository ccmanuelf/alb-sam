"""The quote cost view and the rate card (SPEC S7, D5, AC7), over HTTP through the real routes, SQLite and back.

The SPEC's known-answer table holds no cost answer, so the lines here are made-up illustrations, worked by hand from
the rules in app/costing.py: post-balance minutes = (people on the line) × (60 ÷ line output per hour), split over each
operator's steps by their share of its time and the level each is worked at; cost per piece = Σ (minutes at a level ×
its rate per hour ÷ 60). The rates are made up too. Who may see rates is tested in team mode, signed in as each role
(tests/test_team.py, team_up), and in solo mode, whose one user is Admin.
"""

import csv
import io
import json
import socket
import sqlite3
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import http.client
import pytest
import uvicorn
from fastapi.routing import APIRoute
from openpyxl import load_workbook

from app import access, costing, main
from app.accounts import COOKIE
from app.demo import COOKIE as VISITOR_COOKIE
from app.exports import WORDS
from tests.test_balance import sequence, step
from tests.test_exports import pdf_text
from tests.test_team import team_up

# A calculator's hand-off file, the cutting room's own example (tests/fixtures/handoff/SOURCES.md).
HANDOFF = (Path(__file__).resolve().parent / "fixtures" / "handoff" / "cutting-room-handoff.json").read_text(encoding="utf-8")

# Shift 60 min, no breaks or downtime, 1000 pieces: the volume is the demand.
SCENARIO = {"shift_min": 60, "breaks_min": 0, "downtime_min": 0, "demand_pieces": 1000, "efficiency_pct": 100,
            "bundle_pieces": 12}


@contextmanager
def serve(site: Path, db: Path, demo: bool = False) -> Iterator[tuple[str, int]]:
    """The real app on a real port, with its own database, as tests/conftest.py starts it; in demo mode if asked."""
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    running = uvicorn.Server(uvicorn.Config(create(site, db, demo), log_level="warning"))
    thread = threading.Thread(target=running.run, kwargs={"sockets": [listener]}, daemon=True)
    thread.start()
    deadline = time.monotonic() + 10
    while not running.started:
        assert thread.is_alive() and time.monotonic() < deadline, "the server did not start"
        time.sleep(0.01)
    address = ("127.0.0.1", listener.getsockname()[1])
    try:
        yield address
    finally:
        VISITOR.pop(address, None)
        running.should_exit = True
        thread.join(timeout=10)
        listener.close()


def create(site: Path, db: Path, demo: bool) -> Any:
    return main.create_app(site, db_path=db, demo=demo)


@pytest.fixture
def fresh(site: Path, tmp_path: Path) -> Iterator[tuple[str, int]]:
    """A server of this test's own, with an empty database: no rate card saved."""
    with serve(site, tmp_path / "cost.db") as address:
        yield address


@pytest.fixture
def demo(site: Path, tmp_path: Path) -> Iterator[tuple[str, int]]:
    with serve(site, tmp_path / "demo.db", demo=True) as address:
        yield address


# The public demo's visitor token each server gave, sent back as a browser does, so a test's calls share one copy.
VISITOR: dict[tuple[str, int], str] = {}


def call(server: tuple[str, int], method: str, path: str, body: Any = None, token: str | None = None) -> tuple[int, Any]:
    """A call as the solo Admin, or, in team mode, as the account whose session token is given."""
    connection = http.client.HTTPConnection(*server, timeout=30)
    try:
        data = None if body is None else (body if isinstance(body, bytes) else json.dumps(body).encode())
        headers = {"content-type": "application/json"} if data else {}
        cookies = [f"{COOKIE}={token}"] if token is not None else []
        if server in VISITOR:
            cookies.append(f"{VISITOR_COOKIE}={VISITOR[server]}")
        if cookies:
            headers["cookie"] = "; ".join(cookies)
        connection.request(method, path, body=data, headers=headers)
        response = connection.getresponse()
        for header in response.headers.get_all("set-cookie") or []:
            name, _, rest = header.partition("=")
            if name == VISITOR_COOKIE:
                VISITOR[server] = rest.split(";")[0]
        raw = response.read()
        return response.status, json.loads(raw) if raw.startswith((b"{", b"[")) else raw
    finally:
        connection.close()


def line(server: tuple[str, int], key: str, steps: list[dict[str, Any]], status: str = "draft") -> dict[str, Any]:
    data = sequence(key, steps, pf=0, md=0)
    data["sequence"]["status"] = status
    assert call(server, "POST", "/api/sequences", data)[0] == 201
    return {"key": key, "version": 1}


def two_stations(server: tuple[str, int]) -> dict[str, Any]:
    """S1 0.5 min at Operator 1's rate (100%), S2 0.24 min at grade B (60%), so 0.4 min for Operator 2."""
    ref = line(server, "cost-two", [step("S1", "manual", 0.5, []), step("S2", "manual", 0.24, ["S1"])])
    return {"sequence": ref, "scenario": SCENARIO, "stations": [["S1"], ["S2"]],
            "skill": {"operators": [{"name": "Operator 1", "rate_pct": 100, "station": 1},
                                    {"name": "Operator 2", "rate_pct": 100, "station": 2, "grades": {"S2": "B"}}]}}


# Each save names the version it was edited from: None for the first card on a fresh install.
CARD = {"base_version": None, "currency": "units", "rates": [{"level": None, "per_hour": 12}, {"level": "B", "per_hour": 9}]}


def first_card(currency: str, rates: list[dict[str, Any]]) -> dict[str, Any]:
    return {"base_version": None, "currency": currency, "rates": rates}


def test_a_fresh_install_has_no_rate_card_and_the_cost_view_asks_for_rates(fresh: tuple[str, int]) -> None:
    assert call(fresh, "GET", "/api/rate-card") == (200, {"card": None})
    status, body = call(fresh, "POST", "/api/cost", two_stations(fresh))
    assert status == 200
    assert (body["reason"], body["card"], body["cost_per_piece"], body["cost_for_volume"]) == (
        "no_rate_card", None, None, None)
    # The minutes are worked out all the same, so the page can name each level that needs a rate.
    assert body["missing"] == [None, "B"]
    assert [(row["level"], row["min"], row["per_hour"]) for row in body["levels"]] == [(None, "0.5", None),
                                                                                      ("B", "0.5", None)]


def test_an_edit_saves_the_next_version_of_the_card_and_none_is_ever_changed(fresh: tuple[str, int], tmp_path: Path) -> None:
    status, body = call(fresh, "POST", "/api/rate-card", CARD)
    assert status == 201
    assert body["card"]["version"] == 1
    assert body["card"]["rates"] == [{"level": None, "per_hour": "12"}, {"level": "B", "per_hour": "9"}]
    assert (body["card"]["currency"], body["card"]["placeholder"]) == ("units", False)
    # The same card again is no edit: no new version.
    status, again = call(fresh, "POST", "/api/rate-card", {**CARD, "base_version": 1})
    assert status == 200
    assert again["card"]["version"] == 1
    status, edited = call(fresh, "POST", "/api/rate-card", {**CARD, "base_version": 1,
                                                            "rates": [{"level": None, "per_hour": 12.5}]})
    assert status == 201
    assert edited["card"]["version"] == 2
    assert call(fresh, "GET", "/api/rate-card")[1]["card"]["rates"] == [{"level": None, "per_hour": "12.5"}]
    # Version 1 is still kept as it was, and the database refuses to change or remove a version.
    db = sqlite3.connect(tmp_path / "cost.db")
    try:
        assert db.execute("SELECT version, rates FROM rate_card ORDER BY version").fetchall() == [
            (1, '[{"level":null,"per_hour":"12"},{"level":"B","per_hour":"9"}]'), (2, '[{"level":null,"per_hour":"12.5"}]')]
        with pytest.raises(sqlite3.DatabaseError, match="never edited"):
            db.execute("UPDATE rate_card SET currency = 'x'")
        with pytest.raises(sqlite3.DatabaseError, match="never removed"):
            db.execute("DELETE FROM rate_card")
        # INSERT OR REPLACE runs no DELETE trigger in SQLite, so its own trigger refuses it.
        with pytest.raises(sqlite3.DatabaseError, match="never replaced"):
            db.execute("INSERT OR REPLACE INTO rate_card (version, currency, rates, saved_at) VALUES (1, 'x', '[]', 'now')")
        assert db.execute("SELECT currency FROM rate_card WHERE version = 1").fetchone() == ("units",)
    finally:
        db.close()


def test_an_older_database_gets_the_replace_trigger_at_start(site: Path, tmp_path: Path) -> None:
    # A database made before the trigger existed: the rate card table and its two first triggers only.
    path = tmp_path / "older.db"
    db = sqlite3.connect(path)
    db.executescript("""
        CREATE TABLE rate_card (version INTEGER PRIMARY KEY, currency TEXT NOT NULL, rates TEXT NOT NULL,
                                saved_at TEXT NOT NULL);
        CREATE TRIGGER rate_card_is_never_edited BEFORE UPDATE ON rate_card
        BEGIN SELECT RAISE(ABORT, 'a saved rate card is never edited'); END;
        CREATE TRIGGER rate_card_is_never_removed BEFORE DELETE ON rate_card
        BEGIN SELECT RAISE(ABORT, 'a saved rate card is never removed'); END;
        INSERT INTO rate_card VALUES (1, 'units', '[]', '2026-12-01T00:00:00Z');
    """)
    db.close()
    main.create_app(site, db_path=path, demo=False)
    db = sqlite3.connect(path)
    try:
        with pytest.raises(sqlite3.DatabaseError, match="never replaced"):
            db.execute("INSERT OR REPLACE INTO rate_card VALUES (1, 'x', '[]', 'now')")
        assert db.execute("SELECT currency FROM rate_card").fetchall() == [("units",)]
    finally:
        db.close()


def test_a_save_based_on_a_version_that_is_no_longer_the_newest_is_refused(fresh: tuple[str, int]) -> None:
    # Two pages open on version 1; the first saves version 2, then the second saves from version 1. Kept, it would
    # quietly undo version 2, so it is refused, naming version 2, and nothing is kept.
    assert call(fresh, "POST", "/api/rate-card", CARD)[0] == 201
    assert call(fresh, "POST", "/api/rate-card", {**CARD, "base_version": 1,
                                                   "rates": [{"level": None, "per_hour": 13}]})[0] == 201
    status, body = call(fresh, "POST", "/api/rate-card", {**CARD, "base_version": 1,
                                                           "rates": [{"level": None, "per_hour": 11}]})
    assert status == 409
    assert body["rate_card_stale"] == {"base_version": 1, "newest_version": 2}
    assert "version 2 is the newest" in body["detail"]
    # The same card as the newest, from an old page, is refused too: it was not edited from version 2.
    assert call(fresh, "POST", "/api/rate-card", {**CARD, "base_version": 1,
                                                   "rates": [{"level": None, "per_hour": 13}]})[0] == 409
    # A first card when one is already saved is based on no version, so it is refused the same way.
    assert call(fresh, "POST", "/api/rate-card", CARD)[1]["rate_card_stale"] == {"base_version": None,
                                                                                 "newest_version": 2}
    card = call(fresh, "GET", "/api/rate-card")[1]["card"]
    assert (card["version"], card["rates"]) == (2, [{"level": None, "per_hour": "13"}])


@pytest.mark.parametrize("base", ["missing", True, 0, "1", 1.0])
def test_a_save_must_name_the_version_it_was_edited_from(fresh: tuple[str, int], base: Any) -> None:
    body = {key: value for key, value in CARD.items() if key != "base_version"}
    if base != "missing":
        body["base_version"] = base
    status, answer = call(fresh, "POST", "/api/rate-card", body)
    assert status == 422
    assert answer["rate_card_refused"] == [{"input": "card", "index": None, "level": None, "reason": "malformed"}]
    assert call(fresh, "GET", "/api/rate-card") == (200, {"card": None})


def test_a_save_based_on_a_version_never_saved_is_not_found(fresh: tuple[str, int]) -> None:
    assert call(fresh, "POST", "/api/rate-card", {**CARD, "base_version": 3})[0] == 404
    assert call(fresh, "GET", "/api/rate-card") == (200, {"card": None})


def test_a_card_the_rules_do_not_allow_is_refused_by_name_and_nothing_is_kept(fresh: tuple[str, int]) -> None:
    status, body = call(fresh, "POST", "/api/rate-card", {"base_version": None, "currency": "x" * 41, "rates": [
        {"level": "A", "per_hour": None}, {"level": "B", "per_hour": -1}, {"level": "B", "per_hour": 3},
        {"level": "C", "per_hour": "7"}, {"level": " ", "per_hour": 1}]})
    assert status == 422
    assert body["rate_card_refused"] == [
        {"input": "currency", "index": None, "level": None, "reason": "too_long", "limit": 40},
        {"input": "per_hour", "index": 1, "level": "A", "reason": "blank"},
        {"input": "per_hour", "index": 2, "level": "B", "reason": "negative"},
        {"input": "level", "index": 3, "level": "B", "reason": "repeated"},
        {"input": "per_hour", "index": 4, "level": "C", "reason": "not_a_number"},
        {"input": "level", "index": 5, "level": None, "reason": "blank"},
    ]
    assert call(fresh, "GET", "/api/rate-card") == (200, {"card": None})


def test_the_cost_per_piece_comes_from_post_balance_minutes_at_each_level(fresh: tuple[str, int]) -> None:
    # Made up: station 1 makes 60 ÷ 0.5 = 120 an hour, station 2 60 ÷ 0.4 = 150, so the line makes 120 and its cycle
    # is 0.5 min; 2 people × 0.5 = 1 post-balance minute per piece, 0.5 at no grade and 0.5 at B. At 12 and 9 an hour:
    # 0.5 × 12 ÷ 60 + 0.5 × 9 ÷ 60 = 0.1 + 0.075 = 0.175, shown 0.18; for 1000 pieces 175.00, from the exact value.
    call(fresh, "POST", "/api/rate-card", CARD)
    status, body = call(fresh, "POST", "/api/cost", two_stations(fresh))
    assert status == 200
    assert body["line"] == {"per_hour": "120", "cycle_min": "0.5", "people": 2, "post_balance_min": "1"}
    assert body["levels"] == [{"level": None, "min": "0.5", "per_hour": "12.00", "cost_per_piece": "0.10"},
                              {"level": "B", "min": "0.5", "per_hour": "9.00", "cost_per_piece": "0.08"}]
    assert (body["reason"], body["missing"], body["volume_pieces"]) == (None, [], "1000")
    assert (body["cost_per_piece"], body["cost_per_piece_exact"], body["cost_for_volume"]) == ("0.18", "0.175", "175.00")
    assert body["card"]["version"] == 1


def test_an_operators_minutes_split_by_its_steps_levels_and_a_crew_counts_each_person(fresh: tuple[str, int]) -> None:
    # One operator, S1 0.3 min at A (100%) and S2 0.2 min at its rate: the line's cycle 0.5 min goes 0.3 to A and 0.2
    # to no grade. Then a crew of 2 on S1 in a station of its own: 3 people × 0.5 = 1.5 min, all at no grade.
    call(fresh, "POST", "/api/rate-card", first_card("", [{"level": None, "per_hour": 10}, {"level": "A", "per_hour": 12}]))
    ref = line(fresh, "cost-split", [step("S1", "manual", 0.3, []), step("S2", "manual", 0.2, ["S1"])])
    status, body = call(fresh, "POST", "/api/cost", {"sequence": ref, "scenario": SCENARIO, "stations": [["S1", "S2"]],
                                                     "skill": {"operators": [{"name": "Operator 1", "station": 1,
                                                                              "grades": {"S1": "A"}}]}})
    assert status == 200
    assert [(row["level"], row["min"]) for row in body["levels"]] == [(None, "0.2"), ("A", "0.3")]
    assert body["line"]["post_balance_min"] == "0.5"
    # 0.2 × 10 ÷ 60 + 0.3 × 12 ÷ 60 = 0.0333... + 0.06 = 0.09333..., shown 0.09; × 1000 = 93.33.
    assert (body["cost_per_piece"], body["cost_per_piece_exact"], body["cost_for_volume"]) == ("0.09", "7/75", "93.33")
    [operator] = body["operators"]
    assert operator["levels"] == [{"level": None, "level_min": "0.2", "min": "0.2"},
                                  {"level": "A", "level_min": "0.3", "min": "0.3"}]

    crewed = sequence("cost-crew", [step("S1", "manual", 0.5, []), step("S2", "manual", 0.4, ["S1"])], pf=0, md=0)
    crewed["operations"][0]["crew_size"] = 2
    assert call(fresh, "POST", "/api/sequences", crewed)[0] == 201
    status, body = call(fresh, "POST", "/api/cost", {"sequence": {"key": "cost-crew", "version": 1},
                                                     "scenario": SCENARIO, "stations": [["S1"], ["S2"]]})
    assert status == 200
    assert body["line"] == {"per_hour": "120", "cycle_min": "0.5", "people": 3, "post_balance_min": "1.5"}
    assert [(row["level"], row["min"], row["cost_per_piece"]) for row in body["levels"]] == [(None, "1.5", "0.25")]


def test_a_level_with_minutes_and_no_rate_is_named_and_no_cost_is_given(fresh: tuple[str, int]) -> None:
    call(fresh, "POST", "/api/rate-card", first_card("", [{"level": None, "per_hour": 12}]))
    status, body = call(fresh, "POST", "/api/cost", two_stations(fresh))
    assert status == 200
    assert (body["reason"], body["missing"], body["cost_per_piece"], body["cost_for_volume"]) == (
        "missing_rates", ["B"], None, None)


ROLES_MAY = [("reader", False), ("creator", False), ("poweruser", True), ("admin", True)]


@pytest.mark.parametrize(("role", "may"), ROLES_MAY)
def test_only_a_poweruser_or_an_admin_may_see_rates(role: str, may: bool) -> None:
    assert access.may_see_rates({"mode": "team", "role": role, "name": role}) is may
    assert access.may_see_rates(None) is False


def test_solo_mode_is_admin(fresh: tuple[str, int]) -> None:
    status, answer = call(fresh, "GET", "/api/session")
    assert (status, answer["mode"], answer["role"], answer["may"]["see_rates"]) == (200, "solo", "admin", True)


@pytest.mark.parametrize("role", ["reader", "creator"])
def test_a_session_that_may_not_see_rates_is_refused_and_nothing_is_kept(fresh: tuple[str, int], role: str) -> None:
    call(fresh, "POST", "/api/rate-card", CARD)
    request = two_stations(fresh)
    tokens = team_up(fresh)
    refused = {"detail": f"only a PowerUser or an Admin may do this; this session is a {access.NAMES[role]}"}
    for method, path, body in (("GET", "/api/rate-card", None), ("POST", "/api/rate-card", {**CARD, "currency": "x"}),
                               ("POST", "/api/cost", request)):
        status, answer = call(fresh, method, path, body, token=tokens[role])
        assert (status, answer) == (403, refused), path
    assert call(fresh, "GET", "/api/rate-card", token=tokens["poweruser"])[1]["card"]["currency"] == "units"


# What would show a rate or a cost in an answer: the card's made-up rates and currency, and the cost view's own fields.
RATE_MARKS = ("4321", "1234", "units", "cost_per_piece", "cost_for_volume", "post_balance", "rate_card")


@pytest.mark.parametrize(("role", "may"), ROLES_MAY)
def test_no_other_route_returns_a_rate(fresh: tuple[str, int], site: Path, tmp_path: Path, role: str,
                                       may: bool) -> None:
    # Only the rate card and cost routes return a rate or a cost, and the front door's exports carry the cost lines,
    # only for a session that may see rates. Every other route is called here, in team mode signed in as each role,
    # and none carries a rate or a cost, whether the role may call it or is refused; the check fails if a route is
    # added and not called here.
    assert call(fresh, "POST", "/api/rate-card", first_card("units", [{"level": None, "per_hour": 4321.5},
                                                                      {"level": "B", "per_hour": 1234.25}]))[0] == 201
    request = two_stations(fresh)
    ref = line(fresh, "cost-door", [step("S1", "manual", 0.5, []), step("S2", "manual", 0.4, ["S1"])], "released")
    door = {"sequence": ref, "people_present": 2, "scenario": {**SCENARIO, "demand_pieces": 100}}
    file = call(fresh, "POST", "/api/balance/file", request)[1]
    tokens = team_up(fresh)
    token = tokens[role]
    called = {("GET", "/api/health"), ("GET", "/api/session")}
    answers: dict[str, Any] = {
        "GET /api/health": call(fresh, "GET", "/api/health", token=token),
        "GET /api/session": call(fresh, "GET", "/api/session", token=token)[1]["role"],
    }
    for method, path, url, body in (
            ("GET", "/api/sequences", "/api/sequences", None),
            ("POST", "/api/sequences", "/api/sequences", sequence("cost-load", [step("S1", "manual", 0.5, [])], pf=0, md=0)),
            ("GET", "/api/sequences/{key}/{version}", "/api/sequences/cost-two/1", None),
            ("POST", "/api/samples", "/api/samples", b""),
            ("POST", "/api/takt", "/api/takt", SCENARIO),
            ("POST", "/api/balance", "/api/balance", request),
            ("POST", "/api/balance/stations", "/api/balance/stations", request),
            ("POST", "/api/balance/file", "/api/balance/file", request),
            ("POST", "/api/balance/file/read", "/api/balance/file/read?key=cost-two&version=1",
             json.dumps(file).encode()),
            ("POST", "/api/front-door", "/api/front-door", door),
            ("POST", "/api/handoff/compare", "/api/handoff/compare", {**request, "file": HANDOFF}),
            ("GET", "/api/accounts", "/api/accounts", None)):
        status, answer = call(fresh, method, url, body, token=token)
        allowed = access.allows({"role": role}, method, path)
        made = (method, path) in {("POST", "/api/sequences"), ("POST", "/api/samples")}
        assert status == ((201 if made else 200) if allowed else 403), path
        called.add((method, path))
        answers[f"{method} {path}"] = answer
    for name, answer in answers.items():
        text = answer.decode("utf-8", "replace") if isinstance(answer, bytes) else json.dumps(answer)
        assert not [mark for mark in RATE_MARKS if mark in text], name

    # The front door's exports, every kind in each language: the cost lines only for a role that may see rates.
    for kind in ("csv", "xlsx", "pdf"):
        for lang in ("en", "es"):
            shown = export_text(front_export(fresh, ref, kind, lang, token), kind)
            words = WORDS[lang]
            carried = [mark for mark in ("4321", "units", words["card"], words["cost_piece"], words["cost_volume"],
                                         words["post_balance"]) if mark in shown]
            assert carried == (["4321", "units", words["card"], words["cost_piece"], words["cost_volume"],
                                words["post_balance"]] if may else []), (kind, lang)
    called.add(("GET", "/api/front-door/export/{kind}"))

    # Every route of the app is called above, or is one of the rate card and cost routes, which refuse such a role, or
    # one of the account routes, which answer a session or an account and nothing else (tests/test_team.py).
    app = main.create_app(site, db_path=tmp_path / "routes.db")
    routes = {(method, route.path) for route in app.routes if isinstance(route, APIRoute) for method in route.methods}
    assert routes - called == {("GET", "/api/rate-card"), ("POST", "/api/rate-card"), ("POST", "/api/cost"),
                               ("POST", "/api/session"), ("DELETE", "/api/session"), ("PUT", "/api/team"),
                               ("POST", "/api/accounts"), ("PUT", "/api/accounts/{account_id}"),
                               ("PUT", "/api/accounts/{account_id}/password")}


def test_the_public_demo_shows_placeholder_rates_and_keeps_no_card(demo: tuple[str, int], tmp_path: Path) -> None:
    status, body = call(demo, "GET", "/api/rate-card")
    assert status == 200
    assert body["card"] == {"version": None, "currency": "", "rates": costing.PLACEHOLDER_RATES, "saved_at": None,
                            "placeholder": True}
    status, refused = call(demo, "POST", "/api/rate-card", CARD)
    assert status == 403
    assert "placeholders" in refused["detail"]
    status, priced = call(demo, "POST", "/api/cost", two_stations(demo))
    assert status == 200
    assert priced["card"]["placeholder"] is True
    # Placeholders 10 at no grade and 9 at B: 0.5 × 10 ÷ 60 + 0.5 × 9 ÷ 60 = 0.158333..., shown 0.16.
    assert (priced["cost_per_piece"], priced["cost_for_volume"]) == ("0.16", "158.33")
    # Nothing is kept: the demo does not even open the database file it was given.
    assert not (tmp_path / "demo.db").exists()
    assert call(demo, "GET", "/api/rate-card")[1]["card"]["placeholder"] is True


# Exports of a front-door answer: the cost lines go only to a session that may see rates, and are absent otherwise.

def front_export(server: tuple[str, int], ref: dict[str, Any], kind: str, lang: str, token: str | None = None) -> bytes:
    # Demand 100 in 60 min: a target cycle of 0.6 min, which S1 0.5 and S2 0.4 each stay within, one station each.
    query = urlencode({"key": ref["key"], "version": 1, "people_present": 2, **SCENARIO, "demand_pieces": 100,
                       "lang": lang})
    status, body = call(server, "GET", f"/api/front-door/export/{kind}?{query}", token=token)
    assert status == 200
    return body if isinstance(body, bytes) else json.dumps(body).encode()


def export_text(raw: bytes, kind: str) -> str:
    if kind == "csv":
        return "\n".join(",".join(row) for row in csv.reader(io.StringIO(raw.decode("utf-8-sig"))))
    if kind == "xlsx":
        sheet = load_workbook(io.BytesIO(raw)).active
        return "\n".join(",".join("" if cell.value is None else str(cell.value) for cell in row) for row in sheet.iter_rows())
    return "\n".join(pdf_text(raw))


@pytest.mark.parametrize("lang", ["en", "es"])
@pytest.mark.parametrize("kind", ["csv", "xlsx", "pdf"])
def test_exports_carry_costs_only_for_a_session_that_may_see_rates(fresh: tuple[str, int], kind: str, lang: str) -> None:
    words = WORDS[lang]
    call(fresh, "POST", "/api/rate-card", first_card("units", [{"level": None, "per_hour": 12}]))
    # Released, so the front door answers for it: S1 0.5 and S2 0.4 min, one operator at 100% at each.
    ref = line(fresh, "cost-front", [step("S1", "manual", 0.5, []), step("S2", "manual", 0.4, ["S1"])], "released")
    mark = (lambda text: text.replace(".", ",")) if kind == "pdf" and lang == "es" else (lambda text: text)
    shown = export_text(front_export(fresh, ref, kind, lang), kind)
    # 2 people × 0.5 min = 1 min at no grade; 1 × 12 ÷ 60 = 0.20 a piece, 20.00 for 100.
    assert words["card_version"].format(n=1) in shown
    assert words["cost_piece"] in shown and words["cost_volume"] in shown
    if kind == "xlsx":
        assert f"{words['cost_piece']},0.2," in shown and f"{words['cost_volume']},20," in shown
    else:
        assert mark("0.20") in shown and mark("20.00") in shown
    tokens = team_up(fresh)
    assert export_text(front_export(fresh, ref, kind, lang, tokens["poweruser"]), kind) == shown
    for role in ("creator", "reader"):
        hidden = export_text(front_export(fresh, ref, kind, lang, tokens[role]), kind)
        for label in (words["card"], words["currency"], words["cost_piece"], words["cost_volume"],
                      words["post_balance"], "units"):
            assert label not in hidden, (role, label)
        assert words["takt"] in hidden


def test_an_export_names_placeholder_rates_in_the_demo(demo: tuple[str, int]) -> None:
    ref = line(demo, "cost-demo", [step("S1", "manual", 0.5, [])], "released")
    for lang in ("en", "es"):
        assert WORDS[lang]["card_placeholder"] in export_text(front_export(demo, ref, "csv", lang), "csv")
