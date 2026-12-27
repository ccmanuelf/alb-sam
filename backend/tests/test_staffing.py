"""Skill, crews and machine counts (SPEC S6, D6, S9), over HTTP through the real balance routes, the stored file and
back. One example is a published known answer: Prasanta Sarkar's own, from "How to Calculate Machine Requirements for
Sewing Operations?", Online Clothing Study,
https://www.onlineclothingstudy.com/2011/10/how-to-calculate-machine-requirement.html (retrieved 2026-12-27), whose
formula is machines = (A × C) ÷ (B × 60 × D). The others are made up for these tests and worked by hand from the rules
in app/staffing.py:

    step time for its operator = (allowed minutes) ÷ ((grade on the step, or else rate, %) ÷ (100))
    station cycle              = (60) ÷ (sum over its operators of ((60) ÷ (station time for that operator)))
    station people             = (its operators) × (the largest crew size among its steps)
    machines needed            = ((machine time per piece) × (demand)) ÷ ((available time) × (planned efficiency))
    whole machines             = the exact machines needed rounded up (the app's rule)

the machine time per piece adding unattended run time per SPEC S6, which is not in Sarkar's formula; the grades from
the ILO Factory Improvement Toolset, "Setting new lines: Sewing room operations", 2019, p. 17, Table 2. A figure whose
division does not end is shown rounded half up to 2 decimals. The rules marked the app's, and the cycle and people rules
above (a crew does its step together; parallel operators each make whole pieces), were decided with the owner on
2026-12-27.
"""

from fractions import Fraction
from typing import Any

import pytest

from app.staffing import figure
from tests.test_balance import TARGET_080, load, post, sequence, step


def tooled(op: dict[str, Any], tool: str | None = None, run: float | None = None, crew: int | None = None) -> dict[str, Any]:
    if tool is not None:
        op["machine_tool"] = tool
    if run is not None:
        op["machine_run_min"] = run
    if crew is not None:
        op["crew_size"] = crew
    return op


def answer(server: tuple[str, int], ref: dict[str, Any], scenario: dict[str, Any], skill: Any = None,
           stations: list[list[str]] | None = None, move: dict[str, Any] | None = None) -> tuple[int, Any]:
    body: dict[str, Any] = {"sequence": ref, "scenario": scenario}
    if skill is not None:
        body["skill"] = skill
    if stations is None:
        return post(server, "/api/balance", body)
    return post(server, "/api/balance/stations", {**body, "stations": stations, **({"move": move} if move else {})})


# Sarkar's worked example (the page above): 800 pieces, SMV 0.45 min, 8 h (480 min), 70%:
# (800 × 0.45) ÷ (480 × 0.70) = 360 ÷ 336 = 1.0714…, printed on the page as "1.07 Machines".
SARKAR = {"shift_min": 480, "breaks_min": 0, "downtime_min": 0, "demand_pieces": 800, "efficiency_pct": 70}


def test_sarkars_published_example_gives_his_machines_needed(server: tuple[str, int]) -> None:
    ref = load(server, sequence("sarkar", [tooled(step("S1", "machine_held", 0.45, []), "Lockstitch")], pf=0, md=0))
    status, body = answer(server, ref, SARKAR)
    assert status == 200, body
    [machine] = body["machines"]
    # 1.0714… rounded half up to 2 places: the page's printed figure.
    assert machine["needed"] == "1.07"
    # Whole machines are the exact machines needed rounded up, the app's rule.
    assert machine["whole"] == 2


# K-06, a worked check, not a published answer: worked by hand from the formula above, with the run time term of SPEC
# S6. 7.25 min per piece on one machine type (6 allowed, 1.25 run), 400 pieces, 480 min, 65%:
# (7.25 × 400) ÷ (480 × 0.65) = 2900 ÷ 312 = 9.2948…, shown rounded to 9.29, 10 whole machines.
K06 = {"shift_min": 480, "breaks_min": 0, "downtime_min": 0, "demand_pieces": 400, "efficiency_pct": 65}


@pytest.fixture(scope="module")
def k06(server: tuple[str, int]) -> dict[str, Any]:
    return load(server, sequence("k-06", [tooled(step("M1", "machine_held", 6, []), "Lockstitch", 1.25)], pf=0, md=0))


