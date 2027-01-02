"""SPEC S2, S9 and AC2 through the real wiring: HTTP to the API's takt route and back.

The known answers are SPEC.md's Known-answer checks, each with its tolerance there. Takt is pure available time ÷
demand; the target cycle line is takt × planned efficiency. A scenario with no available time or no demand is refused
before any division, and a blank is never read as 0.
"""

import http.client
import json
import sqlite3
from pathlib import Path
from typing import Any

import pytest


def post(server: tuple[str, int], body: bytes) -> tuple[int, Any]:
    host, port = server
    connection = http.client.HTTPConnection(host, port, timeout=10)
    try:
        connection.request("POST", "/api/takt", body=body, headers={"content-type": "application/json"})
        response = connection.getresponse()
        return response.status, json.loads(response.read())
    finally:
        connection.close()


def scenario(server: tuple[str, int], **inputs: Any) -> tuple[int, Any]:
    body = {"shift_min": 480, "breaks_min": 40, "downtime_min": 0, "demand_pieces": 85, "efficiency_pct": 85}
    body.update(inputs)
    return post(server, json.dumps({k: v for k, v in body.items() if v is not ...}).encode())


def test_shift_480_break_40_demand_85_gives_available_440_and_takt_5_18(server: tuple[str, int]) -> None:
    # SPEC known answer: available 440 min; takt 5.18 min, ±0.01 min (AllAboutLean, "How to determine Takt Times").
    status, body = scenario(server)
    assert status == 200
    assert body["available_min"] == 440
    assert body["takt_min"] == pytest.approx(5.18, abs=0.01)


def test_480_min_demand_240_gives_takt_2_00(server: tuple[str, int]) -> None:
    # SPEC known answer: takt 2.00 min, exact (Lean Enterprise Institute, Lean Lexicon, "Takt Time").
    status, body = scenario(server, breaks_min=0, demand_pieces=240)
    assert status == 200
    assert body["takt_min"] == 2.0


def test_takt_1_00_min_at_80_percent_gives_target_0_80_min(server: tuple[str, int]) -> None:
    # SPEC known answer: takt 60 s at 80% gives a target cycle of 48 s, exact (AllAboutLean, "Line Balancing Part 3");
    # in minutes, takt 1.00 and target 0.80.
    status, body = scenario(server, shift_min=60, breaks_min=0, demand_pieces=60, efficiency_pct=80)
    assert status == 200
    assert body["takt_min"] == 1.0
    assert body["efficiency"] == 0.8
    assert body["target_cycle_min"] == 0.8


def test_the_results_also_go_out_exact_and_the_shown_ones_are_for_display(server: tuple[str, int]) -> None:
    # 480 min at 85%, 500 a shift: takt 0.96, target 0.816 min exact, shown 0.82 (2 decimals, half up).
    status, body = scenario(server, breaks_min=0, demand_pieces=500)
    assert status == 200
    assert (body["takt_min"], body["target_cycle_min"]) == (0.96, 0.82)
    assert body["exact"] == {"available_min": "480", "takt_min": "24/25", "efficiency": "17/20",
                             "target_cycle_min": "102/125"}
    # 534 a shift: takt 0.898876..., shown 0.90; the target 0.764044... exact, shown 0.76, rounded from the exact
    # value, never from the shown 0.90 × 0.85 = 0.765 (the owner's display rule).
    _, body = scenario(server, breaks_min=0, demand_pieces=534)
    assert (body["takt_min"], body["target_cycle_min"], body["exact"]["target_cycle_min"]) == (0.9, 0.76, "68/89")


def test_takt_is_pure_and_the_target_line_is_takt_times_efficiency(server: tuple[str, int]) -> None:
    # The efficiency moves the target line only: takt stays available time ÷ demand (SPEC S2, D3).
    _, at_85 = scenario(server)
    _, at_100 = scenario(server, efficiency_pct=100)
    assert at_85["takt_min"] == at_100["takt_min"] == 5.18
    assert at_100["target_cycle_min"] == 5.18
    assert at_85["target_cycle_min"] == 4.4  # (88/17) × (0.85) = 4.4 exactly, shown as 4.40


def test_planned_downtime_comes_off_the_shift_too(server: tuple[str, int]) -> None:
    status, body = scenario(server, downtime_min=20)
    assert status == 200
    assert body["available_min"] == 420
    assert body["takt_min"] == 4.94  # (420) ÷ (85) = 4.941...


