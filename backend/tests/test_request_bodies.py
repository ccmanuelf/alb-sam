"""The routes json_body reads (app/main.py) refuse, by name (422, request_refused) and before the route reads it, a
body nested past the balance file's limit of 64 levels, one that is not JSON, or one past the file reader's size limit,
never failing the route (500). The account routes and the hand-off comparison have their own guards and are not
covered here."""

import http.client
import json
from typing import Any

import pytest

# Every route whose body json_body reads, with its method.
ROUTES = ["/api/takt", "/api/balance", "/api/balance/stations", "/api/balance/file", "/api/front-door", "/api/cost",
          "/api/rate-card"]


def post(server: tuple[str, int], path: str, body: bytes) -> tuple[int, Any]:
    host, port = server
    connection = http.client.HTTPConnection(host, port, timeout=30)
    try:
        connection.request("POST", path, body=body, headers={"content-type": "application/json"})
        response = connection.getresponse()
        raw = response.read()
        return response.status, json.loads(raw) if raw.startswith(b"{") else raw
    finally:
        connection.close()


def nested(kind: str, depth: int) -> bytes:
    opening, closing = ("[", "]") if kind == "lists" else ('{"a": ', "}")
    return (opening * depth + "1" + closing * depth).encode()


@pytest.mark.parametrize("path", ROUTES)
@pytest.mark.parametrize("kind", ["lists", "objects"])
# 5000 levels: past Python's recursion limit (1000), yet within what its JSON parser takes, so before this the route
# read it and refused it as some other mistake. 20000: past what the parser takes, which failed the route with a 500.
@pytest.mark.parametrize("depth", [5000, 20000])
def test_a_body_nested_too_deep_is_refused_by_name(server: tuple[str, int], path: str, kind: str, depth: int) -> None:
    assert post(server, path, nested(kind, depth)) == (
        422, {"request_refused": [{"field": "request", "reason": "too_deep", "limit": 64}]})


@pytest.mark.parametrize("path", ROUTES)
@pytest.mark.parametrize("kind", ["lists", "objects"])
def test_a_body_nested_64_deep_reaches_the_route(server: tuple[str, int], path: str, kind: str) -> None:
    # The limit itself is not refused here: the route reads the body, and refuses it in its own words.
    status, body = post(server, path, nested(kind, 64))
    assert status == 422
    assert "request_refused" not in body


@pytest.mark.parametrize("path", ROUTES)
@pytest.mark.parametrize("kind", ["lists", "objects"])
def test_a_body_nested_65_deep_is_refused_by_name(server: tuple[str, int], path: str, kind: str) -> None:
    assert post(server, path, nested(kind, 65)) == (
        422, {"request_refused": [{"field": "request", "reason": "too_deep", "limit": 64}]})


@pytest.mark.parametrize("path", ROUTES)
@pytest.mark.parametrize("raw", [b"not json", b"", b'{"shift_min": 480', b"\xff\xfe\xfd"])
def test_a_body_that_is_not_json_is_refused_by_name(server: tuple[str, int], path: str, raw: bytes) -> None:
    assert post(server, path, raw) == (422, {"request_refused": [{"field": "request", "reason": "not_json"}]})


def test_a_body_past_the_readers_limit_is_refused_by_name(server: tuple[str, int]) -> None:
    body = b'{"pad": "' + b"x" * (5 * 1024 * 1024) + b'"}'
    assert post(server, "/api/takt", body) == (
        422, {"request_refused": [{"field": "request", "reason": "too_large", "limit_mb": 5}]})
