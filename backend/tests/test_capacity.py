"""Capacity in units and balance measures (SPEC S1, S2, S9, Expectations), over HTTP through the real balance routes,
the stored file and back.

Each known answer below is worked by hand from the formulas in app/capacity.py, and is labelled with where its
formula comes from; K-24 is a published answer. The sources, all retrieved 2026-12-10:
- output = manpower × hours × 60 × efficiency ÷ SMV, and the operators term: Islam et al. (2019), European Scientific
  Journal 15(33), p. 150, https://core.ac.uk/download/493002794.pdf (p. 151: 1380 × 5.5 ÷ (23 × 10 × 60) = 55%);
- target = (hours × 60 ÷ SMV) × line efficiency: ILO Factory Improvement Toolset, "Line balancing: Sewing room
  operations", 2019, p. 7, https://asiagarmenthub.net/resources/2021/sl8-line-balancing-sewing-room-operations-pdfen.pdf;
- balance efficiency, Σ ÷ (n × longest station): Han and Park (2025), APEM 20(2), p. 250 (Table 2 notes),
  https://www.apem-journal.org/Archives/2025/APEM20-2_239-253.pdf;
- earned ÷ attended, and the glossary's "operative performance", earned on standard ÷ minutes on standard: e-PG
  Pathshala (INFLIBNET), Apparel Production Management, Quadrant 4 glossary,
  https://vidyamitra.inflibnet.ac.in/data-server/eacharya-documents/56b0853a8ae36ca7bfe81449_INFIEP_79/29/LM/79-29-LM-V1-S1__references.pdf.

A known answer written with fewer decimals than the app shows is judged within half its last written place (a
tolerance stated with each); every figure the app shows follows staffing.figure, in full when its decimal ends, else
rounded half up to 2 places. The crew and parallel-operator rules (a crew does its step together and does not shorten
it; parallel operators each make whole pieces) are the app's, decided with the owner on 2026-12-27.
"""

import json
from decimal import Decimal
from typing import Any

import pytest

from tests.test_balance import load, post, sequence, step


def crewed(op: dict[str, Any], crew: int) -> dict[str, Any]:
    return {**op, "crew_size": crew}


def chain(times: list[float], crews: list[int] | None = None) -> list[dict[str, Any]]:
    """Steps S1, S2, … one after another, each at its basic minutes (allowances 0%, so allowed = basic)."""
    ops = []
    for n, minutes in enumerate(times, start=1):
        op = step(f"S{n}", "manual", minutes, [f"S{n - 1}"] if n > 1 else [])
        ops.append(crewed(op, crews[n - 1]) if crews else op)
    return ops


def scenario(shift: float, demand: float, efficiency: float = 85) -> dict[str, Any]:
    return {"shift_min": shift, "breaks_min": 0, "downtime_min": 0, "demand_pieces": demand, "efficiency_pct": efficiency}


def worked(server: tuple[str, int], key: str, times: list[float], plan: dict[str, Any], crews: list[int] | None = None,
           operators: list[dict[str, Any]] | None = None, actual: Any = None, one_each: bool = True) -> tuple[int, Any]:
    """The line through /api/balance/stations, one station per step when `one_each`, else all in one station."""
    ref = load(server, sequence(key, chain(times, crews), pf=0, md=0))
    names = [f"S{n}" for n in range(1, len(times) + 1)]
    body: dict[str, Any] = {"sequence": ref, "scenario": plan,
                            "stations": [[name] for name in names] if one_each else [names]}
    if operators is not None:
        body["skill"] = {"operators": operators}
    if actual is not None:
        body["actual"] = actual
    return post(server, "/api/balance/stations", body)


def capacity(server: tuple[str, int], *args: Any, **kwargs: Any) -> dict[str, Any]:
    status, body = worked(server, *args, **kwargs)
    assert status == 200, body
    return body["capacity"]


def near(text: str, written: str, half: str) -> bool:
    return abs(Decimal(text) - Decimal(written)) <= Decimal(half)


