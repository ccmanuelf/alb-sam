"""The hosted public demo: nothing kept, a private copy per visitor (SPEC D1).

In demo mode (ALB_SAM_DEMO=1, app/main.py) every visitor gets a database of their own: a random token in an HttpOnly,
SameSite=Strict cookie, Secure over https, names it, and the first API call that carries no live token makes it, a
fresh SQLite file under a temporary folder of its own (outside the served page), with the schema and the two sample
sequences loaded, released, so the front door answers at once. Nothing one visitor loads or works out reaches another,
and nothing is kept. A copy with changes (a sequence loaded on it) is discarded when not used for IDLE_SECONDS; a copy
only read so far, for READ_ONLY_IDLE_SECONDS, since it holds nothing a fresh one would not. When MAX_VISITORS copies are
live, a new one takes the place of the read-only copy used longest ago; when every copy has changes, the demo answers
503 (FULL_MESSAGE) rather than discard one, so a script sending requests with no cookie cannot push out visitors' work.
A copy holds at most MAX_COPY_BYTES: a write past it is refused with 507 (app/main.py). A request still running holds
its copy, so nothing discards it mid-answer.

A visitor whose copy with changes was discarded, or who comes back after the app restarted, gets a fresh copy, and the
page is told so by a response header (FRESH_HEADER), on every response until one reaches the page itself rather than a
download. Only a token this demo itself discarded is mapped to its fresh copy, once and for REPLACED_SECONDS, so the
requests a page sends at once with that token share one fresh copy; any other token the demo does not hold, a forged
one included, gets a fresh copy under a new token the demo makes, so a token planted in a browser names no copy.

The page's health check (/api/health) and the page's own files make and touch no copy: a page left open is not use.
"""

import secrets
import shutil
import threading
import time
from collections import OrderedDict
from collections.abc import Callable
from contextvars import ContextVar
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from starlette.datastructures import Headers, MutableHeaders
from starlette.requests import cookie_parser
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app import samples
from app.storage import Storage

# Engineering choices (the agent's, 2026-12-28, reversible here, and only here): a copy with changes is discarded after
# 30 minutes with no API call, about one sitting with the demo; a copy only read, after 2 minutes, and it goes first
# when room is needed; at most 200 copies are live at once; a copy holds at most 50 MB (ten sequence files at the
# reader's 5 MB limit), so the folder stays within 200 × 50 MB = 10 GB at the very worst, and a few megabytes in use.
IDLE_SECONDS = 30 * 60
READ_ONLY_IDLE_SECONDS = 2 * 60
MAX_VISITORS = 200
MAX_COPY_BYTES = 50 * 1024 * 1024
FULL_MESSAGE = "The public demo is full right now; try again in a few minutes."
# How long a discarded token keeps naming the fresh copy made in its place, so the requests a page sends at once with
# it share one copy; and how many discarded tokens are remembered, so a visitor coming back is told of the fresh copy.
REPLACED_SECONDS = 5
REMEMBERED_GONE = 4 * MAX_VISITORS
COOKIE = "alb_sam_visitor"
FRESH_HEADER = "x-alb-sam-fresh-copy"
# The paths that make or touch a copy: the API, but not its health check.
UNTOUCHED = {"/api/health"}

_current: ContextVar[Storage] = ContextVar("alb_sam_visitor_storage")


def current() -> Storage:
    """The storage of the visitor this request belongs to, set by Visitors.middleware for every API call."""
    return _current.get()


class DemoFull(Exception):
    """No room for a new copy: MAX_VISITORS are live and each has changes or a request running."""


@dataclass
class Visitor:
    token: str
    storage: Storage
    last_used: float
    # The storage's writes once the samples were in: more than that, and the copy has changes of the visitor's.
    baseline: int = 0
    # The requests running on this copy now: while any is, the copy is not discarded.
    busy: int = 0
    # Started in place of a discarded copy, and the page not yet told.
    untold: bool = False
    files: list[Path] = field(default_factory=list)

    @property
    def changed(self) -> bool:
        return self.storage.writes > self.baseline


