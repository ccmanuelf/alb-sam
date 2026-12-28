"""The hosted public demo, nothing kept (SPEC D1; app/demo.py), through the real wiring: a real server on 127.0.0.1,
HTTP with the headers a browser and a hosting service's proxy would send, each visitor's copy in SQLite.

Each visitor is a small client that keeps the demo's visitor cookie the way a browser does: it sends back the token
the last answer set. A remote visitor is sent with X-Forwarded-For, which uvicorn trusts from 127.0.0.1, as in
tests/test_gate.py.
"""

import json
import time
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import pytest

from app import access, demo
from app.main import create_app
from app.samples import KEYS
from app.sequence_file import MAX_FILE_BYTES
from tests.conftest import running
from tests.test_balance import sequence, step
from tests.test_front_door import BASIC, SHIFT
from tests.test_guide import LOCALES
from tests.test_team import Answer, send

HOST = "demo.example"
REMOTE = {"host": HOST, "x-forwarded-for": "203.0.113.5"}
PAGE = {**REMOTE, "origin": f"http://{HOST}", "sec-fetch-site": "same-origin"}
SCENARIO = {"shift_min": 480, "breaks_min": 40, "downtime_min": 0, "demand_pieces": 85, "efficiency_pct": 85,
            "bundle_pieces": 12}
SAMPLES = sorted(KEYS)


def set_token(answer: Answer) -> str | None:
    """The visitor token an answer's cookie sets, if any."""
    for header in answer.headers.get_all("set-cookie") or []:
        name, _, rest = header.partition("=")
        if name == demo.COOKIE:
            return rest.split(";")[0]
    return None


def set_cookie(answer: Answer) -> str:
    return next(header for header in answer.headers.get_all("set-cookie") or [] if header.startswith(demo.COOKIE))


class Visitor:
    """One browser on the demo: it keeps the visitor token the demo sets and sends it back."""

    def __init__(self, server: tuple[str, int]):
        self.server = server
        self.token: str | None = None

    def send(self, method: str, path: str, body: Any = None, headers: dict[str, str] | None = None) -> Answer:
        sent = {**PAGE, **(headers or {})}
        if self.token is not None:
            sent["cookie"] = f"{demo.COOKIE}={self.token}"
        answer = send(self.server, method, path, body, headers=sent)
        self.token = set_token(answer) or self.token
        return answer

    def keys(self) -> list[str]:
        answer = self.send("GET", "/api/sequences")
        assert answer.status == 200, answer.text
        return sorted(row["key"] for row in answer.json)


def own_line(visitor: Visitor, key: str) -> None:
    """A sequence of the visitor's own, loaded on their copy."""
    data = sequence(key, [step("S1", "manual", 0.5, []), step("S2", "manual", 0.4, ["S1"])], pf=0, md=0)
    answer = visitor.send("POST", "/api/sequences", json.dumps(data).encode())
    assert answer.status == 201, answer.text


def copies(root: Path) -> list[Path]:
    """The visitor copies on disk: the files in the demo's one folder under root, but the install's own."""
    (folder,) = list(root.iterdir())
    return sorted(path for path in folder.iterdir() if path.name != "install.db")


@contextmanager
def demo_app(site: Path, root: Path, **options: Any) -> Iterator[tuple[str, int]]:
    root.mkdir(exist_ok=True)
    with running(create_app(site, db_path=root.parent / "never.db", demo=True, demo_root=root, **options)) as server:
        yield server


@pytest.fixture
def hosted(site: Path, tmp_path: Path) -> Iterator[tuple[str, int]]:
    with demo_app(site, tmp_path / "copies") as server:
        yield server