def test_k06_worked_from_the_formula_gives_machines_needed_and_whole_machines_rounded_up(
        server: tuple[str, int], k06: dict[str, Any]) -> None:
    status, body = answer(server, k06, K06)
    assert status == 200, body
    assert body["machines"] == [{"machine_tool": "Lockstitch", "op_ids": ["M1"], "allowed_min": "6", "run_min": "1.25",
                                 "piece_min": "7.25", "needed": "9.29", "whole": 10}]
    assert body["machine_inputs"] == {"demand_pieces": "400", "available_min": "480", "efficiency": "0.65"}
    # Run time keeps the machine busy, not the operator: the station's time for its operator is the allowed 6 only.
    assert (body["stations"][0]["operators"][0]["operator_min"], body["stations"][0]["cycle_min"]) == ("6", "6")


def test_a_machine_type_is_summed_over_its_steps_and_a_step_with_no_machine_needs_none(server: tuple[str, int]) -> None:
    # Allowed at 0% allowances = basic. Lockstitch: (0.5 + 0.3) + (0.2 run) = 1.0 min; overlock 0.25. Takt 1.00 at
    # 100%: available 60, demand 60. Lockstitch needed (1.0 × 60) ÷ (60 × 1) = 1 exactly; overlock 0.25.
    ref = load(server, sequence("two-tools", [
        tooled(step("A", "machine_held", 0.5, []), "Lockstitch", 0.2),
        tooled(step("B", "manual", 0.4, ["A"])),
        tooled(step("C", "machine_held", 0.3, ["B"]), "Lockstitch"),
        tooled(step("D", "machine_held", 0.25, ["C"]), "Overlock"),
    ], pf=0, md=0))
    status, body = answer(server, ref, {**TARGET_080, "efficiency_pct": 100})
    assert status == 200, body
    assert [(m["machine_tool"], m["op_ids"], m["piece_min"], m["needed"], m["whole"]) for m in body["machines"]] == [
        ("Lockstitch", ["A", "C"], "1", "1", 1), ("Overlock", ["D"], "0.25", "0.25", 1)]


@pytest.fixture(scope="module")
def two(server: tuple[str, int]) -> dict[str, Any]:
    # X 0.6 allowed (crew 2), Y 0.15 allowed (crew 1), at 0% allowances; target 0.80: X then Y, both in station 1.
    return load(server, sequence("skill-two", [tooled(step("X", "manual", 0.6, []), crew=2),
                                               tooled(step("Y", "manual", 0.15, ["X"]), crew=1)], pf=0, md=0))


def test_a_grade_divides_the_allowed_minutes_of_its_step(server: tuple[str, int], two: dict[str, Any]) -> None:
    # X at grade B: 0.6 ÷ (60 ÷ 100) = 1 min; Y at the rate, 100%: 0.15. Station 1.15 min, past 0.80 by 0.35.
    skill = {"operators": [{"name": "Ana", "rate_pct": 100, "station": 1, "grades": {"X": "B"}}]}
    status, body = answer(server, two, TARGET_080, skill)
    assert status == 200, body
    station = body["stations"][0]
    assert station["operators"][0]["steps_operator"] == [
        {"op_id": "X", "grade": "B", "pct": "60", "operator_min": "1", "operator_min_value": 1.0},
        {"op_id": "Y", "grade": None, "pct": "100", "operator_min": "0.15", "operator_min_value": 0.15}]
    assert (station["operators"][0]["name"], station["operators"][0]["operator_min"], station["cycle_min"],
            station["over_target"], station["over_by_min"]) == ("Ana", "1.15", "1.15", True, "0.35")
    assert {"reason": "station_past_target", "station": 1, "cycle_min": "1.15", "over_by_min": "0.35"} in body["flags"]
    # The stations themselves are still proposed on allowed minutes.
    assert station["allowed_min"] == "0.75"
    assert body["grades"] == [{"name": "A", "pct": 100}, {"name": "B", "pct": 60}, {"name": "C", "pct": 40}]


