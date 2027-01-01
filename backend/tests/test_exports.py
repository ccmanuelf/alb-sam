"""Exports of a front-door answer, through the real wiring: HTTP to the API, the API to SQLite, and the file back
(app/exports.py). Each export, CSV, XLSX and PDF, in English and Spanish, gives every figure as the front door route
gives it for the same inputs, and lists every station of the proposed balance. The PDF's text is read back from the
file itself, through its fonts' ToUnicode maps."""

import csv
import http.client
import io
import json
import re
import zlib
from decimal import Decimal
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import pytest
from fontTools.ttLib import TTFont
from openpyxl import load_workbook

from app import exports
from app.exports import WORDS

REPO = Path(__file__).resolve().parents[2]
LANGS = ("en", "es")
SHIFT = {"shift_min": 480, "breaks_min": 0, "downtime_min": 0, "efficiency_pct": 85, "bundle_pieces": 12}
CASES = (("sample-basic-t-shirt", 800, 12), ("sample-basic-t-shirt", 400, 10), ("sample-placket-t-shirt", 300, 10))


def send(server: tuple[str, int], method: str, path: str, body: Any = None,
         raw: bytes | None = None) -> tuple[int, bytes, dict[str, str]]:
    connection = http.client.HTTPConnection(*server, timeout=20)
    try:
        payload = raw if raw is not None else (None if body is None else json.dumps(body).encode())
        connection.request(method, path, body=payload, headers={"content-type": "application/json"} if payload else {})
        response = connection.getresponse()
        return response.status, response.read(), {k.lower(): v for k, v in response.getheaders()}
    finally:
        connection.close()


def released(key: str, operation: str) -> bytes:
    """The shared example file as a released version 1 under `key`, its first step named `operation`."""
    data = json.loads((REPO / "format/examples/valid/product-1-v3.json").read_text(encoding="utf-8"))
    data["sequence"] = {**data["sequence"], "key": key, "version": 1, "based_on_version": None, "status": "released",
                        "product_name": operation}
    data["operations"][0]["operation"] = operation
    return json.dumps(data).encode()


@pytest.fixture(scope="module")
def loaded(server: tuple[str, int]) -> None:
    assert send(server, "POST", "/api/samples")[0] == 201
    for key, name in (("wide-text", "Fold → ≤ 2 cm, 折"), ("formula-text", "=SUM(A1:A9)"),
                      ("formula-spaced", " \t@A1")):
        assert send(server, "POST", "/api/sequences", raw=released(key, name))[0] == 201


def answer(server: tuple[str, int], key: str, demand: float, people: int) -> dict[str, Any]:
    status, body, _ = send(server, "POST", "/api/front-door", {
        "sequence": {"key": key, "version": 1}, "scenario": {**SHIFT, "demand_pieces": demand}, "people_present": people})
    assert status == 200
    return json.loads(body)


def export(server: tuple[str, int], key: str, demand: float, people: int, kind: str, lang: str) -> bytes:
    query = urlencode({"key": key, "version": 1, "people_present": people, **SHIFT, "demand_pieces": demand, "lang": lang})
    status, body, headers = send(server, "GET", f"/api/front-door/export/{kind}?{query}")
    assert status == 200
    assert headers["content-disposition"] == f'attachment; filename="front-door-{key}-v1.{kind}"'
    assert headers["content-type"].startswith(exports.MEDIA[kind].split(";")[0])
    return body


def csv_rows(body: bytes) -> list[list[str]]:
    assert body.startswith(b"\xef\xbb\xbf")
    return list(csv.reader(io.StringIO(body.decode("utf-8-sig"))))


def xlsx_rows(body: bytes) -> list[list[object]]:
    sheet = load_workbook(io.BytesIO(body)).active
    return [[cell.value for cell in row] for row in sheet.iter_rows()]


