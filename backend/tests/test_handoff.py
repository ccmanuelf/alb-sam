"""A calculator's hand-off file beside the balance (SPEC S8, the owner's decisions of 2026-12-31), over HTTP through the
real route, the stored sequence and back.

The known answers come from the calculators' own example files, copied byte for byte into tests/fixtures/handoff/
(SOURCES.md there names each commit): the cutting room's 48846.25547682986 pieces a week at 46 hours, limited by its
crew, and the panel harness's 29.80756586157016 panels a week, limited by its Formboard area at 46 hours per person a
week. ALB-SAM's own figure is worked by hand from its rules (app/capacity.py): one station of 0.3 min, allowances 0%,
makes 60 ÷ 0.3 = 200 pieces an hour; at 80% planned efficiency its forecast is 160 an hour, so 160 × 46 = 7360 pieces
in the calculator's 46-hour week.
"""

import copy
import json
from pathlib import Path
from typing import Any

import pytest

from app import access, handoff
from tests.test_balance import step
from tests.test_cost import call, line, serve

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "handoff"
CUTTING = (FIXTURES / "cutting-room-handoff.json").read_text(encoding="utf-8")
HARNESS = (FIXTURES / "panel-harness-handoff.json").read_text(encoding="utf-8")
SCENARIO = {"shift_min": 480, "breaks_min": 0, "downtime_min": 0, "demand_pieces": 1000, "efficiency_pct": 80,
            "bundle_pieces": 12}


@pytest.fixture(scope="module")
def server(site: Path, tmp_path_factory: pytest.TempPathFactory) -> Any:
    with serve(site, tmp_path_factory.mktemp("handoff") / "handoff.db") as address:
        yield address


@pytest.fixture(scope="module")
def balance(server: tuple[str, int]) -> dict[str, Any]:
    """One station of 0.3 min, at 80% planned efficiency: 200 pieces an hour, a forecast of 160."""
    ref = line(server, "handoff-one", [step("S1", "manual", 0.3, [])])
    return {"sequence": ref, "scenario": SCENARIO, "stations": [["S1"]]}


def compare(server: tuple[str, int], balance: dict[str, Any], text: str) -> tuple[int, Any]:
    return call(server, "POST", "/api/handoff/compare", {**balance, "file": text})


def with_changes(text: str, change: Any) -> str:
    data = json.loads(text)
    change(data)
    return json.dumps(data)


def test_the_cutting_room_file_is_shown_beside_alb_sams_plan_and_its_plan_is_within(server: tuple[str, int],
                                                                                    balance: dict[str, Any]) -> None:
    status, body = compare(server, balance, CUTTING)
    assert status == 200, body
    assert body["skipped"] is None
    assert body["file"]["calculator"] == "cutting-room"
    assert body["file"]["order"] == {"name": "Example order 1", "quantity": "4800", "unit": "pieces"}
    assert body["comparison"] == {
        "kind": "cutting", "unit": "pieces", "per_week": "48846.26", "limited_by": "crew", "hours_per_week": "46",
        "efficiency_pct": "80", "plan_per_hour": "160", "plan_per_week": "7360", "plan_reason": None, "above": False}


def test_the_panel_harness_file_flags_a_plan_above_its_capacity(server: tuple[str, int], balance: dict[str, Any]) -> None:
    status, body = compare(server, balance, HARNESS)
    assert status == 200, body
    assert body["comparison"] == {
        "kind": "harness", "unit": "panels", "per_week": "29.81", "limited_by": "Formboard area",
        "hours_per_week": "46", "efficiency_pct": "85", "plan_per_hour": "160", "plan_per_week": "7360",
        "plan_reason": None, "above": True}


def test_alb_sams_plan_is_the_capacity_panels_own_forecast(server: tuple[str, int], balance: dict[str, Any]) -> None:
    # One calculation: the plan an hour is the forecast the stations route answers for the same balance.
    status, stations = call(server, "POST", "/api/balance/stations", balance)
    assert status == 200
    assert compare(server, balance, CUTTING)[1]["comparison"]["plan_per_hour"] == stations["capacity"]["line"]["forecast_per_hour"]


def test_the_flag_compares_exact_values_not_the_rounded_ones(server: tuple[str, int], balance: dict[str, Any]) -> None:
    # A capacity of 7359.996 shows as 7360, but the plan of exactly 7360 is still above it; at 7360 it is not.
    def at(value: float) -> Any:
        return lambda data: data["capacity"].update(pieces_per_week=value)
    below = compare(server, balance, with_changes(CUTTING, at(7359.996)))[1]["comparison"]
    assert (below["per_week"], below["plan_per_week"], below["above"]) == ("7360", "7360", True)
    assert compare(server, balance, with_changes(CUTTING, at(7360)))[1]["comparison"]["above"] is False