def test_k08_balance_efficiency_and_forecast_come_from_the_slowest_station_never_from_theoretical(
        server: tuple[str, int]) -> None:
    # Worked from the formulas (Islam p. 150; ILO p. 7; Han and Park p. 250): 6 operators, 360 operator-min an hour, 2.433 allowed
    # min per piece; the slowest station 0.6 min at a rate of 121% makes (60 × 1.21) ÷ 0.6 = 121 an hour. Theoretical
    # 360 ÷ 2.433 = 147.97; balance 121 ÷ 147.97 = 0.818; forecast 121 × 0.75 = 90.75, never 147.97 × 0.75 = 110.97.
    status, body = worked(server, "k-08", [0.6, 0.37, 0.37, 0.37, 0.37, 0.353], scenario(60, 60, 75),
                          operators=[{"name": "Operator 1", "rate_pct": 121, "station": 1}])
    assert status == 200, body
    line = body["capacity"]["line"]
    assert body["capacity"]["inputs"]["labour_min"] == "2.433"
    assert body["capacity"]["inputs"]["operators"] == 6
    assert (line["bottleneck"], line["per_hour"]) == (1, "121")
    assert line["theoretical_per_hour"] == "147.97"
    # 0.818 as written, ± 0.0005: 81.78% is 0.8178.
    assert line["balance_efficiency_pct"] == "81.78"
    assert near(line["balance_efficiency_pct"], "81.8", "0.05")
    assert line["forecast_per_hour"] == "90.75"
    assert "110.97" not in json.dumps(body)


def test_k09_and_k12_an_actual_result_gives_earned_on_standard_and_global_efficiency(server: tuple[str, int]) -> None:
    # Worked from the formulas (e-PG Pathshala; Islam p. 151): 350 pieces × 0.821 = 287.35 earned min; on standard
    # 287.35 ÷ (480 − (5 + 5)) = 61.1%; global 287.35 ÷ 480 = 59.9% (each ± 0.05 points as written).
    cap = capacity(server, "k-09", [0.821], scenario(480, 100),
                   actual={"pieces_made": 350, "minutes_worked": 480, "off_standard_min": [5, 5]})
    actual = cap["actual"]
    assert (actual["earned_min"], actual["off_standard_min"], actual["on_standard_min"]) == ("287.35", "10", "470")
    assert actual["on_standard_pct"] == "61.14"
    assert near(actual["on_standard_pct"], "61.1", "0.05")
    assert actual["global_pct"] == "59.86"
    assert near(actual["global_pct"], "59.9", "0.05")
    # K-12: off-standard items of 30, 40 and 30 min sum to 100 min (exact).
    cap = capacity(server, "k-12", [0.821], scenario(480, 100),
                   actual={"pieces_made": 350, "minutes_worked": 480, "off_standard_min": [30, 40, 30]})
    assert cap["actual"]["off_standard_items"] == ["30", "40", "30"]
    assert cap["actual"]["off_standard_min"] == "100"


def team(count: int, station: int = 1) -> list[dict[str, Any]]:
    """`count` operators at 100%, all at one station: parallel operators, each making whole pieces."""
    return [{"name": f"Operator {n}", "rate_pct": 100, "station": station} for n in range(1, count + 1)]


def test_k11_two_parallel_operators_at_one_station(server: tuple[str, int]) -> None:
    # The app's parallel rule, worked from manpower × 60 ÷ SMV (Islam p. 150): 2 × 60 ÷ 0.823 = 145.8 (± 0.05).
    cap = capacity(server, "k-11", [0.823], scenario(60, 100), operators=team(2))
    assert [o["name"] for o in cap["stations"][0]["operators"]] == ["Operator 1", "Operator 2"]
    assert (cap["stations"][0]["people"], cap["stations"][0]["cycle_min"]) == (2, "0.4115")
    assert cap["stations"][0]["per_hour"] == "145.81"
    assert near(cap["stations"][0]["per_hour"], "145.8", "0.05")
    assert cap["line"]["balance_efficiency_pct"] == "100"


