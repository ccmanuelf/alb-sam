"""The front door's answer, through the real wiring: HTTP to the API, the API to SQLite and the stored sample files,
and back (SPEC S1, AC8; app/front_door.py). Every figure is the engineer screens' own: the people needed and the gap
are the balance route's for the same scenario, and the line target is capacity.line_target's, the function the balance
measures' theoretical output comes from."""

import http.client
import json
from fractions import Fraction
from pathlib import Path
from typing import Any

import pytest

from app.capacity import line_target

REPO = Path(__file__).resolve().parents[2]
BASIC = {"key": "sample-basic-t-shirt", "version": 1}
PLACKET = {"key": "sample-placket-t-shirt", "version": 1}
# The shift the front door starts from (frontend/src/lib/frontDoor.ts, SHIFT_START), the SPEC's known answer's.
SHIFT = {"shift_min": 480, "breaks_min": 0, "downtime_min": 0, "efficiency_pct": 85, "bundle_pieces": 12}


def post(server: tuple[str, int], path: str, body: Any = None, raw: bytes | None = None) -> tuple[int, Any]:
    connection = http.client.HTTPConnection(*server, timeout=20)
    try:
        payload = raw if raw is not None else (None if body is None else json.dumps(body).encode())
        connection.request("POST", path, body=payload, headers={"content-type": "application/json"})
        response = connection.getresponse()
        return response.status, json.loads(response.read())
    finally:
        connection.close()


def ask(server: tuple[str, int], sequence: dict[str, Any], demand: Any, people: Any, **shift: Any) -> tuple[int, Any]:
    return post(server, "/api/front-door", {"sequence": sequence, "scenario": {**SHIFT, **shift, "demand_pieces": demand},
                                            "people_present": people})


@pytest.fixture(scope="module")
def loaded(server: tuple[str, int]) -> None:
    assert post(server, "/api/samples")[0] == 201
    # A draft, which the front door does not answer for.
    draft = json.loads((REPO / "format/examples/valid/product-1-v3.json").read_text(encoding="utf-8"))
    draft["sequence"] = {**draft["sequence"], "key": "front-door-draft", "version": 1, "based_on_version": None,
                         "status": "draft"}
    assert post(server, "/api/sequences", raw=json.dumps(draft).encode())[0] == 201


def test_the_known_answer_basic_t_shirt_12_people_480_min_85_percent_is_715_8_and_842_1_at_100(
        server: tuple[str, int], loaded: None) -> None:
    # SPEC › Known-answer checks: line target 715.8 pieces (842.1 at 100%), ± 0.1.
    status, body = ask(server, BASIC, 800, 12)
    assert status == 200
    assert abs(Fraction(body["target"]["per_shift"]) - Fraction("715.8")) <= Fraction("0.1")
    assert abs(Fraction(body["target"]["per_shift_100"]) - Fraction("842.1")) <= Fraction("0.1")
    assert (body["target"]["people"], body["target"]["short"], body["target"]["gap_per_shift"]) == (12, True, "84.21")
    assert body["answer"] == "no"


def test_people_needed_and_the_gap_are_the_balance_routes_for_the_same_scenario(
        server: tuple[str, int], loaded: None) -> None:
    for sequence, demand, people in ((BASIC, 800, 12), (BASIC, 400, 10), (PLACKET, 300, 10)):
        status, body = ask(server, sequence, demand, people)
        assert status == 200
        scenario = {**SHIFT, "demand_pieces": demand}
        status, proposed = post(server, "/api/balance", {"sequence": sequence, "scenario": scenario})
        assert status == 200
        # The proposed stations, then the stations screen's own route with the answer's parallel operators.
        assert [s["op_ids"] for s in body["balance"]["stations"]] == [s["op_ids"] for s in proposed["stations"]]
        status, balance = post(server, "/api/balance/stations", {
            "sequence": sequence, "scenario": scenario, "stations": [s["op_ids"] for s in proposed["stations"]],
            "skill": {"operators": body["balance"]["operators"]}})
        assert status == 200
        assert body["balance"] == balance
        if not body["balance"]["operators"]:
            assert body["balance"] == proposed
        line = balance["capacity"]["line"]
        assert body["people_needed"] == balance["people_total"]
        assert body["forecast"] == {key: line[key] for key in (
            "bottleneck", "bottleneck_cycle_min", "per_shift", "forecast_per_shift", "short", "gap_per_shift")}
        assert body["people_short"] == max(balance["people_total"] - people, 0)