def test_a_rate_divides_every_step_of_the_station(server: tuple[str, int], two: dict[str, Any]) -> None:
    # 80%: 0.6 ÷ 0.8 = 0.75 and 0.15 ÷ 0.8 = 0.1875; station 0.9375. At 90%: 0.75 ÷ 0.9 = 0.8333…, rounded to 0.83.
    status, body = answer(server, two, TARGET_080, {"operators": [{"name": "Ana", "rate_pct": 80, "station": 1}]})
    assert status == 200, body
    assert [s["operator_min"] for s in body["stations"][0]["operators"][0]["steps_operator"]] == ["0.75", "0.1875"]
    assert body["stations"][0]["operators"][0]["operator_min"] == "0.9375"
    status, body = answer(server, two, TARGET_080, {"operators": [{"name": "Ana", "rate_pct": 90, "station": 1}]})
    assert status == 200, body
    assert body["stations"][0]["operators"][0]["operator_min"] == "0.83"
    assert body["stations"][0]["operators"][0]["rate_pct"] == "90"


def test_without_operators_every_station_is_worked_at_100_percent(server: tuple[str, int], two: dict[str, Any]) -> None:
    status, body = answer(server, two, TARGET_080)
    assert status == 200, body
    station = body["stations"][0]
    [only] = station["operators"]
    assert (only["name"], only["rate_pct"], only["operator_min"], station["cycle_min"], station["allowed_min"]) == (
        None, "100", "0.75", "0.75", "0.75")
    assert body["operators"] == []


def test_with_one_operator_a_stations_people_are_its_largest_crew_and_the_line_sums_them(server: tuple[str, int], two: dict[str, Any]) -> None:
    status, body = answer(server, two, TARGET_080)
    assert status == 200, body
    assert [s["people"] for s in body["stations"]] == [2]
    assert body["people_total"] == 2
    # Y in a station of its own: 2 + 1 people.
    status, body = answer(server, two, TARGET_080, stations=[["X", "Y"]], move={"op_id": "Y", "to": 2})
    assert status == 200, body
    assert [s["people"] for s in body["stations"]] == [2, 1]
    assert body["people_total"] == 3
    assert [s["crew_size"] for s in body["steps"]] == [2, 1]


def test_parallel_operators_share_a_station_each_making_whole_pieces(server: tuple[str, int], two: dict[str, Any]) -> None:
    # The app's rule (2026-12-27): Ana at 100% and Luis at 50% both work station 1 (X 0.6 crew 2, Y 0.15), each the
    # whole station on different pieces. Ana 0.75 min, Luis 0.75 ÷ 0.5 = 1.5 min. Output 60 ÷ 0.75 + 60 ÷ 1.5 = 80 + 40
    # = 120 an hour, so the cycle is 60 ÷ 120 = 0.5 min, within 0.80. People: 2 operators × the largest crew, 2 = 4.
    skill = {"operators": [{"name": "Ana", "rate_pct": 100, "station": 1}, {"name": "Luis", "rate_pct": 50, "station": 1}]}
    status, body = answer(server, two, TARGET_080, skill)
    assert status == 200, body
    station = body["stations"][0]
    assert [(o["name"], o["operator_min"]) for o in station["operators"]] == [("Ana", "0.75"), ("Luis", "1.5")]
    assert (station["cycle_min"], station["over_target"], station["people"], body["people_total"]) == ("0.5", False, 4, 4)
    # Each step's part of the cycle: 0.5 × the average of its shares, (0.6 ÷ 0.75 + 1.2 ÷ 1.5) ÷ 2 = 0.8: 0.4; Y 0.1.
    assert [(line["op_id"], line["cycle_min"]) for line in station["steps_cycle"]] == [("X", "0.4"), ("Y", "0.1")]
    assert [(o["name"], o["station"]) for o in body["operators"]] == [("Ana", 1), ("Luis", 1)]
    assert body["capacity"]["stations"][0]["per_hour"] == "120"
    # Luis alone is past the line, at 1.5 min against 0.80: flagged on the station's cycle, not on one operator's time.
    status, body = answer(server, two, TARGET_080, {"operators": [{"name": "Luis", "rate_pct": 50, "station": 1}]})
    assert status == 200, body
    assert {"reason": "station_past_target", "station": 1, "cycle_min": "1.5", "over_by_min": "0.7"} in body["flags"]