def test_a_crew_does_its_step_together_and_does_not_shorten_it(server: tuple[str, int]) -> None:
    # The app's crew rule: a crew of 2 at 0.823 min makes 60 ÷ 0.823 = 72.90 an hour, not 145.81. Labour content
    # 0.823 × 2 = 1.646 person-min; theoretical 60 × 2 ÷ 1.646 = 72.90, so balance efficiency 100%.
    cap = capacity(server, "crew-two", [0.823], scenario(60, 100), crews=[2],
                   actual={"pieces_made": 70, "minutes_worked": 120})
    assert (cap["stations"][0]["people"], cap["stations"][0]["per_hour"]) == (2, "72.90")
    assert (cap["inputs"]["labour_min"], cap["line"]["theoretical_per_hour"]) == ("1.646", "72.90")
    assert cap["line"]["balance_efficiency_pct"] == "100"
    # Earned minutes count each of the crew's people: 70 × 1.646 = 115.22 over 120 worked, 96.02%.
    assert (cap["actual"]["earned_min"], cap["actual"]["global_pct"]) == ("115.22", "96.02")


def test_k13_pieces_per_operator_per_shift(server: tuple[str, int]) -> None:
    # Worked from the formula: 45 parallel operators at one station of 18 min, 100 min available: 45 × 100 ÷ 18 = 250
    # a shift; 250 ÷ 45 = 5.56 pieces per operator (exact as shown).
    line = capacity(server, "k-13", [18], scenario(100, 250), operators=team(45))["line"]
    assert line["per_shift"] == "250"
    assert line["per_operator_per_shift"] == "5.56"
    # Per hour: 45 × 60 ÷ 18 = 150; 150 ÷ 45 = 3.33.
    assert (line["per_hour"], line["per_operator_per_hour"]) == ("150", "3.33")


def test_k14_each_station_against_the_target_and_the_line_flagged_below_it(server: tuple[str, int]) -> None:
    # Worked from the formulas (Islam p. 150; ILO p. 7; ILO Cairo pp. 44-45, the bottleneck): steps 0.30 and 0.33 min, one operator
    # each, 80%, 9.6 h (576 min), target 1,588 a day. Station 1: 200 × 0.8 = 160/h, 1,536/day (97%); station 2:
    # 181.82 × 0.8 = 145.5/h (± 0.05), 1,396/day (± 0.5, 88%). The line's capacity is station 2's, below target.
    cap = capacity(server, "k-14", [0.30, 0.33], scenario(576, 1588, 80))
    first, second = cap["stations"]
    assert (first["per_hour"], first["forecast_per_hour"], first["forecast_per_shift"]) == ("200", "160", "1536")
    assert (second["per_hour"], second["forecast_per_hour"], second["forecast_per_shift"]) == ("181.82", "145.45", "1396.36")
    assert near(second["forecast_per_hour"], "145.5", "0.05")
    assert near(second["forecast_per_shift"], "1396", "0.5")
    # 97% and 88% as written, ± 0.5 points: each station's forecast per shift over the demand.
    assert near(str(Decimal(first["forecast_per_shift"]) / 1588 * 100), "97", "0.5")
    assert near(str(Decimal(second["forecast_per_shift"]) / 1588 * 100), "88", "0.5")
    line = cap["line"]
    assert (line["bottleneck"], line["forecast_per_hour"], line["forecast_per_shift"]) == (2, "145.45", "1396.36")
    assert line["short"] is True
    assert line["covers_pct"] == "87.93"
    # Demand 1588 ÷ 9.6 h = 165.42/h; gap 165.4167 − 145.4545 = 19.96/h, and 1588 − 1396.36 = 191.64 a shift.
    assert (line["demand_per_hour"], line["gap_per_hour"], line["gap_per_shift"]) == ("165.42", "19.96", "191.64")