def test_a_format_1_file_carries_no_capacity_answer_so_the_comparison_is_skipped(server: tuple[str, int],
                                                                                 balance: dict[str, Any]) -> None:
    def to_format_1(data: dict[str, Any]) -> None:
        data["format_version"] = 1
        del data["capacity"]
    status, body = compare(server, balance, with_changes(CUTTING, to_format_1))
    assert status == 200, body
    assert (body["comparison"], body["skipped"]) == (None, "no_capacity_block")
    assert body["file"]["format_version"] == 1


def test_a_block_from_another_calculator_is_skipped_and_a_null_answer_too(server: tuple[str, int],
                                                                          balance: dict[str, Any]) -> None:
    other = compare(server, balance, with_changes(CUTTING, lambda d: d.update(calculator="embroidery-calculator")))[1]
    assert (other["comparison"], other["skipped"]) == (None, "no_reader")
    # A figure the run has no people for is null (the panel harness README).
    empty = compare(server, balance, with_changes(HARNESS, lambda d: d["capacity"].update(units_per_week=None)))[1]
    assert (empty["comparison"], empty["skipped"]) == (None, "no_figure")


def test_with_no_hours_a_week_alb_sam_gives_no_weekly_figure(server: tuple[str, int], balance: dict[str, Any]) -> None:
    body = compare(server, balance, with_changes(CUTTING, lambda d: d["capacity"].update(hours_per_week=None)))[1]
    assert body["comparison"]["per_week"] == "48846.26"
    assert (body["comparison"]["plan_per_week"], body["comparison"]["plan_reason"], body["comparison"]["above"]) == (
        None, "no_hours", None)


def test_a_newer_format_is_refused(server: tuple[str, int], balance: dict[str, Any]) -> None:
    status, body = compare(server, balance, with_changes(CUTTING, lambda d: d.update(format_version=3)))
    assert status == 422
    assert body["handoff_refused"] == [{"field": "format_version", "reason": "newer", "value": 3}]


@pytest.mark.parametrize("key", ["labor_rate", "costPerUnit", "rates"])
def test_a_rate_or_cost_key_is_refused_at_any_depth(server: tuple[str, int], balance: dict[str, Any], key: str) -> None:
    status, body = compare(server, balance, with_changes(CUTTING, lambda d: d["capacity"].update({key: 12})))
    assert status == 422
    assert body["handoff_refused"] == [{"field": f"capacity.{key}", "reason": "rate_or_cost"}]


def test_the_envelope_is_checked_by_name(server: tuple[str, int], balance: dict[str, Any]) -> None:
    def broken(data: dict[str, Any]) -> None:
        del data["purpose"]
        data["extra"] = 1
        data["order"]["quantity"] = "many"
        data["capacity"]["limited_by"] = 5
        data["flags"].append(7)
    status, body = compare(server, balance, with_changes(CUTTING, broken))
    assert status == 422
    assert sorted((p["field"], p["reason"]) for p in body["handoff_refused"]) == [
        ("capacity.limited_by", "not_text"), ("extra", "unknown_field"), ("flags[4]", "not_text"),
        ("order.quantity", "not_a_number"), ("purpose", "missing")]


def test_the_block_and_the_format_version_must_agree(server: tuple[str, int], balance: dict[str, Any]) -> None:
    status, body = compare(server, balance, with_changes(CUTTING, lambda d: d.update(format_version=1)))
    assert (status, body["handoff_refused"]) == (422, [{"field": "capacity", "reason": "block_needs_format_2"}])
    status, body = compare(server, balance, with_changes(CUTTING, lambda d: d.pop("capacity")))
    assert (status, body["handoff_refused"]) == (422, [{"field": "capacity", "reason": "format_2_needs_block"}])


def test_a_limiting_area_must_be_one_of_its_areas(server: tuple[str, int], balance: dict[str, Any]) -> None:
    status, body = compare(server, balance, with_changes(HARNESS, lambda d: d["capacity"].update(limiting_area="Roof")))
    assert (status, body["handoff_refused"]) == (422, [{"field": "capacity.limiting_area", "reason": "not_an_area",
                                                       "value": "Roof"}])


def test_a_file_that_is_not_json_is_refused(server: tuple[str, int], balance: dict[str, Any]) -> None:
    status, body = compare(server, balance, "not json")
    assert (status, body["handoff_refused"]) == (422, [{"field": "file", "reason": "not_json"}])