def test_each_station_past_the_exact_target_gets_ceil_cycle_over_target_parallel_operators(
        server: tuple[str, int], loaded: None) -> None:
    # 800 a shift: target 0.51 (51/100). S70, 0.522996 min, alone in station 7 by the samples' step links, gets
    # ceil(1.025...) = 2; S120, 0.764004, alone in station 12, gets ceil(1.498...) = 2; every other station is under
    # the line and keeps its one operator at 100%.
    _, body = ask(server, BASIC, 800, 12)
    balance = body["balance"]
    assert balance["takt"]["exact"]["target_cycle_min"] == "51/100"
    assert [(op["name"], op["station"], op["rate_pct"]) for op in balance["operators"]] == [
        ("7-1", 7, 100), ("7-2", 7, 100), ("12-1", 12, 100), ("12-2", 12, 100)]
    assert [(s["op_ids"], s["cycle_min"]) for s in balance["stations"] if s["number"] in (7, 12)] == [
        (["S70"], "0.261498"), (["S120"], "0.382002")]
    assert not any(s["over_target"] for s in balance["stations"])


def test_no_with_too_few_people_once_parallel_operators_bring_every_station_under_the_line(
        server: tuple[str, int], loaded: None) -> None:
    # 800 a shift: two steps, 0.764004 and 0.522996 min, are longer than the 0.51 min target cycle; two operators at
    # each make the forecast cover, with 20 people needed (18 stations, the samples' step links keeping the build
    # order). 12 present: no, 8 short; the balance with its 20 people is 0 short, so the headline is the 12 present's
    # line target (test_the_headline_is_for_the_people_present, below).
    status, body = ask(server, BASIC, 800, 12)
    assert status == 200
    assert (body["answer"], body["people_needed"], body["people_short"]) == ("no", 20, 8)
    assert (body["forecast"]["forecast_per_shift"], body["forecast"]["short"], body["forecast"]["gap_per_shift"]) == (
        "801.58", False, "0")
    assert body["forecast"]["gap_per_shift"] == body["balance"]["capacity"]["line"]["gap_per_shift"]
    _, body = ask(server, BASIC, 800, 20)
    assert (body["answer"], body["people_short"]) == ("yes", 0)
    _, body = ask(server, BASIC, 800, 30)
    assert (body["answer"], body["people_needed"], body["people_short"]) == ("yes", 20, 0)


def test_600_a_shift_14_people_make_620_06(server: tuple[str, int], loaded: None) -> None:
    # Target 0.68 (17/25): S120, 0.764004 min, gets two operators; 13 stations, 14 people; the slowest station is then
    # S80 + S90, 0.657996 min, so 60 ÷ 0.657996 × 0.85 × 8 = 620.06 pieces a shift.
    status, body = ask(server, BASIC, 600, 14)
    assert status == 200
    assert (body["answer"], body["people_needed"], body["people_short"]) == ("yes", 14, 0)
    assert (body["forecast"]["bottleneck_cycle_min"], body["forecast"]["forecast_per_shift"]) == ("0.657996", "620.06")
    assert body["forecast"]["short"] is False
    _, body = ask(server, BASIC, 600, 13)
    assert (body["answer"], body["people_short"]) == ("no", 1)


def test_the_headline_is_for_the_people_present(server: tuple[str, int], loaded: None) -> None:
    # 800 a shift, 12 present, 20 needed: the balance's forecast, 801.58, counts 8 people who are not there, so the
    # headline is what the 12 make by the line target, 12 × 480 × 0.85 ÷ 6.840 = 715.79, 84.21 short of 800.
    status, body = ask(server, BASIC, 800, 12)
    assert status == 200
    assert (body["answer"], body["people_short"]) == ("no", 8)
    assert body["headline"] == {"basis": "present", "pieces_per_shift": "715.79", "short": True, "gap_per_shift": "84.21"}
    assert (body["headline"]["pieces_per_shift"], body["headline"]["gap_per_shift"]) == (
        body["target"]["per_shift"], body["target"]["gap_per_shift"])
    assert Fraction(body["headline"]["gap_per_shift"]) == 800 - Fraction(body["target"]["per_shift"])
    # 600 a shift, 14 present, 14 needed: enough people, so the headline is the proposed balance's forecast.
    _, body = ask(server, BASIC, 600, 14)
    assert body["answer"] == "yes"
    assert body["headline"] == {"basis": "balance", "pieces_per_shift": "620.06", "short": False, "gap_per_shift": "0"}
    # 600 a shift, 13 present: one short, and the line target of the 13, 775.44, covers 600: no, 0 pieces short.
    _, body = ask(server, BASIC, 600, 13)
    assert (body["answer"], body["people_short"]) == ("no", 1)
    assert body["headline"] == {"basis": "present", "pieces_per_shift": "775.44", "short": False, "gap_per_shift": "0"}