@pytest.mark.parametrize(("name", "minutes", "per_hour", "written", "half"), [
    # K-15: 60 ÷ 0.30 = 200 (exact). K-23: 60 ÷ 0.1984 = 302.4 (± 0.05).
    ("k-15", 0.30, "200", "200", "0"),
    ("k-23", 0.1984, "302.42", "302.4", "0.05"),
])
def test_k15_k23_one_operator_at_one_station(server: tuple[str, int], name: str, minutes: float, per_hour: str,
                                             written: str, half: str) -> None:
    status, body = worked(server, name, [minutes], scenario(60, 100))
    assert status == 200, body
    assert body["capacity"]["line"]["per_hour"] == per_hour
    assert near(per_hour, written, half)
    # K-23: 252 must not appear among the capacity figures.
    assert "252" not in {value for value in body["capacity"]["line"].values() if isinstance(value, str)}


def test_k18_a_shift_from_a_bottleneck_of_72_1_seconds(server: tuple[str, int]) -> None:
    # Worked from the formula: 0.721 allowed min at a rate of 60% is 1.2017 min (72.1 s) for its operator; 420 ÷ 1.2017
    # = 349.5 a shift (± 0.05).
    line = capacity(server, "k-18", [0.721], scenario(420, 100),
                    operators=[{"name": "Operator 1", "rate_pct": 60, "station": 1}])["line"]
    assert line["per_shift"] == "349.51"
    assert near(line["per_shift"], "349.5", "0.05")


def test_k20_a_shift_before_and_after_a_faster_bottleneck(server: tuple[str, int]) -> None:
    # Worked from the formula: 7.5 h (450 min); 25.65 s = 0.4275 min gives 1,052.6 a shift, 19.014 s = 0.3169 min
    # 1,420.0 (each ± 0.05). The app shows no figure for the change between them, so none is checked.
    before = capacity(server, "k-20-before", [0.4275], scenario(450, 100))["line"]
    after = capacity(server, "k-20-after", [0.3169], scenario(450, 100))["line"]
    assert (before["per_shift"], after["per_shift"]) == ("1052.63", "1420.01")
    assert near(before["per_shift"], "1052.6", "0.05")
    assert near(after["per_shift"], "1420.0", "0.05")


def test_k22_a_target_above_capacity_is_flagged_with_its_gap(server: tuple[str, int]) -> None:
    # Worked from the formula: 60 ÷ 0.34 = 176.5/h (± 0.05) at 100%, against a target of 190/h: short by 13.53/h.
    line = capacity(server, "k-22", [0.34], scenario(60, 190, 100))["line"]
    assert line["per_hour"] == "176.47"
    assert near(line["per_hour"], "176.5", "0.05")
    assert (line["demand_per_hour"], line["short"], line["gap_per_hour"]) == ("190", True, "13.53")


def test_k24_islams_published_line_efficiency(server: tuple[str, int]) -> None:
    # Islam et al. (2019), p. 151: 1380 × 5.5 ÷ (23 × 10 × 60) = 55%. 23 operators on the line at SAM 5.5, here as 23
    # parallel operators at one station of 5.5 min, 600 min available; 13,800 operator-minutes worked.
    cap = capacity(server, "k-24", [5.5], scenario(600, 1380), operators=team(23),
                   actual={"pieces_made": 1380, "minutes_worked": 13800})
    assert cap["inputs"]["operators"] == 23
    assert (cap["actual"]["scenario_pct"], cap["actual"]["global_pct"]) == ("55", "55")


def test_output_is_the_slowest_stations_never_the_average(server: tuple[str, int]) -> None:
    # 0.2 and 0.6 min: the slowest makes 60 ÷ 0.6 = 100 an hour; the average station (0.4 min) would say 150.
    line = capacity(server, "slowest", [0.2, 0.6], scenario(60, 50))["line"]
    assert (line["bottleneck"], line["per_hour"]) == (2, "100")
    assert line["short"] is False
    assert (line["gap_per_hour"], line["gap_per_shift"]) == ("0", "0")


def test_the_proposal_route_answers_capacity_and_the_actual_result_too(server: tuple[str, int]) -> None:
    ref = load(server, sequence("propose-capacity", chain([0.5]), pf=0, md=0))
    status, body = post(server, "/api/balance", {"sequence": ref, "scenario": scenario(60, 60, 100),
                                                 "actual": {"pieces_made": 100, "minutes_worked": 60}})
    assert status == 200, body
    assert body["capacity"]["line"]["per_hour"] == "120"
    # 100 × 0.5 = 50 earned min over 60 worked: 83.33%.
    assert body["capacity"]["actual"]["global_pct"] == "83.33"