def test_a_grade_counts_only_for_the_parallel_operator_who_has_it(server: tuple[str, int], two: dict[str, Any]) -> None:
    # Ana at grade B on X: 0.6 ÷ 0.6 + 0.15 = 1.15 min; Luis at 100%: 0.75. Output 60 ÷ 1.15 + 60 ÷ 0.75 = 52.17… + 80.
    skill = {"operators": [{"name": "Ana", "station": 1, "grades": {"X": "B"}}, {"name": "Luis", "station": 1}]}
    status, body = answer(server, two, TARGET_080, skill)
    assert status == 200, body
    assert [o["operator_min"] for o in body["stations"][0]["operators"]] == ["1.15", "0.75"]
    assert body["capacity"]["stations"][0]["per_hour"] == figure(Fraction(60) / Fraction(115, 100) + 80)


def test_a_crew_size_left_out_of_the_file_counts_as_one(server: tuple[str, int], k06: dict[str, Any]) -> None:
    status, body = answer(server, k06, K06)
    assert status == 200, body
    assert (body["stations"][0]["people"], body["people_total"]) == (1, 1)


def test_an_operator_moves_with_its_station_and_one_whose_station_is_dropped_has_none(
        server: tuple[str, int], two: dict[str, Any]) -> None:
    skill = {"operators": [{"name": "Ana", "rate_pct": 100, "station": 1}, {"name": "Luis", "rate_pct": 50, "station": 2}]}
    # Y alone in station 2, Luis's: Y to station 1 empties station 2, so Luis is left with no station.
    status, body = answer(server, two, TARGET_080, skill, stations=[["X"], ["Y"]], move={"op_id": "Y", "to": 1})
    assert status == 200, body
    assert [(o["name"], o["station"]) for o in body["operators"]] == [("Ana", 1), ("Luis", None)]
    # X alone in station 1, Ana's: X to the new station 3 would put it after Y, which must follow it, so refused. Move
    # Y to a new station instead, from [[X], [Y]]: nothing is dropped, Ana and Luis keep theirs.
    status, body = answer(server, two, TARGET_080, skill, stations=[["X"], ["Y"]], move={"op_id": "Y", "to": 3})
    assert status == 200, body
    assert [(o["name"], o["station"]) for o in body["operators"]] == [("Ana", 1), ("Luis", None)]
    assert [[o["name"] for o in s["operators"]] for s in body["stations"]] == [["Ana"], [None]]


def test_a_proposal_leaves_an_operator_past_the_last_station_with_none(server: tuple[str, int], two: dict[str, Any]) -> None:
    skill = {"operators": [{"name": "Ana", "station": 1}, {"name": "Luis", "station": 4}]}
    status, body = answer(server, two, TARGET_080, skill)
    assert status == 200, body
    assert [(o["name"], o["rate_pct"], o["station"]) for o in body["operators"]] == [("Ana", 100, 1), ("Luis", 100, None)]


def test_an_edited_grade_list_is_used(server: tuple[str, int], two: dict[str, Any]) -> None:
    skill = {"grades": [{"name": "A", "pct": 100}, {"name": "Trainee", "pct": 75}],
             "operators": [{"name": "Ana", "rate_pct": 100, "station": 1, "grades": {"X": "Trainee"}}]}
    status, body = answer(server, two, TARGET_080, skill)
    assert status == 200, body
    assert body["stations"][0]["operators"][0]["steps_operator"][0]["operator_min"] == "0.8"
    assert body["grades"] == skill["grades"]