class Visitors:
    """The live visitor copies, oldest use first, under one lock."""

    def __init__(self, folder: Path, idle_seconds: float = IDLE_SECONDS, cap: int = MAX_VISITORS,
                 clock: Callable[[], float] = time.monotonic, read_only_idle_seconds: float = READ_ONLY_IDLE_SECONDS,
                 copy_bytes: int = MAX_COPY_BYTES):
        self.folder = folder
        self.idle_seconds = idle_seconds
        self.read_only_idle_seconds = read_only_idle_seconds
        self.cap = cap
        self.copy_bytes = copy_bytes
        self.clock = clock
        self.lock = threading.Lock()
        self.live: OrderedDict[str, Visitor] = OrderedDict()
        # A token this demo discarded, and whether its copy had changes (the page is told only then).
        self.gone: OrderedDict[str, bool] = OrderedDict()
        # A discarded token, the fresh copy's token made in its place, and when: honoured for REPLACED_SECONDS.
        self.replaced: dict[str, tuple[str, float]] = {}

    def _new(self, now: float) -> Visitor:
        # The file's name is not the token, which stays a secret of the visitor's browser.
        path = self.folder / f"{secrets.token_hex(16)}.db"
        storage = Storage(path, max_bytes=self.copy_bytes)
        samples.load_samples(storage)
        visitor = Visitor(secrets.token_urlsafe(32), storage, now, baseline=storage.writes,
                          files=[path, path.with_name(path.name + "-journal")])
        self.live[visitor.token] = visitor
        return visitor

    def _discard(self, visitor: Visitor) -> None:
        del self.live[visitor.token]
        self.gone[visitor.token] = visitor.changed
        while len(self.gone) > REMEMBERED_GONE:
            self.gone.popitem(last=False)
        for path in visitor.files:
            path.unlink(missing_ok=True)

    def _expire(self, now: float) -> None:
        for visitor in list(self.live.values()):
            idle = self.idle_seconds if visitor.changed else self.read_only_idle_seconds
            if visitor.busy == 0 and now - visitor.last_used > idle:
                self._discard(visitor)
        for token, (_, made) in list(self.replaced.items()):
            if now - made > REPLACED_SECONDS:
                del self.replaced[token]

    def _make_room(self) -> None:
        # The read-only copy used longest ago goes first; a copy with changes is never discarded to make room.
        while len(self.live) >= self.cap:
            oldest = next((visitor for visitor in self.live.values() if visitor.busy == 0 and not visitor.changed),
                          None)
            if oldest is None:
                raise DemoFull
            self._discard(oldest)

    def attach(self, token: str | None, page: bool) -> tuple[Visitor, bool, bool]:
        """The copy a request's token names, made fresh when it names none that is live. Returns the copy, whether
        the response sets its token, and whether it tells the page the copy is a fresh one in place of a discarded one
        (page: the request comes from the page itself, not a download, so the page reads the header). Raises DemoFull
        when a new copy is needed and there is no room for one."""
        with self.lock:
            now = self.clock()
            self._expire(now)
            visitor = self.live.get(token) if token else None
            new_token = visitor is None
            if visitor is None and token in self.replaced:
                visitor = self.live.get(self.replaced[token][0])
            if visitor is None:
                self._make_room()
                visitor = self._new(now)
                if token is not None and token in self.gone:
                    # Discarded here: its fresh copy is named for the requests sent with it at the same moment, once.
                    visitor.untold = self.gone.pop(token)
                    self.replaced[token] = (visitor.token, now)
                else:
                    # Not a token of a live or a remembered copy: the app restarted since it was given (the page is
                    # told), or it was never given by this demo. Either way it names nothing, now or later.
                    visitor.untold = token is not None
            visitor.last_used = now
            self.live.move_to_end(visitor.token)
            visitor.busy += 1
            fresh = visitor.untold
            if fresh and page:
                visitor.untold = False
            return visitor, new_token, fresh

    def release(self, visitor: Visitor) -> None:
        with self.lock:
            visitor.busy -= 1

    def middleware(self, app: ASGIApp) -> ASGIApp:
        async def visiting(scope: Scope, receive: Receive, send: Send) -> Any:
            if scope["type"] != "http" or not scope["path"].startswith("/api/") or scope["path"] in UNTOUCHED:
                await app(scope, receive, send)
                return
            headers = Headers(scope=scope)
            token = cookie_parser(headers.get("cookie", "")).get(COOKIE) or None
            # A download the browser makes by following a link says so; a call from the page says "empty", and a
            # client that is not a browser says nothing.
            page = headers.get("sec-fetch-dest", "empty").lower() != "document"
            try:
                visitor, set_token, fresh = self.attach(token, page)
            except DemoFull:
                # The page shows its own words for this (demo.full), in English and Spanish.
                full = JSONResponse(status_code=503, content={"detail": FULL_MESSAGE, "demo_full": True},
                                    headers={"retry-after": str(int(self.read_only_idle_seconds))})
                await full(scope, receive, send)
                return
            # Behind a proxy the scheme the browser used is in X-Forwarded-Proto, read here only for the Secure flag.
            forwarded = headers.get("x-forwarded-proto", "").split(",")[0].strip().lower()
            secure = scope.get("scheme") == "https" or forwarded == "https"

            async def sending(message: Message) -> None:
                if message["type"] == "http.response.start":
                    out = MutableHeaders(scope=message)
                    if set_token:
                        # No Max-Age: the browser forgets it when it closes, and the copy goes after IDLE_SECONDS.
                        out.append("set-cookie", f"{COOKIE}={visitor.token}; Path=/; HttpOnly; SameSite=Strict"
                                                 + ("; Secure" if secure else ""))
                    if fresh:
                        out.append(FRESH_HEADER, "1")
                await send(message)

            reset = _current.set(visitor.storage)
            try:
                await app(scope, receive, sending)
            finally:
                _current.reset(reset)
                self.release(visitor)

        return visiting

    def close(self) -> None:
        with self.lock:
            self.live.clear()
            self.gone.clear()
            self.replaced.clear()
        shutil.rmtree(self.folder, ignore_errors=True)