def test_each_shown_result_is_rounded_from_its_exact_value(server: tuple[str, int]) -> None:
    # 100 ÷ 3 = 33.333... is shown 33.33, and the target, (100/3) × (0.85) = 28.333..., shown 28.33.
    _, body = scenario(server, shift_min=100, breaks_min=0, demand_pieces=3)
    assert body["takt_min"] == 33.33
    assert body["target_cycle_min"] == 28.33
    assert body["decimals"] == {"available_min": 2, "takt_min": 2, "efficiency": 4, "target_cycle_min": 2, "pitch_min": 2}
    # Half up, as the page's toFixed rounds: 0.125 exactly is shown as 0.13.
    _, body = scenario(server, shift_min=1, breaks_min=0, demand_pieces=8, efficiency_pct=100)
    assert body["takt_min"] == 0.13
    # Pitch from the exact takt too: (440/85) × 3 = 15.529..., shown 15.53, not (5.18) × 3 = 15.54.
    _, body = scenario(server, packout_pieces=3)
    assert body["pitch_min"] == 15.53
    # Available time from the inputs as written: 480.015 − 0 − 0 is shown 480.02 (half up), though the float
    # 480.015 is 480.01499999...
    _, body = scenario(server, shift_min=480.015, breaks_min=0)
    assert (body["available_min"], body["exact"]["available_min"]) == (480.02, "96003/200")


def test_the_answer_echoes_the_inputs_it_used(server: tuple[str, int]) -> None:
    _, body = scenario(server)
    # The bundle size the request left out is the SPEC's 12 (D4); with no pack-out quantity there is no pitch.
    assert body["inputs"] == {"shift_min": 480, "breaks_min": 40, "downtime_min": 0, "demand_pieces": 85,
                              "efficiency_pct": 85, "bundle_pieces": 12, "packout_pieces": None}
    assert body["pitch_min"] is None


def test_demand_0_is_refused_before_any_division(server: tuple[str, int]) -> None:
    # SPEC known answer: no rule applies, refused before division (SPEC S9).
    status, body = scenario(server, demand_pieces=0)
    assert status == 422
    assert body == {"refused": [{"input": "demand_pieces", "reason": "not_positive"}]}


@pytest.mark.parametrize(("breaks", "downtime", "left"), [(480, 0, 0), (400, 100, -20)])
def test_no_available_time_is_refused_before_any_division_and_says_what_is_left(
        server: tuple[str, int], breaks: int, downtime: int, left: int) -> None:
    status, body = scenario(server, breaks_min=breaks, downtime_min=downtime)
    assert status == 422
    assert body == {"refused": [{"input": "available_min", "reason": "not_positive", "value": left}]}


@pytest.mark.parametrize("name", ["shift_min", "breaks_min", "downtime_min", "demand_pieces", "efficiency_pct"])
@pytest.mark.parametrize("blank", [None, ...], ids=["null", "missing"])
def test_a_blank_is_refused_as_blank_never_read_as_0(server: tuple[str, int], name: str, blank: Any) -> None:
    status, body = scenario(server, **{name: blank})
    assert status == 422
    assert body == {"refused": [{"input": name, "reason": "blank"}]}


def test_every_problem_is_named_at_once(server: tuple[str, int]) -> None:
    status, body = scenario(server, shift_min=None, breaks_min=-5, demand_pieces=0, efficiency_pct=120)
    assert status == 422
    assert body == {"refused": [
        {"input": "shift_min", "reason": "blank"},
        {"input": "breaks_min", "reason": "negative"},
        {"input": "demand_pieces", "reason": "not_positive"},
        {"input": "efficiency_pct", "reason": "over_100"},
    ]}


@pytest.mark.parametrize(("name", "value", "reason"), [
    ("shift_min", 0, "not_positive"),
    ("shift_min", -480, "not_positive"),
    ("downtime_min", -1, "negative"),
    ("demand_pieces", -85, "not_positive"),
    ("efficiency_pct", 0, "not_positive"),
    ("efficiency_pct", 100.5, "over_100"),
    ("demand_pieces", "85", "not_a_number"),
    ("demand_pieces", True, "not_a_number"),
])
def test_a_value_outside_its_range_is_refused_naming_its_input(
        server: tuple[str, int], name: str, value: Any, reason: str) -> None:
    status, body = scenario(server, **{name: value})
    assert status == 422
    assert body["refused"][0] == {"input": name, "reason": reason}