@pytest.mark.parametrize(("skill", "problem"), [
    ({"operators": [{"name": "Ana", "rate_pct": 0, "station": 1}]},
     {"field": "operator", "index": 1, "name": "Ana", "input": "rate_pct", "reason": "not_positive"}),
    ({"operators": [{"name": "Ana", "rate_pct": -5, "station": 1}]},
     {"field": "operator", "index": 1, "name": "Ana", "input": "rate_pct", "reason": "not_positive"}),
    ({"operators": [{"name": "Ana", "rate_pct": 200.5, "station": 1}]},
     {"field": "operator", "index": 1, "name": "Ana", "input": "rate_pct", "reason": "over_200"}),
    ({"operators": [{"name": "Ana", "rate_pct": None, "station": 1}]},
     {"field": "operator", "index": 1, "name": "Ana", "input": "rate_pct", "reason": "blank"}),
    ({"operators": [{"name": "Ana", "rate_pct": "90", "station": 1}]},
     {"field": "operator", "index": 1, "name": "Ana", "input": "rate_pct", "reason": "not_a_number"}),
    ({"operators": [{"name": "  ", "rate_pct": 90, "station": 1}]},
     {"field": "operator", "index": 1, "name": None, "input": "name", "reason": "blank"}),
    ({"operators": [{"name": "Ana", "station": 1}, {"name": "Ana", "station": 2}]},
     {"field": "operator", "index": 2, "name": "Ana", "input": "name", "reason": "repeated"}),
    ({"operators": [{"name": "Ana", "station": 1, "grades": {"X": "D"}}]},
     {"field": "operator", "index": 1, "name": "Ana", "input": "grade", "reason": "grade_not_in_list", "op_id": "X", "grade": "D"}),
    ({"operators": [{"name": "Ana", "station": 1, "grades": {"Q": "A"}}]},
     {"field": "operator", "index": 1, "name": "Ana", "input": "grade", "reason": "not_a_step", "op_id": "Q"}),
    ({"grades": [{"name": "A", "pct": 0}]}, {"field": "grade", "index": 1, "name": "A", "input": "pct", "reason": "not_positive"}),
    ({"grades": [{"name": "A", "pct": 201}]}, {"field": "grade", "index": 1, "name": "A", "input": "pct", "reason": "over_200"}),
    ({"grades": [{"name": "A", "pct": None}]}, {"field": "grade", "index": 1, "name": "A", "input": "pct", "reason": "blank"}),
    ({"grades": [{"name": "", "pct": 50}]}, {"field": "grade", "index": 1, "name": None, "input": "name", "reason": "blank"}),
    ({"grades": [{"name": "A", "pct": 100}, {"name": "A", "pct": 50}]},
     {"field": "grade", "index": 2, "name": "A", "input": "name", "reason": "repeated"}),
])
def test_a_rate_grade_or_name_the_rules_do_not_allow_is_refused_by_name(
        server: tuple[str, int], two: dict[str, Any], skill: dict[str, Any], problem: dict[str, Any]) -> None:
    for stations in (None, [["X", "Y"]]):
        status, body = answer(server, two, TARGET_080, skill, stations=stations)
        assert status == 422
        assert body == {"skill_refused": [problem]}


def test_a_rate_of_exactly_200_percent_is_allowed(server: tuple[str, int], two: dict[str, Any]) -> None:
    status, body = answer(server, two, TARGET_080, {"operators": [{"name": "Ana", "rate_pct": 200, "station": 1}]})
    assert status == 200, body
    assert body["stations"][0]["operators"][0]["operator_min"] == "0.375"


@pytest.mark.parametrize("skill", ["fast", {"operators": "Ana"}, {"operators": [{"name": "Ana", "station": 0}]},
                                   {"operators": [{"name": "Ana", "grades": ["B"]}]}])
def test_a_skill_part_the_page_could_not_have_sent_is_refused_in_words(
        server: tuple[str, int], two: dict[str, Any], skill: Any) -> None:
    status, body = answer(server, two, TARGET_080, skill)
    assert status == 422
    assert body["errors"][0].startswith("skill: ")


@pytest.mark.parametrize(("change", "refused"), [
    ({"demand_pieces": 0}, {"input": "demand_pieces", "reason": "not_positive"}),
    ({"shift_min": 30, "breaks_min": 30}, {"input": "available_min", "reason": "not_positive", "value": 0.0}),
])
def test_a_scenario_with_no_available_time_or_demand_is_refused_before_any_machine_count(
        server: tuple[str, int], k06: dict[str, Any], change: dict[str, Any], refused: dict[str, Any]) -> None:
    status, body = answer(server, k06, {**K06, **change})
    assert status == 422
    assert body == {"refused": [refused]}


