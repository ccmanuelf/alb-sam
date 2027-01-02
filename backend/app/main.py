"""The backend: the sequence API, and the built frontend served as static files."""

import json
import os
import tempfile
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Literal

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse, Response
from fastapi.routing import APIRoute
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool
from starlette.routing import Mount

from app import access, balance_file, costing, demo as demo_copies, exports, front_door, handoff, samples
from app.accounts import COOKIE, Accounts
from app.accounts import Refused as AccountRefused
from app.balance import BadRequest, MoveRefused, propose, restation, restation_timed
from app.capacity import ActualRefused
from app.gate import Gate
from app.sequence_file import MAX_FILE_BYTES, SequenceFileError
from app.staffing import SkillRefused
from app.storage import Conflict, NotFound, StaleCard, Storage, _now
from app.storage import Full as StorageFull
from app.takt import Refused, takt

FRONTEND_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"
# The database file. ALB_SAM_DB moves it, as the browser tests do to start from an empty one.
DEFAULT_DB = Path(__file__).resolve().parents[1] / "data" / "alb-sam.db"
# Demo mode (SPEC D1, S7): set ALB_SAM_DEMO=1 for the hosted public demo. Each visitor then works on a private copy,
# made with the two samples and discarded when idle (app/demo.py); nothing is kept, ALB_SAM_DB is not read, and the
# install's own settings live in a temporary file beside the copies. The gate answers any client by any Host
# (app/gate.py); team mode, sign-in and accounts are refused (app/access.py, DEMO_REFUSED). The cost view shows
# placeholder rates, labelled as placeholders on the page and in the exports, and a rate card is never kept; a real
# install starts with no card.
DEMO_ENV = "ALB_SAM_DEMO"
# Who may call each route is app/access.py's one table, checked before every route by the guard below; who sees rates
# and costs is its entry for the rate card (access.may_see_rates). Who is calling: in solo mode, the default, the one
# user on this machine, who is Admin, with no sign-in; in team mode the account signed in by its session's cookie, or
# no one (app/accounts.py). This follows the Sequence builder's backend/app/main.py (main 621b14c) for the guard, the
# session and account routes and the startup route check; what differs is ALB_SAM_DB and the demo flag's name, no
# engineer switch, and the session's answer saying whether this is the public demo, which offers no team mode.
# How much of a JSON body the account routes read: a name, a role and a password fit many times over.
MAX_ACCOUNT_BODY = 16 * 1024
# How much of a comparison with a calculator's hand-off file is read: the file's text, at most the reader's limit, once
# written as a JSON string (its quotes escaped), and the balance beside it.
MAX_HANDOFF_BODY = 3 * MAX_FILE_BYTES


class RequestRefused(ValueError):
    """A route's JSON body was refused before the route read it (json_body, in create_app). Each item names why."""

    def __init__(self, problems: list[dict[str, Any]]):
        super().__init__("; ".join(f"{p['field']}: {p['reason']}" for p in problems))
        self.problems = problems