def test_each_visitor_sees_only_their_own_sequences_and_scenarios(hosted: tuple[str, int]) -> None:
    one, two = Visitor(hosted), Visitor(hosted)
    own_line(one, "visitor-one-line")
    own_line(two, "visitor-two-line")
    assert one.keys() == sorted([*SAMPLES, "visitor-one-line"])
    assert two.keys() == sorted([*SAMPLES, "visitor-two-line"])
    assert one.token != two.token
    # The other visitor's sequence is not there to open, balance or answer for.
    ref = {"key": "visitor-one-line", "version": 1}
    assert one.send("GET", "/api/sequences/visitor-one-line/1").status == 200
    assert two.send("GET", "/api/sequences/visitor-one-line/1").status == 404
    assert one.send("POST", "/api/balance", {"sequence": ref, "scenario": SCENARIO}).status == 200
    assert two.send("POST", "/api/balance", {"sequence": ref, "scenario": SCENARIO}).status == 404


def test_a_new_visitor_gets_the_two_samples_released_and_the_front_door_answers_at_once(hosted: tuple[str, int]) -> None:
    visitor = Visitor(hosted)
    # The very first call, with no cookie yet, is the front door's: the copy it makes already holds the samples.
    answer = visitor.send("POST", "/api/front-door", {"sequence": BASIC, "scenario": {**SHIFT, "demand_pieces": 800},
                                                      "people_present": 12})
    assert answer.status == 200, answer.text
    assert answer.json["target"]["people"] == 12
    assert visitor.token is not None
    rows = visitor.send("GET", "/api/sequences").json
    assert sorted((row["key"], row["status"]) for row in rows) == [(key, "released") for key in SAMPLES]
    # The samples are already loaded, so asking for them again loads none.
    assert visitor.send("POST", "/api/samples").json == {"loaded": [], "present": list(KEYS)}


def test_the_visitor_cookie_is_httponly_strict_and_secure_over_https(hosted: tuple[str, int]) -> None:
    plain = set_cookie(Visitor(hosted).send("GET", "/api/session"))
    assert "HttpOnly" in plain and "SameSite=Strict" in plain
    assert "Secure" not in plain
    # Behind a hosting service's proxy, the scheme the browser used comes in X-Forwarded-Proto.
    behind = set_cookie(Visitor(hosted).send("GET", "/api/session", headers={"x-forwarded-proto": "https"}))
    assert "Secure" in behind
    # Its token is long and random; the file of the copy is not named by it.
    visitor = Visitor(hosted)
    visitor.send("GET", "/api/session")
    assert visitor.token is not None and len(visitor.token) >= 40


def test_the_health_check_and_the_page_make_no_copy(hosted: tuple[str, int], tmp_path: Path) -> None:
    for path in ("/api/health", "/", "/assets/app.js"):
        answer = send(hosted, "GET", path, headers=REMOTE)
        assert answer.status == 200, path
        assert set_token(answer) is None, path
    assert copies(tmp_path / "copies") == []


def test_an_idle_copy_is_discarded_and_the_visitor_starts_fresh_and_is_told(site: Path, tmp_path: Path) -> None:
    root = tmp_path / "copies"
    with demo_app(site, root, demo_idle_seconds=0.5) as server:
        visitor = Visitor(server)
        own_line(visitor, "left-idle")
        old = visitor.token
        assert len(copies(root)) == 1
        time.sleep(1.0)
        # A download (a link the page follows) gets the fresh copy too, but the page does not read it, so it is told
        # again on the page's next call.
        download = visitor.send("GET", "/api/sequences/sample-basic-t-shirt/1", headers={"sec-fetch-dest": "document"})
        assert download.status == 200
        assert download.headers.get(demo.FRESH_HEADER) == "1"
        assert visitor.token != old
        answer = visitor.send("GET", "/api/sequences")
        assert answer.headers.get(demo.FRESH_HEADER) == "1"
        assert sorted(row["key"] for row in answer.json) == SAMPLES
        # Told once: the next call is plain, and the discarded copy's file is gone.
        assert visitor.send("GET", "/api/sequences").headers.get(demo.FRESH_HEADER) is None
        assert len(copies(root)) == 1
        # A request still sent with the discarded token, as a page sends several at once, gets that same fresh copy.
        stale = send(server, "GET", "/api/sequences", headers={**PAGE, "cookie": f"{demo.COOKIE}={old}"})
        assert set_token(stale) == visitor.token
        assert len(copies(root)) == 1