@pytest.mark.parametrize(("demand", "shown", "exact", "people", "forecast"), [
    (500, 0.82, "102/125", 11, "534.03"), (534, 0.76, "68/89", 11, "534.03")])
def test_stations_are_sized_against_the_exact_target_not_the_shown_one(
        server: tuple[str, int], loaded: None, demand: int, shown: float, exact: str, people: int, forecast: str) -> None:
    # 480 min at 85%: 500 a shift gives a target of 0.816 min, shown 0.82; 534 gives 0.76404..., shown 0.76 (from the
    # exact value). Sized against a shown figure above the exact one, the slowest station would be past the true line
    # and the answer a wrong no.
    status, body = ask(server, BASIC, demand, people)
    assert status == 200
    takt = body["balance"]["takt"]
    assert (takt["target_cycle_min"], takt["exact"]["target_cycle_min"]) == (shown, exact)
    assert Fraction(exact) == Fraction(480, demand) * Fraction(85, 100)
    assert (body["answer"], body["people_needed"], body["people_short"]) == ("yes", people, 0)
    assert (body["forecast"]["forecast_per_shift"], body["forecast"]["short"]) == (forecast, False)
    assert all(Fraction(s["cycle_min"]) <= Fraction(exact) for s in body["balance"]["stations"])


def test_a_station_between_the_exact_and_the_shown_target_is_flagged_past_the_line(
        server: tuple[str, int], loaded: None) -> None:
    # 500 a shift: target 0.816 min, shown 0.82. Station 9, S140 + S170 = 0.818 min, is under the shown figure but past
    # the line, by 0.002 min. The stations keep the samples' step links (S170 follows S140).
    stations = [["S10", "S20"], ["S50", "S30"], ["S60", "S40"], ["S70"], ["S80", "S90"], ["S100", "S110"], ["S120"],
                ["S130"], ["S140", "S170"], ["S150"], ["S180", "S160"], ["S190"]]
    status, body = post(server, "/api/balance/stations", {"sequence": BASIC, "scenario": {**SHIFT, "demand_pieces": 500},
                                                          "stations": stations})
    assert status == 200
    assert (body["stations"][8]["cycle_min"], body["stations"][8]["over_target"]) == ("0.818", True)
    assert [f for f in body["flags"] if f["reason"] == "station_past_target"] == [
        {"reason": "station_past_target", "station": 9, "cycle_min": "0.818", "over_by_min": "0.002"}]


@pytest.mark.parametrize(("sequence", "first", "seams", "station"), [
    (BASIC, ["S10", "S20"], "S120", 7), (PLACKET, ["S60"], "S250", 19)])
def test_with_the_samples_step_links_the_side_seams_are_not_in_station_1(
        server: tuple[str, int], loaded: None, sequence: dict[str, Any], first: list[str], seams: str,
        station: int) -> None:
    # Known answer: the samples' step links are the Sequence builder's estimate of standard build order (its main
    # 7825686, backend/app/sample-files/SOURCES.md). With them, at the front door's shift and 500 a shift, the side
    # seams (the basic t-shirt's S120, the placket t-shirt's S250) come after the steps they follow, not alone in
    # station 1 as they were when the files had no links. Exact station numbers and step ids.
    status, body = ask(server, sequence, 500, 30)
    assert status == 200
    stations = body["balance"]["stations"]
    assert stations[0]["op_ids"] == first
    assert [s["number"] for s in stations if seams in s["op_ids"]] == [station]
    assert "no_step_links" not in [f["reason"] for f in body["balance"]["flags"]]


def test_the_line_target_at_100_per_hour_is_the_theoretical_output_the_balance_measures_show(
        server: tuple[str, int], loaded: None) -> None:
    # The proposed balance's people as the people present: one function, so the figures agree.
    _, first = ask(server, BASIC, 400, 1)
    people = first["people_needed"]
    _, body = ask(server, BASIC, 400, people)
    assert body["target"]["per_hour_100"] == body["balance"]["capacity"]["line"]["theoretical_per_hour"]


