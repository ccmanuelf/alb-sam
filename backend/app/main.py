"""The backend: the sequence API, and the built frontend served as static files."""

import os
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from app import balance_file, costing, exports, front_door, samples
from app.balance import BadRequest, MoveRefused, propose, restation, restation_timed
from app.capacity import ActualRefused
from app.sequence_file import MAX_FILE_BYTES, SequenceFileError
from app.staffing import SkillRefused
from app.storage import Conflict, NotFound, StaleCard, Storage, _now
from app.takt import Refused, takt

FRONTEND_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"
# The database file. ALB_SAM_DB moves it, as the browser tests do to start from an empty one.
DEFAULT_DB = Path(__file__).resolve().parents[1] / "data" / "alb-sam.db"
# Demo mode (SPEC D1, S7): set ALB_SAM_DEMO=1 for the public demo. The cost view then shows placeholder rates, labelled
# as placeholders on the page and in the exports, and a rate card is never kept; a real install starts with no card.
DEMO_ENV = "ALB_SAM_DEMO"
# Who sees and edits rates and costs (SPEC S7, D5, AC7): a PowerUser or an Admin.
RATE_ROLES = frozenset({"poweruser", "admin"})
NOT_RATES = "only a PowerUser or an Admin sees or edits rates and costs"


def current_session() -> dict[str, str]:
    """Who is using the app. Solo mode, the only mode so far: the app runs on its user's own machine, with no sign-in,
    and that one user is Admin. Team mode, with the role from the account, comes later (ALB9, part 2)."""
    return {"mode": "solo", "role": "admin"}


def may_see_rates(session: dict[str, str]) -> bool:
    """Whether this session may see or edit rates and costs: the one check every route that returns or accepts a rate
    or a cost makes (the rate card, the cost view, the exports' cost lines), and where team mode's role check goes. In
    solo mode its one user is Admin, so it may. That no other route returns a rate or a cost is checked by
    tests/test_cost.py, test_no_other_route_returns_a_rate."""
    return session["role"] in RATE_ROLES