def table(rows: list[list[Any]], lang: str) -> tuple[dict[str, Any], list[list[Any]]]:
    """An export's header lines (label → value) and its station rows."""
    words = WORDS[lang]
    start = next(i for i, row in enumerate(rows) if row and row[0] == words["columns"][0])
    assert list(rows[start][:7]) == words["columns"]
    header = {row[0]: row[1] for row in rows[:start] if row and row[0] not in (None, "")}
    return header, [row for row in rows[start + 1:] if row and row[0] not in (None, "")]


def figure(value: object) -> Decimal:
    return Decimal(repr(value)) if isinstance(value, float) else Decimal(str(value))


def expected(body: dict[str, Any], lang: str) -> dict[str, Any]:
    """The header lines each export must give, from the front door route's own answer."""
    words, target, forecast, headline = WORDS[lang], body["target"], body["forecast"], body["headline"]
    inputs = body["balance"]["takt"]["inputs"]
    return {
        words["answer"]: words["answer_word"][body["answer"]],
        words["headline_gap"]: Decimal(headline["gap_per_shift"]),
        words["headline_basis"]: words["basis"][headline["basis"]],
        words["present"]: body["people_present"], words["needed"]: body["people_needed"],
        words["short_people"]: body["people_short"], words["target"]: Decimal(target["per_shift"]),
        words["target_100"]: Decimal(target["per_shift_100"]), words["gap"]: Decimal(target["gap_per_shift"]),
        words["forecast"]: Decimal(forecast["forecast_per_shift"]), words["bottleneck"]: forecast["bottleneck"],
        words["forecast_gap"]: Decimal(forecast["gap_per_shift"]),
        words["demand"]: Decimal(repr(inputs["demand_pieces"])), words["takt"]: Decimal(repr(body["balance"]["takt"]["takt_min"])),
        words["target_cycle"]: Decimal(repr(body["balance"]["takt"]["target_cycle_min"])),
    }


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize("kind", ("csv", "xlsx"))
def test_a_table_exports_figures_equal_the_front_door_routes(server: tuple[str, int], loaded: None,
                                                              kind: str, lang: str) -> None:
    for key, demand, people in CASES:
        body = answer(server, key, demand, people)
        raw = export(server, key, demand, people, kind, lang)
        header, rows = table(csv_rows(raw) if kind == "csv" else xlsx_rows(raw), lang)
        for label, value in expected(body, lang).items():
            got = header[label]
            if isinstance(value, Decimal):
                assert figure(got) == value, label
            elif isinstance(value, int):
                assert int(got) == value, label
            else:
                assert got == value, label
        stations = body["balance"]["stations"]
        assert len(rows) == len(stations)
        for row, station in zip(rows, stations, strict=True):
            assert int(row[0]) == station["number"]
            assert row[1] == ", ".join(station["op_ids"])
            assert (figure(row[2]), figure(row[3]), figure(row[5])) == (
                Decimal(station["allowed_min"]), Decimal(station["cycle_min"]), Decimal(station["waiting_min"]))
            assert int(row[4]) == station["people"]
            assert row[6] == WORDS[lang]["yes_no"][station["over_target"]]