def test_a_first_visit_is_not_told_its_copy_is_fresh(hosted: tuple[str, int]) -> None:
    assert Visitor(hosted).send("GET", "/api/session").headers.get(demo.FRESH_HEADER) is None


def test_a_copy_only_read_goes_after_its_short_idle_time_and_its_visitor_is_not_told(site: Path,
                                                                                    tmp_path: Path) -> None:
    root = tmp_path / "copies"
    with demo_app(site, root, demo_idle_seconds=60, demo_read_only_idle_seconds=0.5) as server:
        reader, worker = Visitor(server), Visitor(server)
        # Worked out and answered, never kept: a balance is a read, so the copy has no changes.
        ref = {"key": BASIC["key"], "version": 1}
        assert reader.send("POST", "/api/balance", {"sequence": ref, "scenario": SCENARIO}).status == 200
        own_line(worker, "worker-line")
        old = reader.token
        time.sleep(1.0)
        answer = reader.send("GET", "/api/sequences")
        assert reader.token != old
        # Nothing was lost, so the page is not told; the copy with changes is kept for its longer idle time.
        assert answer.headers.get(demo.FRESH_HEADER) is None
        assert worker.keys() == sorted([*SAMPLES, "worker-line"])
        assert len(copies(root)) == 2


def test_at_the_cap_a_copy_only_read_makes_room_and_a_flood_with_no_cookie_pushes_out_no_ones_work(
        site: Path, tmp_path: Path) -> None:
    root = tmp_path / "copies"
    with demo_app(site, root, demo_cap=3) as server:
        first, reader = Visitor(server), Visitor(server)
        own_line(first, "first-line")
        reader.keys()
        # A script sending requests with no cookie: each makes a copy, and only copies only read make room for it.
        for _ in range(20):
            assert send(server, "GET", "/api/sequences", headers=PAGE).status == 200
        assert len(copies(root)) == 3
        # The copy with changes, used longest ago, is still there; the one only read went.
        answer = first.send("GET", "/api/sequences")
        assert answer.headers.get(demo.FRESH_HEADER) is None
        assert sorted(row["key"] for row in answer.json) == sorted([*SAMPLES, "first-line"])
        old = reader.token
        reader.keys()
        assert reader.token != old


def test_at_the_cap_with_every_copy_changed_the_demo_is_full_rather_than_discard_one(site: Path,
                                                                                    tmp_path: Path) -> None:
    root = tmp_path / "copies"
    with demo_app(site, root, demo_cap=2) as server:
        first, second, third = Visitor(server), Visitor(server), Visitor(server)
        own_line(first, "first-line")
        own_line(second, "second-line")
        answer = third.send("GET", "/api/sequences")
        assert (answer.status, answer.json) == (503, {"detail": demo.FULL_MESSAGE, "demo_full": True})
        assert answer.headers.get("retry-after") == str(demo.READ_ONLY_IDLE_SECONDS)
        assert set_token(answer) is None
        assert len(copies(root)) == 2
        assert first.keys() == sorted([*SAMPLES, "first-line"])
        assert second.keys() == sorted([*SAMPLES, "second-line"])


def test_a_copy_refuses_a_write_past_its_size_limit(site: Path, tmp_path: Path) -> None:
    with demo_app(site, tmp_path / "copies", demo_copy_bytes=256 * 1024) as server:
        visitor = Visitor(server)
        own_line(visitor, "small-line")
        # About 320 KB of steps, within the reader's 5 MB, past this copy's 256 KB.
        steps = [step(f"S{i}", "manual", 0.1, [f"S{i - 1}"] if i > 1 else []) for i in range(1, 1501)]
        answer = visitor.send("POST", "/api/sequences", json.dumps(sequence("big-line", steps, pf=0, md=0)).encode())
        assert answer.status == 507, answer.text
        assert answer.json["detail"].startswith("this copy of the public demo is full: it holds at most 256 KB")
        # Nothing of it is kept, and what was there still answers.
        assert visitor.keys() == sorted([*SAMPLES, "small-line"])
        assert visitor.send("GET", "/api/sequences/small-line/1").status == 200