@pytest.mark.parametrize(("value", "shown"), [
    (Fraction(2900, 312), "9.29"), (Fraction(9001, 1000), "9.001"), (Fraction(9, 1), "9"), (Fraction(1, 3), "0.33"),
    (Fraction(2, 3), "0.67"), (Fraction(1, 8), "0.125"), (Fraction(0), "0"), (Fraction(1, 1000) / 3, "0.00"),
    (Fraction(7, 6), "1.17"), (Fraction(2, 9), "0.22"), (Fraction(20005, 9000), "2.22"), (Fraction(1999, 900), "2.22"),
    (Fraction(5999, 3000), "2.00"), (Fraction(3001, 1500), "2.00"), (Fraction(899, 9), "99.89"),
    (Fraction(8999, 900), "10.00"), (Fraction(1, 300), "0.00"), (Fraction(1, 198), "0.01"),
])
def test_a_figure_is_exact_when_its_division_ends_and_rounded_half_up_to_2_places_when_not(
        value: Fraction, shown: str) -> None:
    assert figure(value) == shown


def test_whole_machines_are_worked_from_the_exact_machines_needed_not_the_shown_figure(server: tuple[str, int]) -> None:
    # 1 min per piece, 481 pieces, 480 min, 100%: needed (1 × 481) ÷ (480 × 1) = 1.00208…, shown 1.00; the exact value
    # is past 1, so 2 whole machines, not 1.
    ref = load(server, sequence("past-one", [tooled(step("M1", "machine_held", 1, []), "Lockstitch")], pf=0, md=0))
    scenario = {"shift_min": 480, "breaks_min": 0, "downtime_min": 0, "demand_pieces": 481, "efficiency_pct": 100}
    status, body = answer(server, ref, scenario)
    assert status == 200, body
    [machine] = body["machines"]
    assert (machine["needed"], machine["whole"]) == ("1.00", 2)


def test_each_figure_the_chart_draws_also_goes_out_as_a_float_so_a_rounded_one_is_not_drawn_low(
        server: tuple[str, int]) -> None:
    # Four steps of 0.184 at 90%: each 0.20444…, rounded to 0.20, so the shown texts add to 0.80, at the 0.80 target
    # and not past it; the exact station time is 0.8177…, past it. The floats add up past the target, as the flag says.
    ref = load(server, sequence("round-draw", [step("P", "manual", 0.184, []), step("Q", "manual", 0.184, ["P"]),
                                               step("R", "manual", 0.184, ["Q"]), step("S", "manual", 0.184, ["R"])],
                                pf=0, md=0))
    skill = {"operators": [{"name": "Ana", "rate_pct": 90, "station": 1}]}
    status, body = answer(server, ref, TARGET_080, skill, stations=[["P", "Q", "R", "S"]])
    assert status == 200, body
    station = body["stations"][0]
    assert [line["operator_min"] for line in station["operators"][0]["steps_operator"]] == ["0.20"] * 4
    # The chart draws the cycle's parts: with one operator, each step's time for that operator.
    assert [line["cycle_min"] for line in station["steps_cycle"]] == ["0.20"] * 4
    assert station["over_target"] is True
    assert (station["cycle_min"], station["over_by_min"]) == ("0.82", "0.02")
    assert sum(float(line["cycle_min"]) for line in station["steps_cycle"]) <= 0.80
    drawn = sum(line["cycle_min_value"] for line in station["steps_cycle"])
    assert drawn > 0.80
    assert station["cycle_min_value"] == pytest.approx(0.736 / 0.9)


def test_a_grade_on_a_step_that_left_its_operators_station_is_dropped_and_named(
        server: tuple[str, int], two: dict[str, Any]) -> None:
    # Ana at station 1 with grade B on Y; Y moves to a new station 2, so the grade is dropped and named.
    skill = {"operators": [{"name": "Ana", "rate_pct": 100, "station": 1, "grades": {"X": "A", "Y": "B"}}]}
    status, body = answer(server, two, TARGET_080, skill, stations=[["X", "Y"]], move={"op_id": "Y", "to": 2})
    assert status == 200, body
    assert body["grades_dropped"] == [{"operator": "Ana", "op_id": "Y", "grade": "B"}]
    assert body["operators"][0]["grades"] == {"X": "A"}
    # Y is worked at 100% by station 2, which names no operator: 0.15, not 0.15 ÷ 0.6.
    assert body["stations"][1]["operators"][0]["operator_min"] == "0.15"
    # With the grade where it counts, nothing is dropped.
    status, body = answer(server, two, TARGET_080, skill, stations=[["X", "Y"]])
    assert status == 200, body
    assert body["grades_dropped"] == []