def pdf_text(raw: bytes) -> list[str]:
    """Each piece of text a PDF from fpdf2 draws, decoded through its fonts' ToUnicode maps."""
    objects = {int(n): body for n, body in re.findall(rb"(\d+) 0 obj(.*?)endobj", raw, re.S)}

    def stream(body: bytes) -> bytes:
        data = re.search(rb"stream\r?\n(.*)\r?\nendstream", body, re.S)
        assert data is not None
        return zlib.decompress(data.group(1)) if b"/FlateDecode" in body.split(b"stream")[0] else data.group(1)

    maps: dict[bytes, dict[int, str]] = {}
    fonts = [ref for body in objects.values() for block in re.findall(rb"/Font <<(.*?)>>", body, re.S)
             for ref in re.findall(rb"/(F\d+) (\d+) 0 R", block)]
    for name, ref in fonts:
        if name not in maps:
            to_unicode = re.search(rb"/ToUnicode (\d+) 0 R", objects[int(ref)])
            assert to_unicode is not None
            cmap = stream(objects[int(to_unicode.group(1))])
            maps[name] = {int(src, 16): bytes.fromhex(dst.decode()).decode("utf-16-be")
                          for block in re.findall(rb"beginbfchar(.*?)endbfchar", cmap, re.S)
                          for src, dst in re.findall(rb"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>", block)}
    found = []
    for body in objects.values():
        if b"/Resources" in body or b"stream" not in body or b"/Length1" in body:
            continue
        try:
            content = stream(body)
        except zlib.error:
            continue
        font = None
        for token in re.finditer(rb"/(F\d+) [\d.]+ Tf|\(((?:\\.|[^\\)])*)\) Tj", content, re.S):
            if token.group(1):
                font = token.group(1)
                continue
            data = re.sub(rb"\\([\\()])", rb"\1", token.group(2))
            data = re.sub(rb"\\([0-7]{1,3})", lambda m: bytes([int(m.group(1), 8)]), data)
            data = data.replace(b"\\n", b"\n").replace(b"\\r", b"\r").replace(b"\\t", b"\t")
            assert font in maps, font
            found.append("".join(maps[font][int.from_bytes(data[i:i + 2], "big")] for i in range(0, len(data), 2)))
    return found


@pytest.mark.parametrize("lang", LANGS)
def test_the_pdfs_figures_equal_the_front_door_routes_with_the_languages_decimal_mark(
        server: tuple[str, int], loaded: None, lang: str) -> None:
    words = WORDS[lang]
    mark = lambda value: value.replace(".", words["decimal"])  # noqa: E731
    for key, demand, people in CASES:
        body = answer(server, key, demand, people)
        raw = export(server, key, demand, people, "pdf", lang)
        assert raw.startswith(b"%PDF-")
        text = pdf_text(raw)
        for label, value in ((words["target"], body["target"]["per_shift"]),
                             (words["target_100"], body["target"]["per_shift_100"]),
                             (words["forecast"], body["forecast"]["forecast_per_shift"]),
                             (words["forecast_gap"], body["forecast"]["gap_per_shift"]),
                             (words["headline_gap"], body["headline"]["gap_per_shift"]),
                             (words["headline_basis"], words["basis"][body["headline"]["basis"]]),
                             (words["answer"], words["answer_word"][body["answer"]])):
            at = text.index(label)
            assert text[at + 1] == mark(value), label
        start = text.index(words["columns"][-1])
        for station in body["balance"]["stations"]:
            at = text.index(str(station["number"]), start)
            assert text[at:at + 7] == [str(station["number"]), ", ".join(station["op_ids"]), mark(station["allowed_min"]),
                                       mark(station["cycle_min"]), str(station["people"]), mark(station["waiting_min"]),
                                       words["yes_no"][station["over_target"]]]
            start = at + 7
        assert words["missing_note"] not in text


@pytest.mark.parametrize("lang", LANGS)
def test_a_character_the_pdfs_fonts_lack_is_marked_and_named_and_the_csv_keeps_it(
        server: tuple[str, int], loaded: None, lang: str) -> None:
    text = pdf_text(export(server, "wide-text", 400, 10, "pdf", lang))
    assert "Fold ? ? 2 cm, ?" in text
    assert WORDS[lang]["missing_note"] in text
    header, _ = table(csv_rows(export(server, "wide-text", 400, 10, "csv", lang)), lang)
    assert header[WORDS[lang]["product"]] == "Fold → ≤ 2 cm, 折"


@pytest.mark.parametrize(("key", "name"), [("formula-text", "=SUM(A1:A9)"), ("formula-spaced", " \t@A1")])
def test_text_that_reads_as_a_formula_stays_text(server: tuple[str, int], loaded: None, key: str, name: str) -> None:
    header, _ = table(csv_rows(export(server, key, 400, 10, "csv", "en")), "en")
    assert header["Product"] == "'" + name
    sheet = load_workbook(io.BytesIO(export(server, key, 400, 10, "xlsx", "en"))).active
    cell = next(c for row in sheet.iter_rows() for c in row if c.value == name)
    assert cell.data_type == "s"