def test_the_size_limit_is_50_mb_and_the_short_idle_time_2_minutes() -> None:
    assert (demo.MAX_COPY_BYTES, demo.READ_ONLY_IDLE_SECONDS) == (50 * 1024 * 1024, 2 * 60)
    # The reader's own limit fits ten times in a copy.
    assert demo.MAX_COPY_BYTES == 10 * MAX_FILE_BYTES


def test_a_token_the_demo_never_gave_names_no_copy(hosted: tuple[str, int]) -> None:
    planted = "planted-by-someone-else-0123456789abcdefghij"
    victim = Visitor(hosted)
    victim.token = planted
    own_line(victim, "victim-line")
    # The victim was given a token of the demo's own making, not the planted one.
    assert victim.token not in (None, planted)
    # Whoever planted it gets a copy of their own, never the victim's, then or later.
    for _ in range(2):
        answer = send(hosted, "GET", "/api/sequences", headers={**PAGE, "cookie": f"{demo.COOKIE}={planted}"})
        assert sorted(row["key"] for row in answer.json) == SAMPLES
        assert set_token(answer) not in (None, planted, victim.token)


def test_requests_at_once_with_a_discarded_token_share_one_fresh_copy_for_a_few_seconds(
        site: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(demo, "REPLACED_SECONDS", 1.0)
    root = tmp_path / "copies"
    with demo_app(site, root, demo_idle_seconds=0.5) as server:
        visitor = Visitor(server)
        own_line(visitor, "left-idle")
        old = visitor.token
        time.sleep(1.0)
        stale = {**PAGE, "cookie": f"{demo.COOKIE}={old}"}
        with ThreadPoolExecutor(8) as pool:
            answers = list(pool.map(lambda _: send(server, "GET", "/api/sequences", headers=stale), range(8)))
        assert all(answer.status == 200 for answer in answers)
        tokens = {set_token(answer) for answer in answers}
        assert len(tokens) == 1 and None not in tokens and old not in tokens
        assert len(copies(root)) == 1
        # Past those few seconds the discarded token names nothing: it gets a copy of its own, not the shared one.
        time.sleep(1.5)
        late = send(server, "GET", "/api/sequences", headers=stale)
        assert set_token(late) not in tokens | {None, old}


def test_the_demo_answers_a_public_host_which_a_solo_install_refuses(hosted: tuple[str, int], site: Path,
                                                                    tmp_path: Path) -> None:
    for method, path in (("GET", "/api/session"), ("GET", "/api/sequences"), ("GET", "/")):
        assert send(hosted, method, path, headers=REMOTE).status == 200, path
    assert send(hosted, "POST", "/api/samples", headers=PAGE).status == 200
    with running(create_app(site, db_path=tmp_path / "solo.db", demo=False)) as solo:
        for method, path in (("GET", "/api/session"), ("GET", "/api/sequences"), ("GET", "/")):
            assert send(solo, method, path, headers=REMOTE).status == 403, path
        refused = send(solo, "GET", "/api/sequences", headers={"host": HOST})
        assert (refused.status, refused.json) == (403, {"detail": "this install is in solo mode: open it at localhost, "
                                                                  "127.0.0.1 or [::1] on its own port"})


def test_the_demo_still_refuses_changes_from_another_site(hosted: tuple[str, int], tmp_path: Path) -> None:
    for headers, refused in (({"sec-fetch-site": "cross-site"}, "a change sent from another site is refused"),
                             ({"origin": "https://evil.example"}, "a change sent from another origin is refused"),
                             ({"origin": "null"}, "a change sent from another origin is refused"),
                             ({"origin": f"http://{HOST}:8443"}, "a change sent from another origin is refused")):
        for path in ("/api/samples", "/api/takt"):
            answer = send(hosted, "POST", path, SCENARIO, headers={**REMOTE, **headers})
            assert (answer.status, answer.json) == (403, {"detail": refused}), (headers, path)
    # Refused before any copy is made.
    assert copies(tmp_path / "copies") == []
    assert Visitor(hosted).send("POST", "/api/takt", SCENARIO).status == 200


def test_team_mode_sign_in_and_accounts_are_refused_in_the_demo(hosted: tuple[str, int]) -> None:
    visitor = Visitor(hosted)
    calls = {("POST", "/api/session"): {"name": "boss", "password": "boss-pass-phrase-1"},
             ("DELETE", "/api/session"): None,
             ("PUT", "/api/team"): {"on": True, "name": "boss", "password": "boss-pass-phrase-1"},
             ("GET", "/api/accounts"): None,
             ("POST", "/api/accounts"): {"name": "reader", "role": "reader", "password": "reader-pass-phrase-1"},
             ("PUT", "/api/accounts/1"): {"role": "admin"},
             ("PUT", "/api/accounts/1/password"): {"password": "another-pass-phrase-1"}}
    paths = {("PUT", "/api/accounts/1"): "/api/accounts/{account_id}",
             ("PUT", "/api/accounts/1/password"): "/api/accounts/{account_id}/password"}
    assert {(method, paths.get((method, path), path)) for method, path in calls} == set(access.DEMO_REFUSED)
    for (method, path), body in calls.items():
        answer = visitor.send(method, path, body)
        expected = access.DEMO_REFUSED[(method, paths.get((method, path), path))]
        assert (answer.status, answer.json) == (403, {"detail": expected}), (method, path)
    session = visitor.send("GET", "/api/session").json
    assert (session["mode"], session["role"], session["demo"]) == ("solo", "admin", True)


def test_placeholder_rates_stay_and_a_rate_card_save_is_still_refused(hosted: tuple[str, int]) -> None:
    visitor = Visitor(hosted)
    assert visitor.send("GET", "/api/rate-card").json["card"]["placeholder"] is True
    card = {"base_version": None, "currency": "units", "rates": [{"level": None, "per_hour": 12}]}
    answer = visitor.send("POST", "/api/rate-card", card)
    assert answer.status == 403
    assert "placeholders" in answer.json["detail"]
    assert visitor.send("GET", "/api/rate-card").json["card"]["placeholder"] is True


@pytest.mark.parametrize(("kind", "media"), [("csv", "text/csv"), ("pdf", "application/pdf"),
                                             ("xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")])
def test_the_exports_work_on_a_visitors_copy(hosted: tuple[str, int], kind: str, media: str) -> None:
    visitor = Visitor(hosted)
    query = urlencode({"key": BASIC["key"], "version": 1, "people_present": 12, **SHIFT, "demand_pieces": 800})
    answer = visitor.send("GET", f"/api/front-door/export/{kind}?{query}", headers={"sec-fetch-dest": "document"})
    assert answer.status == 200, answer.text
    assert answer.headers.get("content-type", "").startswith(media)
    assert answer.headers.get("content-disposition") == f'attachment; filename="front-door-{BASIC["key"]}-v1.{kind}"'


def test_nothing_is_kept_once_the_demo_stops(site: Path, tmp_path: Path) -> None:
    root = tmp_path / "copies"
    with demo_app(site, root) as server:
        own_line(Visitor(server), "gone-at-stop")
        assert len(copies(root)) == 1
    assert list(root.iterdir()) == []
    assert not (tmp_path / "never.db").exists()


@pytest.mark.parametrize("language", ["en", "es"])
def test_the_page_and_the_guide_name_the_demos_idle_times_cap_and_size_limit(language: str) -> None:
    # The page's notice and the guide are static text, so this holds them to the two engineering choices in app/demo.py.
    words = json.loads((LOCALES / f"{language}.json").read_text(encoding="utf-8"))
    minutes = f"{demo.IDLE_SECONDS // 60} {'minutes' if language == 'en' else 'minutos'}"
    cap = f"{demo.MAX_VISITORS} {'copies' if language == 'en' else 'copias'}"
    short = f"{demo.READ_ONLY_IDLE_SECONDS // 60} {'minutes' if language == 'en' else 'minutos'}"
    size = f"{demo.MAX_COPY_BYTES // (1024 * 1024)} MB"
    guide = words["guide"]["sections"]["demo"]["body"]["copy"]
    assert minutes in words["demo"]["fresh"]
    for named in (minutes, cap, short, size):
        assert named in guide, named
    assert words["demo"]["full"]