def create_app(frontend_dist: Path = FRONTEND_DIST, db_path: Path | None = None, demo: bool | None = None) -> FastAPI:
    # No /docs, /redoc or /openapi.json: nothing in the page calls them (no orphans).
    # Telemetry off, every part of it, whatever the environment says (FASTAPI_OTEL_AUTO_CONFIGURE included): nothing the
    # app sees may leave the machine (SPEC › Where data goes).
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None,
                  telemetry={"tracing": False, "metrics": False, "logs": False, "operation_spans": False,
                             "auto_configure": False})
    storage = Storage(db_path or Path(os.environ.get("ALB_SAM_DB") or DEFAULT_DB))
    if demo is None:
        demo = os.environ.get(DEMO_ENV) == "1"

    @app.exception_handler(SequenceFileError)
    def refused(_request: Any, exc: SequenceFileError) -> JSONResponse:
        return JSONResponse(status_code=422, content={"errors": exc.errors})

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/api/session")
    def session() -> dict[str, str]:
        return current_session()

    @app.get("/api/sequences")
    def sequences() -> list[dict[str, Any]]:
        return storage.sequences()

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
            data, new = storage.load(text)
        except Conflict as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return JSONResponse(status_code=201 if new else 200, content=data)

    @app.get("/api/sequences/{key}/{version}")
    def sequence(key: str, version: int) -> Response:
        try:
            text = storage.file(key, version)
        except NotFound as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return Response(content=text, media_type="application/json")

    @app.post("/api/takt")
    async def takt_line(request: Request) -> dict[str, Any]:
        # A scenario is worked out and answered, not kept: nothing here writes to the database.
        try:
            body = await request.json()
        except ValueError:
            body = None
        return takt(body)

    async def balance_body(request: Request) -> Any:
        try:
            return await request.json()
        except ValueError:
            return None

    def stored(key: str, version: int) -> str:
        try:
            return storage.file(key, version)
        except NotFound as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/balance")
    async def balance(request: Request) -> dict[str, Any]:
        # Stations proposed for a loaded sequence against its scenario's target cycle, with the page's operators and
        # grades when it sends them, their people, the line's machines and its capacity, with the actual result's
        # efficiencies when it sends one. Nothing is kept.
        return propose(await balance_body(request), stored)

    @app.post("/api/balance/stations")
    async def balance_stations(request: Request) -> dict[str, Any]:
        # The page's current stations worked out again, after a hand move when the request carries one. Nothing is kept.
        return restation(await balance_body(request), stored)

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
        data = balance_file.export(await balance_body(request), stored, _now())
        return JSONResponse(content=data)

    @app.post("/api/balance/file/read")
    async def read_balance_file(request: Request, key: str | None = None, version: int | None = None) -> dict[str, Any]:
        # A balance file read back, for the balance of the sequence the page has open (key and version): checked,
        # then the inputs that restore it. Nothing is kept.
        text = await file_body(request, balance_file.BalanceFileRefused)
        expected = (key, version) if key is not None and version is not None else None
        return balance_file.read(text, expected, storage.file, NotFound, _now())

    @app.post("/api/samples")
    def load_samples() -> JSONResponse:
        # The two sample t-shirt sequences (app/samples.py), each loaded like any file unless already here.
        loaded, present = samples.load_samples(storage)
        return JSONResponse(status_code=201 if loaded else 200, content={"loaded": loaded, "present": present})

    @app.post("/api/front-door")
    async def answer_front_door(request: Request) -> dict[str, Any]:
        # "Can my line make N pieces today with these people?" for a released sequence (app/front_door.py): the
        # engineer screens' own functions, worked out and answered. Nothing is kept.
        return front_door.answer(await balance_body(request), stored)

    @app.get("/api/front-door/export/{kind}")
    def export_front_door(kind: Literal["csv", "xlsx", "pdf"], key: str, version: int, people_present: float,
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
        # The cost lines go only to a session that may see rates (may_see_rates); for any other, they are left out.
        priced = None
        if may_see_rates(current_session()):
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

    # The quote cost view (SPEC S7, D5; app/costing.py). Every route here returns or accepts a rate or a cost, so each
    # checks may_see_rates first and refuses any other session.

    def rates_only() -> None:
        if not may_see_rates(current_session()):
            raise HTTPException(status_code=403, detail=NOT_RATES)

    def card() -> dict[str, Any] | None:
        return costing.placeholder_card() if demo else storage.rate_card()

    def cost_of(body: Any) -> dict[str, Any]:
        balance, timed = restation_timed(body, stored)
        return costing.cost(balance, timed, card())

    @app.get("/api/rate-card")
    def rate_card() -> dict[str, Any]:
        # The latest rate card, or none yet; in demo mode, the placeholder card.
        rates_only()
        return {"card": card()}

    @app.post("/api/rate-card")
    async def save_rate_card(request: Request) -> JSONResponse:
        # A changed card is kept as the next version (201); the same card as the latest keeps none (200). A card based
        # on a version that is no longer the newest is refused (409), naming the newest, so it never undoes that save.
        rates_only()
        if demo:
            raise HTTPException(status_code=403, detail="the public demo keeps no rate card: its rates are placeholders;"
                                                        " run the app on your own machine to keep one")
        try:
            body = await request.json()
        except ValueError:
            body = None
        try:
            kept, new = storage.save_rate_card(costing.read_card(body))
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
        rates_only()
        return cost_of(await balance_body(request))

    @app.exception_handler(costing.RateCardRefused)
    def rate_card_refused(_request: Any, exc: costing.RateCardRefused) -> JSONResponse:
        return JSONResponse(status_code=422, content={"rate_card_refused": exc.problems})

    # Mounted last, so it can't shadow a route. A missing folder stops the server at startup: build the frontend first.
    app.mount("/", StaticFiles(directory=frontend_dist, html=True), name="frontend")
    return app