def create_app(frontend_dist: Path = FRONTEND_DIST, db_path: Path | None = None, demo: bool | None = None,
               session_seconds: float | None = None, first_wait_seconds: float | None = None,
               demo_idle_seconds: float = demo_copies.IDLE_SECONDS, demo_cap: int = demo_copies.MAX_VISITORS,
               demo_root: Path | None = None,
               demo_read_only_idle_seconds: float = demo_copies.READ_ONLY_IDLE_SECONDS,
               demo_copy_bytes: int = demo_copies.MAX_COPY_BYTES) -> FastAPI:
    """The app. In demo mode db_path is not read: every visitor's copy, and the install's own settings, are temporary
    files in a new folder under demo_root (the system's temporary folder when None), removed when the app stops."""
    if demo is None:
        demo = os.environ.get(DEMO_ENV) == "1"
    copies = (demo_copies.Visitors(Path(tempfile.mkdtemp(prefix="alb-sam-demo-", dir=demo_root)), demo_idle_seconds,
                                   demo_cap, read_only_idle_seconds=demo_read_only_idle_seconds,
                                   copy_bytes=demo_copy_bytes) if demo else None)
    storage = Storage(copies.folder / "install.db" if copies else
                      db_path or Path(os.environ.get("ALB_SAM_DB") or DEFAULT_DB))
    accounts = Accounts(storage.path, **{name: value for name, value in (("session_seconds", session_seconds),
                                                                         ("first_wait_seconds", first_wait_seconds))
                                         if value is not None})

    def store() -> Storage:
        """Where this request's sequences are: in the public demo the visitor's own copy, else the install's database."""
        return demo_copies.current() if copies else storage

    def current_session(request: Request) -> dict[str, Any] | None:
        """Who is using the app: in solo mode its one user, Admin; in team mode the account the session cookie names
        while its session lasts, or None before anyone signs in. The public demo is always in solo mode."""
        if demo or not accounts.team_mode():
            return {"mode": "solo", "role": "admin", "name": None}
        return accounts.current(request.cookies.get(COOKIE))

    def guard(request: Request) -> None:
        """Every route's check, before it runs: the permission table's entry for its method and path (app/access.py)."""
        session = current_session(request)
        request.state.session = session
        why = access.refusal(session, request.method, request.scope["route"].path, demo)
        if why is not None:
            raise HTTPException(status_code=why[0], detail=why[1])

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        # The demo's copies go with the app: its folder is removed when the server stops.
        try:
            yield
        finally:
            if copies:
                copies.close()

    # No /docs, /redoc or /openapi.json: nothing in the page calls them (no orphans).
    # Telemetry off, every part of it, whatever the environment says (FASTAPI_OTEL_AUTO_CONFIGURE included): nothing the
    # app sees may leave the machine (SPEC › Where data goes).
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, dependencies=[Depends(guard)], lifespan=lifespan,
                  telemetry={"tracing": False, "metrics": False, "logs": False, "operation_spans": False,
                             "auto_configure": False})
    # In the public demo, each API call on the visitor's own copy (app/demo.py), inside the gate.
    if copies:
        app.add_middleware(copies.middleware)
    # Before any route or file: in solo mode only this machine, by localhost on the app's own port; in both modes no
    # change sent from another site or origin (app/gate.py). The public demo answers anyone, with the same refusals.
    app.add_middleware(Gate, team_mode=(lambda: False) if demo else accounts.team_mode, demo=demo)

    @app.exception_handler(SequenceFileError)
    def refused(_request: Any, exc: SequenceFileError) -> JSONResponse:
        return JSONResponse(status_code=422, content={"errors": exc.errors})

    @app.exception_handler(StorageFull)
    def full(_request: Any, exc: StorageFull) -> JSONResponse:
        # Only the public demo's copies have a size limit (app/demo.py, MAX_COPY_BYTES); nothing of the write is kept.
        size = exc.max_bytes / (1024 * 1024)
        limit = f"{size:g} MB" if size >= 1 else f"{exc.max_bytes // 1024} KB"
        return JSONResponse(status_code=507, content={
            "detail": f"this copy of the public demo is full: it holds at most {limit}, so nothing more is kept on it;"
                      " what is already loaded still opens and balances"})

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.exception_handler(AccountRefused)
    def account_refused(_request: Any, exc: AccountRefused) -> JSONResponse:
        headers = {"retry-after": str(int(exc.wait) + 1)} if exc.wait is not None else None
        return JSONResponse(status_code=exc.status, content={"detail": exc.message}, headers=headers)

    # Team mode (SPEC AC7; app/accounts.py): who is using the app, signing in and out, the Admin's accounts.

    def session_answer(session: dict[str, Any] | None) -> dict[str, Any]:
        """Who is using the app, as the page shows it, with what each of its controls may do (app/access.py, may)."""
        return {"mode": "team" if session is None else session["mode"], "signed_in": session is not None,
                "role": None if session is None else session["role"],
                "name": None if session is None else session["name"],
                "demo": demo, "may": access.may(session)}

    async def json_object(request: Request) -> dict[str, Any]:
        """An account route's body, read here rather than by the framework, whose refusal would echo what was sent,
        a password included."""
        # JSON only: a page on another site can't send that without the browser asking first, so it can't sign
        # anyone in or out of an account here.
        if (request.headers.get("content-type") or "").split(";")[0].strip().lower() != "application/json":
            raise AccountRefused(415, "send the body as application/json")
        raw = bytearray()
        async for chunk in request.stream():
            raw.extend(chunk)
            if len(raw) > MAX_ACCOUNT_BODY:
                raise AccountRefused(413, "the body is too large")
        try:
            body = json.loads(raw)
        except ValueError:
            raise AccountRefused(422, "send a JSON object") from None
        if not isinstance(body, dict):
            raise AccountRefused(422, "send a JSON object")
        return body

    def signed_in(request: Request, token: str, answer: dict[str, Any]) -> JSONResponse:
        """An answer that starts a session: its token only in an HttpOnly, SameSite=Strict cookie, Secure over https,
        never in the answer's body."""
        response = JSONResponse(content=answer)
        response.set_cookie(COOKIE, token, max_age=int(accounts.session_seconds), path="/", httponly=True,
                            samesite="strict", secure=request.url.scheme == "https")
        return response

    def signed_out(answer: dict[str, Any]) -> JSONResponse:
        response = JSONResponse(content=answer)
        response.delete_cookie(COOKIE, path="/", httponly=True, samesite="strict")
        return response

    @app.get("/api/session")
    def session(request: Request) -> dict[str, Any]:
        return session_answer(request.state.session)

    @app.post("/api/session")
    async def sign_in(request: Request) -> JSONResponse:
        body = await json_object(request)
        # Hashing takes a moment: off the event loop, so other requests go on meanwhile.
        # Wrong passwords are counted per name and client address (app/accounts.py).
        address = request.client.host if request.client else "unknown"
        token = await run_in_threadpool(accounts.sign_in, body.get("name"), body.get("password"), address)
        return signed_in(request, token, session_answer(accounts.current(token)))

    @app.delete("/api/session")
    def sign_out(request: Request) -> JSONResponse:
        accounts.sign_out(request.cookies.get(COOKIE))
        return signed_out(session_answer(current_session(request) if not accounts.team_mode() else None))

    @app.put("/api/team")
    async def team(request: Request) -> JSONResponse:
        # Team mode on, with the Admin's own account named first, or off again (the Admin's). The demo stays solo: the
        # guard refuses this route there (app/access.py, DEMO_REFUSED).
        body = await json_object(request)
        on = body.get("on")
        if not isinstance(on, bool):
            raise AccountRefused(422, 'send {"on": true, "name": …, "password": …} or {"on": false}')
        if not on:
            if not accounts.team_mode():
                raise AccountRefused(409, "team mode is already off")
            accounts.turn_off()
            return signed_out(session_answer({"mode": "solo", "role": "admin", "name": None}))
        token = await run_in_threadpool(accounts.turn_on, body.get("name"), body.get("password"))
        return signed_in(request, token, session_answer(accounts.current(token)))

    @app.get("/api/accounts")
    def account_list() -> list[dict[str, Any]]:
        return accounts.accounts()

    @app.post("/api/accounts", status_code=201)
    async def new_account(request: Request) -> JSONResponse:
        body = await json_object(request)
        return JSONResponse(status_code=201,
                            content=await run_in_threadpool(accounts.create, body.get("name"), body.get("role"),
                                                            body.get("password")))

    @app.put("/api/accounts/{account_id}")
    async def change_account(account_id: int, request: Request) -> dict[str, Any]:
        # An account's role, or its being disabled or enabled again; never removed, so its history stays.
        body = await json_object(request)
        if set(body) - {"role", "disabled"}:
            raise AccountRefused(422, 'send "role", "disabled" or both')
        return accounts.update(account_id, body.get("role"), body.get("disabled"))

    @app.put("/api/accounts/{account_id}/password")
    async def reset_password(account_id: int, request: Request) -> dict[str, Any]:
        body = await json_object(request)
        return await run_in_threadpool(accounts.reset_password, account_id, body.get("password"))

    @app.get("/api/sequences")
    def sequences() -> list[dict[str, Any]]:
        return store().sequences()

    @app.post("/api/sequences")
    async def load(request: Request) -> JSONResponse:
        # The body is the file's text, as the page read it from the chosen file. It is read up to one byte past the
        # reader's limit, so a larger body is refused without being held whole.
        body = bytearray()
        async for chunk in request.stream():
            body += chunk
            if len(body) > MAX_FILE_BYTES:
                raise SequenceFileError([f"file: larger than {MAX_FILE_BYTES // (1024 * 1024)} MB"])
        try:
            text = bytes(body).decode("utf-8")
        except UnicodeDecodeError as exc:
            raise SequenceFileError([f"file: not UTF-8 text (byte {exc.start})"]) from exc
        try:
            data, new = store().load(text)
        except Conflict as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return JSONResponse(status_code=201 if new else 200, content=data)

    @app.get("/api/sequences/{key}/{version}")
    def sequence(key: str, version: int) -> Response:
        try:
            text = store().file(key, version)
        except NotFound as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return Response(content=text, media_type="application/json")

    async def json_body(request: Request) -> Any:
        """A route's JSON request body, read here for every route that takes one (the account routes, the hand-off
        comparison and the file routes read theirs their own way). It is read up to the file reader's limit, so a larger body is refused without being held whole,
        and its nesting is held to the balance file's own limit (balance_file.too_deep), so a body nested past Python's
        recursion limit is refused by name rather than failing the route. NaN and the like still reach the route,
        which refuses them by input, as before."""
        body = bytearray()
        async for chunk in request.stream():
            body += chunk
            if len(body) > MAX_FILE_BYTES:
                raise RequestRefused([{"field": "request", "reason": "too_large",
                                       "limit_mb": MAX_FILE_BYTES // (1024 * 1024)}])
        deep = RequestRefused([{"field": "request", "reason": "too_deep", "limit": balance_file.MAX_DEPTH}])
        try:
            data = json.loads(bytes(body))
        except RecursionError:
            raise deep from None
        except ValueError:
            raise RequestRefused([{"field": "request", "reason": "not_json"}]) from None
        if balance_file.too_deep(data):
            raise deep
        return data

    @app.exception_handler(RequestRefused)
    def request_refused(_request: Any, exc: RequestRefused) -> JSONResponse:
        return JSONResponse(status_code=422, content={"request_refused": exc.problems})

    @app.post("/api/takt")
    async def takt_line(request: Request) -> dict[str, Any]:
        # A scenario is worked out and answered, not kept: nothing here writes to the database.
        return takt(await json_body(request))

    def stored(key: str, version: int) -> str:
        try:
            return store().file(key, version)
        except NotFound as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/balance")
    async def balance(request: Request) -> dict[str, Any]:
        # Stations proposed for a loaded sequence against its scenario's target cycle, with the page's operators and
        # grades when it sends them, their people, the line's machines and its capacity, with the actual result's
        # efficiencies when it sends one. Nothing is kept.
        return propose(await json_body(request), stored)

    @app.post("/api/balance/stations")
    async def balance_stations(request: Request) -> dict[str, Any]:
        # The page's current stations worked out again, after a hand move when the request carries one. Nothing is kept.
        return restation(await json_body(request), stored)

    @app.exception_handler(BadRequest)
    def balance_refused(_request: Any, exc: BadRequest) -> JSONResponse:
        return JSONResponse(status_code=422, content={"errors": exc.errors})

    @app.exception_handler(MoveRefused)
    def move_refused(_request: Any, exc: MoveRefused) -> JSONResponse:
        return JSONResponse(status_code=422, content={"move_refused": exc.problems})

    @app.exception_handler(SkillRefused)
    def skill_refused(_request: Any, exc: SkillRefused) -> JSONResponse:
        return JSONResponse(status_code=422, content={"skill_refused": exc.problems})

    @app.exception_handler(ActualRefused)
    def actual_refused(_request: Any, exc: ActualRefused) -> JSONResponse:
        return JSONResponse(status_code=422, content={"actual_refused": exc.problems})

    @app.exception_handler(Refused)
    def scenario_refused(_request: Any, exc: Refused) -> JSONResponse:
        return JSONResponse(status_code=422, content={"refused": exc.problems})

    async def file_body(request: Request, refused: type[ValueError]) -> str:
        # A file's text, as the page read it from the chosen file, up to one byte past the reader's limit, so a larger
        # body is refused without being held whole; refused as `refused` names.
        body = bytearray()
        async for chunk in request.stream():
            body += chunk
            if len(body) > MAX_FILE_BYTES:
                raise refused([{"field": "file", "reason": "file_too_large", "limit_mb": MAX_FILE_BYTES // (1024 * 1024)}])
        try:
            return bytes(body).decode("utf-8")
        except UnicodeDecodeError as exc:
            raise refused([{"field": "file", "reason": "not_utf8", "byte": exc.start}]) from exc

    @app.post("/api/balance/file")
    async def write_balance_file(request: Request) -> JSONResponse:
        # The balance file for the page's balance, worked out again here, to download. Nothing is kept.
        data = balance_file.export(await json_body(request), stored, _now())
        return JSONResponse(content=data)

    @app.post("/api/balance/file/read")
    async def read_balance_file(request: Request, key: str | None = None, version: int | None = None) -> dict[str, Any]:
        # A balance file read back, for the balance of the sequence the page has open (key and version): checked,
        # then the inputs that restore it. Nothing is kept.
        text = await file_body(request, balance_file.BalanceFileRefused)
        expected = (key, version) if key is not None and version is not None else None
        return balance_file.read(text, expected, store().file, NotFound, _now())

    @app.post("/api/handoff/compare")
    async def compare_handoff(request: Request) -> dict[str, Any]:
        # A calculator's hand-off file (its text, as the page read it from the chosen file) beside the page's balance:
        # the file checked, and its capacity answer, when it has one, beside ALB-SAM's own plan (app/handoff.py). The
        # body is read up to its limit, so a larger one is refused without being held whole. Nothing is kept.
        body = bytearray()
        async for chunk in request.stream():
            body += chunk
            if len(body) > MAX_HANDOFF_BODY:
                raise handoff.HandoffRefused([{"field": "file", "reason": "file_too_large",
                                               "limit_mb": MAX_FILE_BYTES // (1024 * 1024)}])
        # Parsed as plain JSON, its nesting held to the file's own limit (balance_file.too_deep), so a body nested past
        # Python's recursion limit is refused by name rather than failing the route.
        deep = handoff.HandoffRefused([{"field": "request", "reason": "too_deep", "limit": balance_file.MAX_DEPTH}])
        try:
            parsed = json.loads(bytes(body).decode("utf-8"))
        except RecursionError:
            raise deep from None
        except (UnicodeDecodeError, ValueError):
            parsed = None
        if balance_file.too_deep(parsed):
            raise deep
        if isinstance(parsed, dict) and isinstance(parsed.get("file"), str) and len(parsed["file"].encode()) > MAX_FILE_BYTES:
            raise handoff.HandoffRefused([{"field": "file", "reason": "file_too_large",
                                           "limit_mb": MAX_FILE_BYTES // (1024 * 1024)}])
        return handoff.compare(parsed, stored)

    @app.exception_handler(handoff.HandoffRefused)
    def handoff_refused(_request: Any, exc: handoff.HandoffRefused) -> JSONResponse:
        return JSONResponse(status_code=422, content={"handoff_refused": exc.problems})

    @app.post("/api/samples")
    def load_samples() -> JSONResponse:
        # The two sample t-shirt sequences (app/samples.py), each loaded like any file unless already here.
        loaded, present = samples.load_samples(store())
        return JSONResponse(status_code=201 if loaded else 200, content={"loaded": loaded, "present": present})

    @app.post("/api/front-door")
    async def answer_front_door(request: Request) -> dict[str, Any]:
        # "Can my line make N pieces today with these people?" for a released sequence (app/front_door.py): the
        # engineer screens' own functions, worked out and answered. Nothing is kept.
        return front_door.answer(await json_body(request), stored)

    @app.get("/api/front-door/export/{kind}")
    def export_front_door(request: Request, kind: Literal["csv", "xlsx", "pdf"], key: str, version: int,
                          people_present: float,
                          shift_min: float, breaks_min: float, downtime_min: float, demand_pieces: float,
                          efficiency_pct: float, bundle_pieces: float, packout_pieces: float | None = None,
                          lang: Literal["en", "es"] = Query("en")) -> Response:
        # The front door's answer for the same inputs, worked out again by the same function, laid out as a file
        # (app/exports.py): its figures are the route's own text, the ones the page shows. Nothing is kept.
        body = {"sequence": {"key": key, "version": version}, "people_present": people_present,
                "scenario": {"shift_min": shift_min, "breaks_min": breaks_min, "downtime_min": downtime_min,
                             "demand_pieces": demand_pieces, "efficiency_pct": efficiency_pct,
                             "bundle_pieces": bundle_pieces, "packout_pieces": packout_pieces}}
        data = front_door.answer(body, stored)
        # The cost lines go only to a session that may see rates (app/access.py, may_see_rates); for any other, they
        # are left out.
        priced = None
        if access.may_see_rates(request.state.session):
            shown = data["balance"]
            priced = cost_of({"sequence": data["sequence"], "scenario": body["scenario"],
                              "stations": [station["op_ids"] for station in shown["stations"]],
                              "skill": {"grades": shown["grades"], "operators": shown["operators"]}})
        # The key matched a loaded file, whose reader allows only a-z, 0-9 and "-" in it.
        return Response(content=exports.export(kind, data, lang, priced), media_type=exports.MEDIA[kind],
                        headers={"content-disposition": f'attachment; filename="front-door-{key}-v{version}.{kind}"'})

    @app.exception_handler(balance_file.BalanceFileRefused)
    def balance_file_refused(_request: Any, exc: balance_file.BalanceFileRefused) -> JSONResponse:
        return JSONResponse(status_code=422, content={"balance_file_refused": exc.problems})

    # The quote cost view (SPEC S7, D5; app/costing.py). Every route here returns or accepts a rate or a cost, so the
    # permission table names each for a PowerUser or an Admin, and the guard refuses any other session.

    def card() -> dict[str, Any] | None:
        return costing.placeholder_card() if demo else storage.rate_card()

    def cost_of(body: Any) -> dict[str, Any]:
        balance, timed = restation_timed(body, stored)
        return costing.cost(balance, timed, card())

    @app.get("/api/rate-card")
    def rate_card() -> dict[str, Any]:
        # The latest rate card, or none yet; in demo mode, the placeholder card.
        return {"card": card()}

    @app.post("/api/rate-card")
    async def save_rate_card(request: Request) -> JSONResponse:
        # A changed card is kept as the next version (201); the same card as the latest keeps none (200). A card based
        # on a version that is no longer the newest is refused (409), naming the newest, so it never undoes that save.
        if demo:
            raise HTTPException(status_code=403, detail="the public demo keeps no rate card: its rates are placeholders;"
                                                        " run the app on your own machine to keep one")
        try:
            kept, new = storage.save_rate_card(costing.read_card(await json_body(request)))
        except StaleCard as exc:
            return JSONResponse(status_code=409, content={
                "detail": f"the rate card was changed since this one was opened: version {exc.newest} is the newest;"
                          " open it and save again",
                "rate_card_stale": {"base_version": exc.base, "newest_version": exc.newest}})
        except NotFound as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return JSONResponse(status_code=201 if new else 200, content={"card": kept})

    @app.post("/api/cost")
    async def cost(request: Request) -> dict[str, Any]:
        # The cost view for the page's stations, operators and grades, worked out again with the rate card. Nothing
        # is kept.
        return cost_of(await json_body(request))

    @app.exception_handler(costing.RateCardRefused)
    def rate_card_refused(_request: Any, exc: costing.RateCardRefused) -> JSONResponse:
        return JSONResponse(status_code=422, content={"rate_card_refused": exc.problems})

    # Mounted last, so it can't shadow a route. A missing folder stops the server at startup: build the frontend first.
    app.mount("/", StaticFiles(directory=frontend_dist, html=True), name="frontend")
    # A route the permission table does not name, or can't check, stops the app here, rather than running unchecked
    # (app/access.py).
    check_routes(app)
    return app


def routes(app: FastAPI) -> list[tuple[str, str]]:
    """Every API route the app serves, by method and path template."""
    return [(method, route.path) for route in app.routes if isinstance(route, APIRoute) for method in route.methods]


def unchecked(app: FastAPI) -> list[str]:
    """Every route the permission table can't check, since its guard runs only before an API route: anything but an
    API route and the one static mount named "frontend" at the root (a websocket route, another mount, a plain
    route)."""
    found = []
    for route in app.routes:
        if isinstance(route, APIRoute):
            continue
        if (isinstance(route, Mount) and route.name == "frontend" and route.path == ""
                and isinstance(route.app, StaticFiles)):
            continue
        found.append(f"{type(route).__name__} {getattr(route, 'path', '?') or '/'}: not an API route, so the "
                     "permission table can't check it (app/access.py)")
    return found


def check_routes(app: FastAPI) -> None:
    """Stops the app while a route has no entry in the permission table, an entry names no route, or a route is one
    the table can't check."""
    gaps = access.missing(routes(app)) + unchecked(app)
    if gaps:
        raise RuntimeError("; ".join(gaps))
