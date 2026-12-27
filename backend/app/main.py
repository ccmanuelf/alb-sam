"""The backend: the sequence API, and the built frontend served as static files."""

import os
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from app import balance_file
from app.balance import BadRequest, MoveRefused, propose, restation
from app.capacity import ActualRefused
from app.sequence_file import MAX_FILE_BYTES, SequenceFileError
from app.staffing import SkillRefused
from app.storage import Conflict, NotFound, Storage, _now
from app.takt import Refused, takt

FRONTEND_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"
# The database file. ALB_SAM_DB moves it, as the browser tests do to start from an empty one.
DEFAULT_DB = Path(__file__).resolve().parents[1] / "data" / "alb-sam.db"


def create_app(frontend_dist: Path = FRONTEND_DIST, db_path: Path | None = None) -> FastAPI:
    # No /docs, /redoc or /openapi.json: nothing in the page calls them (no orphans).
    # Telemetry off, every part of it, whatever the environment says (FASTAPI_OTEL_AUTO_CONFIGURE included): nothing the
    # app sees may leave the machine (SPEC › Where data goes).
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None,
                  telemetry={"tracing": False, "metrics": False, "logs": False, "operation_spans": False,
                             "auto_configure": False})
    storage = Storage(db_path or Path(os.environ.get("ALB_SAM_DB") or DEFAULT_DB))

    @app.exception_handler(SequenceFileError)
    def refused(_request: Any, exc: SequenceFileError) -> JSONResponse:
        return JSONResponse(status_code=422, content={"errors": exc.errors})

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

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

    @app.exception_handler(balance_file.BalanceFileRefused)
    def balance_file_refused(_request: Any, exc: balance_file.BalanceFileRefused) -> JSONResponse:
        return JSONResponse(status_code=422, content={"balance_file_refused": exc.problems})

    # Mounted last, so it can't shadow a route. A missing folder stops the server at startup: build the frontend first.
    app.mount("/", StaticFiles(directory=frontend_dist, html=True), name="frontend")
    return app