def test_a_line_with_no_time_to_work_answers_that_no_rule_applies(server: tuple[str, int]) -> None:
    cap = capacity(server, "no-time", [0], scenario(60, 60))
    assert (cap["line"], cap["reason"]) == (None, "no_station_time")
    assert cap["stations"][0]["per_hour"] is None


@pytest.fixture(scope="module")
def plain(server: tuple[str, int]) -> dict[str, Any]:
    return load(server, sequence("refusals", chain([0.5]), pf=0, md=0))


def ask(server: tuple[str, int], ref: dict[str, Any], actual: Any) -> tuple[int, Any]:
    return post(server, "/api/balance/stations", {"sequence": ref, "scenario": scenario(60, 60), "stations": [["S1"]],
                                                  "actual": actual})


@pytest.mark.parametrize(("actual", "problems"), [
    ({"pieces_made": 100, "minutes_worked": 0}, [("minutes_worked", None, "not_positive")]),
    ({"pieces_made": 100, "minutes_worked": -5}, [("minutes_worked", None, "negative")]),
    ({"pieces_made": None, "minutes_worked": 480}, [("pieces_made", None, "blank")]),
    ({"pieces_made": 100}, [("minutes_worked", None, "blank")]),
    ({"pieces_made": "100", "minutes_worked": 480}, [("pieces_made", None, "not_a_number")]),
    ({"pieces_made": -1, "minutes_worked": 480}, [("pieces_made", None, "negative")]),
    ({"pieces_made": 100, "minutes_worked": 480, "off_standard_min": [5, None]}, [("off_standard_min", 2, "blank")]),
    ({"pieces_made": 100, "minutes_worked": 480, "off_standard_min": [300, 200]},
     [("off_standard_min", None, "not_below_worked")]),
    # Equal leaves no minutes on standard: refused before the division too.
    ({"pieces_made": 100, "minutes_worked": 480, "off_standard_min": [480]},
     [("off_standard_min", None, "not_below_worked")]),
    ({"pieces_made": 1e13, "minutes_worked": 480}, [("pieces_made", None, "too_large")]),
])
def test_an_actual_result_the_rules_do_not_allow_is_refused_by_name(
        server: tuple[str, int], plain: dict[str, Any], actual: dict[str, Any], problems: list[tuple[Any, ...]]) -> None:
    status, body = ask(server, plain, actual)
    assert status == 422, body
    assert [(p["input"], p["index"], p["reason"]) for p in body["actual_refused"]] == problems


def test_a_refusal_over_minutes_worked_names_both_totals(server: tuple[str, int], plain: dict[str, Any]) -> None:
    status, body = ask(server, plain, {"pieces_made": 100, "minutes_worked": 480, "off_standard_min": [300, 200]})
    assert status == 422, body
    assert (body["actual_refused"][0]["total"], body["actual_refused"][0]["worked"]) == ("500", "480")


@pytest.mark.parametrize("actual", ["480", {"pieces_made": 1, "minutes_worked": 480, "off_standard_min": 5}])
def test_an_actual_part_the_page_could_not_send_is_refused_in_words(
        server: tuple[str, int], plain: dict[str, Any], actual: Any) -> None:
    status, body = ask(server, plain, actual)
    assert status == 422, body
    assert body["errors"][0].startswith("actual: ")


def test_a_percentage_shows_at_most_two_decimals_rounded_half_up_as_planned_efficiency_does(server: tuple[str, int]) -> None:
    # 1000 pieces × 0.63 = 630 earned min over 1152 worked: 54.6875%, shown 54.69 (the page's planned-efficiency
    # display, half up); the earned minutes and other figures keep staffing.figure's rule.
    cap = capacity(server, "percent-places", [0.63], scenario(576, 1588, 80),
                   actual={"pieces_made": 1000, "minutes_worked": 1152})
    assert (cap["actual"]["earned_min"], cap["actual"]["global_pct"]) == ("630", "54.69")