def test_yes_when_the_people_present_reach_the_people_needed_and_the_forecast_covers(
        server: tuple[str, int], loaded: None) -> None:
    status, body = ask(server, BASIC, 400, 10)
    assert status == 200
    assert (body["answer"], body["people_needed"], body["people_short"]) == ("yes", 9, 0)
    assert body["forecast"]["short"] is False
    # One person fewer than needed: no, one short, though the forecast still covers.
    _, body = ask(server, BASIC, 400, 8)
    assert (body["answer"], body["people_short"], body["forecast"]["short"]) == ("no", 1, False)


@pytest.mark.parametrize("sequence", [BASIC, PLACKET])
def test_a_yes_always_has_its_line_target_at_or_above_the_demand(server: tuple[str, int], loaded: None,
                                                                 sequence: dict[str, Any]) -> None:
    seen = set()
    for demand in (50, 120, 200, 260, 300, 350, 400, 450, 600, 800):
        for people in (3, 6, 9, 12, 15, 20):
            _, body = ask(server, sequence, demand, people)
            seen.add(body["answer"])
            if body["answer"] == "yes":
                assert Fraction(body["target"]["per_shift"]) >= demand
                assert body["target"]["short"] is False
    assert seen == {"yes", "no"}


def test_the_line_target_rule_on_its_own_inputs() -> None:
    # 12 people, labour content 6.84 min, 480 min at 85%: 12 × 8 × 60 × 0.85 ÷ 6.84 = 715.79 (Islam et al., p. 150).
    scenario = {"exact": {"available_min": "480", "efficiency": "17/20"}, "inputs": {"demand_pieces": 700.0}}
    target = line_target(12, Fraction("6.84"), scenario)
    assert target == {"people": 12, "per_hour_100": "105.26", "per_shift_100": "842.11", "per_shift": "715.79",
                      "demand_per_shift": "700", "short": False, "gap_per_shift": "0"}
    assert line_target(12, Fraction(0), scenario) is None


@pytest.mark.parametrize(("people", "reason"), [(None, "blank"), (0, "not_positive"), (-3, "not_positive"),
                                                (1.5, "not_whole"), (True, "not_a_number"), ("12", "not_a_number"),
                                                (10001, "too_large"), (10 ** 400, "too_large")])
def test_people_present_are_refused_by_name(server: tuple[str, int], loaded: None, people: Any, reason: str) -> None:
    status, body = ask(server, BASIC, 400, people)
    assert status == 422
    assert [(p["input"], p["reason"]) for p in body["refused"]] == [("people_present", reason)]


def test_a_scenario_with_no_demand_is_refused_before_any_division_with_the_people_together(
        server: tuple[str, int], loaded: None) -> None:
    status, body = ask(server, BASIC, 0, None)
    assert status == 422
    assert [(p["input"], p["reason"]) for p in body["refused"]] == [("demand_pieces", "not_positive"),
                                                                     ("people_present", "blank")]


def test_a_draft_a_missing_sequence_and_a_request_not_an_object_are_refused(server: tuple[str, int], loaded: None) -> None:
    status, body = ask(server, {"key": "front-door-draft", "version": 1}, 400, 10)
    assert status == 422
    assert body["errors"] == ["sequence: version 1 of 'front-door-draft' is a draft; the front door answers for"
                              " released versions"]
    status, _ = ask(server, {"key": "sample-basic-t-shirt", "version": 9}, 400, 10)
    assert status == 404
    status, body = post(server, "/api/front-door", [1, 2])
    assert status == 422
    assert body["errors"] == ["request: not an object"]


@pytest.mark.parametrize(("name", "demand", "people"), [("front-door-no", 800, 12), ("front-door-yes", 400, 10)])
def test_the_frontend_unit_fixtures_are_this_routes_answers(server: tuple[str, int], loaded: None, name: str,
                                                            demand: int, people: int) -> None:
    # frontend/tests/unit/front-door.test.ts words these two answers; they must stay the route's own.
    fixture = json.loads((REPO / f"frontend/tests/unit/fixtures/{name}.json").read_text(encoding="utf-8"))
    status, body = ask(server, BASIC, demand, people)
    assert status == 200
    assert body == fixture