def test_counts_are_xlsx_number_cells(server: tuple[str, int], loaded: None) -> None:
    header, rows = table(xlsx_rows(export(server, "sample-basic-t-shirt", 400, 10, "xlsx", "en")), "en")
    assert [type(header[label]) for label in ("Version", "People present", "People needed (proposed balance)")] == [int] * 3
    assert all(type(row[0]) is int and type(row[4]) is int for row in rows)


def test_the_fonts_licence_names_the_copyright_holder_the_fonts_name() -> None:
    # Name 0 of each font's name table is its copyright notice.
    holders = {TTFont(exports.FONTS / f"SourceSans3-{weight}.ttf")["name"].getDebugName(0)
               for weight in ("Regular", "SemiBold")}
    assert len(holders) == 1
    assert (exports.FONTS / "SourceSans3-OFL.txt").read_text(encoding="utf-8").split("\n", 1)[0] == holders.pop()


def test_an_unknown_format_or_language_a_missing_sequence_and_a_refused_count_are_refused(
        server: tuple[str, int], loaded: None) -> None:
    query = {"key": "sample-basic-t-shirt", "version": 1, "people_present": 10, **SHIFT, "demand_pieces": 400}
    assert send(server, "GET", f"/api/front-door/export/doc?{urlencode(query)}")[0] == 422
    assert send(server, "GET", f"/api/front-door/export/csv?{urlencode({**query, 'lang': 'fr'})}")[0] == 422
    assert send(server, "GET", f"/api/front-door/export/csv?{urlencode({**query, 'version': 9})}")[0] == 404
    status, body, _ = send(server, "GET", f"/api/front-door/export/csv?{urlencode({**query, 'people_present': 0})}")
    assert status == 422
    assert json.loads(body)["refused"] == [{"input": "people_present", "reason": "not_positive"}]


def test_the_headline_rows_name_the_pages_gap_and_both_gap_rows_stay(monkeypatch: pytest.MonkeyPatch) -> None:
    from app import front_door
    files = {("sample-basic-t-shirt", 1): (REPO / "backend/app/sample-files/sample-basic-t-shirt-v1.json").read_text()}
    ask = lambda people: front_door.answer({"sequence": {"key": "sample-basic-t-shirt", "version": 1},  # noqa: E731
                                           "people_present": people, "scenario": {**SHIFT, "demand_pieces": 800}},
                                           lambda key, version: files[(key, version)])
    # 800 a shift, 12 people present, 20 needed: the headline is the line target of the 12, 84.21 short; the
    # proposed balance's forecast, with its 20 people, 0 short, stays in its own row.
    body = ask(12)
    assert (body["forecast"]["gap_per_shift"], body["target"]["gap_per_shift"]) == ("0", "84.21")
    for lang in LANGS:
        words = WORDS[lang]
        header = dict(exports.view(body, lang)["header"])
        assert (header[words["headline_gap"]], header[words["headline_basis"]]) == ("84.21", words["basis"]["present"])
        assert (header[words["forecast_gap"]], header[words["gap"]]) == ("0", "84.21")
    # With the parallel-operator rule reversed (parallel_operators returning 1), the proposal alone needs 18, and with
    # 18 present the headline is its forecast, 534.03, 265.97 short, though the line target of the 18 covers 800.
    monkeypatch.setattr(front_door, "parallel_operators", lambda cycle, target: 1)
    body = ask(18)
    assert (body["people_needed"], body["people_short"]) == (18, 0)
    assert (body["forecast"]["gap_per_shift"], body["target"]["gap_per_shift"]) == ("265.97", "0")
    for lang in LANGS:
        words = WORDS[lang]
        header = dict(exports.view(body, lang)["header"])
        assert (header[words["headline_gap"]], header[words["headline_basis"]]) == ("265.97", words["basis"]["balance"])
        assert (header[words["forecast_gap"]], header[words["gap"]]) == ("265.97", "0")