def test_a_number_json_cannot_hold_is_refused_not_carried(server: tuple[str, int]) -> None:
    status, body = post(server, b'{"shift_min": NaN, "breaks_min": 40, "downtime_min": 0, "demand_pieces": 85,'
                                b' "efficiency_pct": 85}')
    assert status == 422
    assert body == {"refused": [{"input": "shift_min", "reason": "not_a_number"}]}


def test_a_body_that_is_not_a_scenario_is_refused(server: tuple[str, int]) -> None:
    status, body = post(server, b"[480, 40]")
    assert status == 422
    assert body == {"refused": [{"input": "scenario", "reason": "not_an_object"}]}


def test_a_body_that_is_not_json_is_refused_by_name(server: tuple[str, int]) -> None:
    # Before the route reads it (app/main.py, json_body; tests/test_request_bodies.py for every route).
    assert post(server, b"not json") == (422, {"request_refused": [{"field": "request", "reason": "not_json"}]})


def test_a_takt_too_small_to_show_in_minutes_is_refused_not_shown_as_0(server: tuple[str, int]) -> None:
    status, body = scenario(server, shift_min=1, breaks_min=0, demand_pieces=1000)
    assert status == 422
    assert body == {"refused": [{"input": "takt_min", "reason": "too_small"}]}
    status, body = scenario(server, shift_min=1, breaks_min=0, demand_pieces=100, efficiency_pct=1)
    assert status == 422
    assert body == {"refused": [{"input": "target_cycle_min", "reason": "too_small"}]}


def test_a_scenario_is_not_kept(server: tuple[str, int], site: Path) -> None:
    # ALB2 works a scenario out and answers it; saving scenarios is not part of it.
    db = sqlite3.connect(site.parent / "test.db")
    try:
        before = db.execute("SELECT name FROM sqlite_master ORDER BY name").fetchall()
        rows = db.execute("SELECT COUNT(*) FROM sequence").fetchone()
        scenario(server)
        assert db.execute("SELECT name FROM sqlite_master ORDER BY name").fetchall() == before
        assert db.execute("SELECT COUNT(*) FROM sequence").fetchone() == rows
    finally:
        db.close()


# Extreme values the form's number field can send. Each is refused with a named code, naming the input or takt, never
# answered with a server error.

LARGEST = 1e13  # The bound in app/takt.py: a figure carried with 2 decimals keeps them only under 10^13.


def test_a_shift_too_large_to_keep_its_decimals_is_refused_naming_it(server: tuple[str, int]) -> None:
    status, body = scenario(server, shift_min=1e30)
    assert status == 422
    assert body == {"refused": [{"input": "shift_min", "reason": "too_large", "limit": LARGEST}]}


def test_a_demand_so_small_that_takt_is_too_large_is_refused_naming_takt(server: tuple[str, int]) -> None:
    # (440) ÷ (1e-300) = 4.4e302 min: a float, but far past what can keep 2 decimals.
    status, body = scenario(server, demand_pieces=1e-300)
    assert status == 422
    assert body == {"refused": [{"input": "takt_min", "reason": "too_large", "limit": LARGEST}]}


def test_a_takt_past_the_largest_float_is_refused_naming_takt(server: tuple[str, int]) -> None:
    # (440) ÷ (1e-320) is past the largest float, so the division gives infinity: refused, not rounded.
    status, body = scenario(server, demand_pieces=1e-320)
    assert status == 422
    assert body == {"refused": [{"input": "takt_min", "reason": "too_large", "limit": LARGEST}]}


def test_a_400_digit_integer_is_refused_as_too_large_not_as_not_a_number(server: tuple[str, int]) -> None:
    status, body = scenario(server, shift_min=10 ** 400)
    assert status == 422
    assert body == {"refused": [{"input": "shift_min", "reason": "too_large", "limit": LARGEST}]}


def test_the_largest_input_under_the_bound_is_still_worked_out(server: tuple[str, int]) -> None:
    status, body = scenario(server, shift_min=9_999_999_999_999, breaks_min=0, demand_pieces=1, efficiency_pct=100)
    assert status == 200
    assert body["takt_min"] == 9_999_999_999_999