def nested(depth: int, kind: str) -> str:
    """A JSON value nested `depth` levels deep, as lists or as objects."""
    opening, closing = ("[", "]") if kind == "lists" else ('{"a": ', "}")
    return opening * depth + "1" + closing * depth


@pytest.mark.parametrize("kind", ["lists", "objects"])
def test_a_file_nested_too_deep_is_refused_by_name(server: tuple[str, int], balance: dict[str, Any], kind: str) -> None:
    # 5000 levels: past Python's recursion limit, yet within what the JSON parser takes.
    status, body = compare(server, balance, '{"format_version": 2, "deep": ' + nested(5000, kind) + "}")
    assert (status, body["handoff_refused"]) == (422, [{"field": "file", "reason": "too_deep", "limit": 64}])


@pytest.mark.parametrize("kind", ["lists", "objects"])
def test_a_request_nested_too_deep_is_refused_by_name(server: tuple[str, int], balance: dict[str, Any], kind: str) -> None:
    # 200,000 levels: past what the JSON parser takes.
    request = json.dumps({**balance, "file": CUTTING})[:-1] + ', "deep": ' + nested(200_000, kind) + "}"
    status, body = call(server, "POST", "/api/handoff/compare", request.encode())
    assert (status, body["handoff_refused"]) == (422, [{"field": "request", "reason": "too_deep", "limit": 64}])


def test_the_comparison_keeps_nothing_and_changes_no_balance_figure(server: tuple[str, int],
                                                                    balance: dict[str, Any]) -> None:
    before = call(server, "POST", "/api/balance/stations", balance)[1]
    sequences = call(server, "GET", "/api/sequences")[1]
    for text in (CUTTING, HARNESS):
        assert compare(server, balance, text)[0] == 200
    assert call(server, "POST", "/api/balance/stations", balance)[1] == before
    assert call(server, "GET", "/api/sequences")[1] == sequences


def test_the_reader_leaves_the_example_files_as_the_calculators_wrote_them() -> None:
    # The reader takes the files as written: nothing in them is dropped or changed by reading.
    for text in (CUTTING, HARNESS):
        data = handoff.read(text)
        assert data == json.loads(text)
        assert copy.deepcopy(data) == data


def test_the_route_is_a_readers_and_named_in_the_permission_table() -> None:
    assert access.least_role("POST", "/api/handoff/compare") == "reader"
    assert access.allows({"role": "reader"}, "POST", "/api/handoff/compare")
    assert not access.allows(None, "POST", "/api/handoff/compare")


def test_the_public_demo_compares_on_the_visitors_own_copy(site: Path, tmp_path: Path) -> None:
    with serve(site, tmp_path / "demo.db", demo=True) as demo:
        # The demo's two samples, released on the visitor's copy: the basic t-shirt's proposed balance.
        status, rows = call(demo, "GET", "/api/sequences")
        assert status == 200
        ref = {"key": rows[0]["key"], "version": rows[0]["version"]}
        scenario = {**SCENARIO, "demand_pieces": 85}
        status, proposed = call(demo, "POST", "/api/balance", {"sequence": ref, "scenario": scenario})
        assert status == 200
        request = {"sequence": ref, "scenario": scenario, "stations": [s["op_ids"] for s in proposed["stations"]]}
        status, body = compare(demo, request, CUTTING)
        assert status == 200, body
        assert body["comparison"]["plan_per_hour"] == proposed["capacity"]["line"]["forecast_per_hour"]
        assert not (tmp_path / "demo.db").exists()


@pytest.mark.parametrize(("name", "text"), [("handoff-cutting", CUTTING), ("handoff-harness", HARNESS)])
def test_the_frontend_unit_fixtures_are_this_routes_answers(server: tuple[str, int], name: str, text: str) -> None:
    # frontend/tests/unit/calculators.test.ts words these two answers, for the balance of the front door's yes answer
    # (frontend/tests/unit/fixtures/front-door-yes.json, the basic t-shirt sample); they must stay the route's own.
    repo = Path(__file__).resolve().parents[2]
    assert call(server, "POST", "/api/samples", b"")[0] in (200, 201)
    shown = json.loads((repo / "frontend/tests/unit/fixtures/front-door-yes.json").read_text(encoding="utf-8"))["balance"]
    request = {"sequence": shown["sequence"], "scenario": shown["takt"]["inputs"],
               "stations": [station["op_ids"] for station in shown["stations"]],
               "skill": {"grades": shown["grades"], "operators": shown["operators"]}}
    fixture = json.loads((repo / f"frontend/tests/unit/fixtures/{name}.json").read_text(encoding="utf-8"))
    assert compare(server, request, text) == (200, fixture)
