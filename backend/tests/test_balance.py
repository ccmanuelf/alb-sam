"""Stations by the ranked positional weight method, and hand moves (SPEC S3, D2, AC3), over HTTP through the real
routes, the stored file and back.

The method: positional weight = (the step's allowed minutes) + (the allowed minutes of every step that follows it);
steps heaviest first, each to the first station not earlier than its predecessors' that stays within the target cycle,
else a new station (Supriyono, Suryanto, Hendra and Efendi (2020), SINTEK 14(2), p. 124,
https://jurnal.umj.ac.id/index.php/sintek/article/download/7598/5104; Kayar and Akyalçın (2014), Fibres & Textiles in
Eastern Europe 22, 6(108), p. 12,
https://yadda.icm.edu.pl/baztech/element/bwmeta1.element.baztech-f3f5399d-46ba-4903-98ba-a8e59a91fd90/c/FTEE_108_8.pdf;
both retrieved 2026-12-10). The example below is made up for this test and worked by hand from that rule.
"""

import copy
import http.client
import json
import random
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

REPO = Path(__file__).resolve().parents[2]
VALID = sorted((REPO / "format" / "examples" / "valid").glob("*.json"))
TEMPLATE = json.loads(VALID[0].read_text(encoding="utf-8"))

# Takt 1.00 min and a target cycle of 0.80 min (shift 60, no breaks or downtime, demand 60, efficiency 80%).
TARGET_080 = {"shift_min": 60, "breaks_min": 0, "downtime_min": 0, "demand_pieces": 60, "efficiency_pct": 80}


def post(server: tuple[str, int], path: str, body: Any) -> tuple[int, Any]:
    connection = http.client.HTTPConnection(*server, timeout=30)
    try:
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        connection.request("POST", path, body=data, headers={"content-type": "application/json"})
        response = connection.getresponse()
        return response.status, json.loads(response.read())
    finally:
        connection.close()


def step(op_id: str, kind: str, basic: float, predecessors: list[str], per_bundle: bool = False) -> dict[str, Any]:
    return {"op_id": op_id, "step": 10, "phase": "assembly", "operation": f"Step {op_id}", "kind": kind,
            "predecessors": predecessors, "method": "typed", "basic_time_min": basic,
            "time_basis": "per_bundle" if per_bundle else "per_piece", "source": "entered"}


def sequence(key: str, operations: list[dict[str, Any]], pf: float = 15, md: float = 5) -> dict[str, Any]:
    data = copy.deepcopy(TEMPLATE)
    data["sequence"].update({"key": key, "version": 1, "based_on_version": None, "status": "draft"})
    data["settings"].update({"personal_fatigue_percent": pf, "machine_delay_percent": md})
    data["operations"] = operations
    data.pop("flags", None)
    return data


def load(server: tuple[str, int], data: dict[str, Any]) -> dict[str, Any]:
    """Loads a sequence this module has not loaded before: new to the module's own database, so 201."""
    status, body = post(server, "/api/sequences", json.dumps(data).encode())
    assert status == 201, body
    return {"key": data["sequence"]["key"], "version": data["sequence"]["version"]}


@pytest.fixture(scope="module")
def examples(server: tuple[str, int]) -> dict[str, dict[str, Any]]:
    """The shared valid example files, each loaded once for the whole module, by file name without .json."""
    return {path.stem: load(server, json.loads(path.read_text(encoding="utf-8"))) for path in VALID}


def propose(server: tuple[str, int], ref: dict[str, Any], scenario: dict[str, Any] = TARGET_080) -> dict[str, Any]:
    status, body = post(server, "/api/balance", {"sequence": ref, "scenario": scenario})
    assert status == 200, body
    return body


def move(server: tuple[str, int], ref: dict[str, Any], stations: list[list[str]], op_id: str, to: int,
         scenario: dict[str, Any] = TARGET_080) -> tuple[int, Any]:
    return post(server, "/api/balance/stations", {"sequence": ref, "scenario": scenario, "stations": stations,
                                                  "move": {"op_id": op_id, "to": to}})


def layout(body: dict[str, Any]) -> list[list[str]]:
    return [station["op_ids"] for station in body["stations"]]


def numbers(item: Any) -> Any:
    """The answer with every figure of minutes read as the exact decimal it is, so figures compare as numbers."""
    if isinstance(item, list):
        return [numbers(i) for i in item]
    if isinstance(item, dict):
        return {k: Decimal(v) if k in ("allowed_min", "weight_min", "over_by_min", "cycle_min") else numbers(v) for k, v in item.items()}
    return item


def d(*values: str) -> list[Decimal]:
    return [Decimal(v) for v in values]


# The hand-worked example, at 15% personal and fatigue and 5% machine delay, target cycle 0.80 min, bundle size 12.
#   step  kind      basic  allowed  predecessors   positional weight
#   A     manual    0.20   0.230    -              0.230+0.600+0.300+0.115+0.460+0.240+0.115 = 2.060
#   B     machine   0.50   0.600    A              0.600+0.115+0.460+0.115 = 1.290
#   C     machine   0.25   0.300    A              0.300+0.460+0.240+0.115 = 1.115
#   G     bundle    1.20   0.115    B              0.115+0.460+0.115 = 0.690 (1.380 per bundle ÷ 12 pieces)
#   D     manual    0.40   0.460    C, G           0.460+0.115 = 0.575
#   E     machine   0.20   0.240    C              0.240+0.115 = 0.355
#   F     manual    0.10   0.115    D, E           0.115
#   H     manual    0.80   0.920    -              0.920
# Rank: A, B, C, H, G, D, E, F.
#   A -> station 1 (0.230).  B: station 1 would be 0.830 > 0.80 -> new station 2 (0.600).
#   C: after A (station 1), 0.530 -> station 1.  H: 0.920 fits nowhere -> new station 3, longer than the target.
#   G: after B (station 2), 0.715 -> station 2.
#   D: after C (1) and G (2): station 2 would be 1.175, station 3 1.380 -> new station 4 (0.460).
#   E: after C (1): 0.770 -> station 1.  F: after D (4) and E (1): 0.575 -> station 4.
# Waiting per piece, from the slowest station (3, 0.920): 0.150, 0.205, 0, 0.345.
HAND = [
    step("A", "manual", 0.2, []),
    step("B", "machine_held", 0.5, ["A"]),
    step("C", "machine_held", 0.25, ["A"]),
    step("G", "bundle_handling", 1.2, ["B"], per_bundle=True),
    step("D", "manual", 0.4, ["C", "G"]),
    step("E", "machine_held", 0.2, ["C"]),
    step("F", "manual", 0.1, ["D", "E"]),
    step("H", "manual", 0.8, []),
]


@pytest.fixture(scope="module")
def hand(server: tuple[str, int]) -> dict[str, Any]:
    return load(server, sequence("hand-worked", HAND))


def test_the_hand_worked_example_gives_the_stations_derived_by_hand(server: tuple[str, int], hand: dict[str, Any]) -> None:
    body = propose(server, hand)
    figures = numbers(body)
    assert [(s["op_id"], s["allowed_min"], s["weight_min"], s["rank"]) for s in figures["steps"]] == [
        ("A", *d("0.230", "2.060"), 1), ("B", *d("0.600", "1.290"), 2), ("C", *d("0.300", "1.115"), 3),
        ("H", *d("0.920", "0.920"), 4), ("G", *d("0.115", "0.690"), 5), ("D", *d("0.460", "0.575"), 6),
        ("E", *d("0.240", "0.355"), 7), ("F", *d("0.115", "0.115"), 8),
    ]
    assert [(s["op_id"], s["time_basis"], s["bundle_allowed_min"]) for s in body["steps"] if s["op_id"] in "BG"] == [
        ("B", "per_piece", None), ("G", "per_bundle", "1.38")]
    assert body["bundle_pieces"] == 12
    assert [(s["number"], s["op_ids"], s["allowed_min"], s["over_target"]) for s in figures["stations"]] == [
        (1, ["A", "C", "E"], Decimal("0.770"), False),
        (2, ["B", "G"], Decimal("0.715"), False),
        (3, ["H"], Decimal("0.920"), True),
        (4, ["D", "F"], Decimal("0.575"), False),
    ]
    assert figures["flags"] == [
        {"reason": "step_longer_than_target", "op_id": "H", "station": 3, "allowed_min": Decimal("0.920")},
        {"reason": "station_past_target", "station": 3, "cycle_min": Decimal("0.920"), "over_by_min": Decimal("0.120")},
    ]
    # Exact figures, written as the page shows them: no trailing zeros, no exponent.
    assert [s["allowed_min"] for s in body["stations"]] == ["0.77", "0.715", "0.92", "0.575"]
    assert [s["waiting_min"] for s in body["stations"]] == ["0.15", "0.205", "0", "0.345"]
    assert "left_out" not in body
    assert body["takt"]["takt_min"] == 1.0
    assert body["takt"]["target_cycle_min"] == 0.8
    assert body["moved"] is None


def test_a_sequence_with_steps_and_no_step_links_is_flagged_and_still_balanced(server: tuple[str, int]) -> None:
    # Three steps and no predecessor anywhere: the proposal has no build order to keep, so it warns; the stations are
    # still proposed (heaviest first, 0.345 + 0.23 + 0.115 = 0.69 min fits the 0.80 target) and a hand move still runs.
    loose = load(server, sequence("no-links", [step("A", "manual", 0.2, []), step("B", "manual", 0.3, []),
                                               step("C", "manual", 0.1, [])]))
    body = propose(server, loose)
    assert body["flags"] == [{"reason": "no_step_links"}]
    assert [s["op_ids"] for s in body["stations"]] == [["B", "A", "C"]]
    status, moved = move(server, loose, layout(body), "C", 2)
    assert status == 200, moved
    assert [s["op_ids"] for s in moved["stations"]] == [["B", "A"], ["C"]]
    assert moved["flags"] == [{"reason": "no_step_links"}]
    # One link is enough to keep a build order, and a single step has none to keep: no flag either way.
    linked = load(server, sequence("one-link", [step("A", "manual", 0.2, []), step("B", "manual", 0.3, ["A"]),
                                                step("C", "manual", 0.1, [])]))
    assert propose(server, linked)["flags"] == []
    single = load(server, sequence("one-step", [step("A", "manual", 0.2, [])]))
    assert propose(server, single)["flags"] == []


def test_a_move_that_puts_a_step_before_its_predecessor_is_refused_naming_both(
        server: tuple[str, int], hand: dict[str, Any]) -> None:
    stations = layout(propose(server, hand))
    # B to station 1 is fine (A is there); C to station 2 too. D to station 1 is not: C is there, but G is in 2.
    status, body = move(server, hand, stations, "D", 1)
    assert status == 422
    assert body == {"move_refused": [{"reason": "predecessor_later", "op_id": "D", "station": 1, "other": "G",
                                      "other_station": 2, "to": 1}]}
    # And the other way round: A after B, which follows it.
    status, body = move(server, hand, stations, "A", 2)
    assert status == 422
    assert body["move_refused"] == [
        {"reason": "follower_earlier", "op_id": "A", "station": 2, "other": "C", "other_station": 1, "to": 2},
    ]


def test_a_move_past_the_target_line_is_made_and_flagged(server: tuple[str, int], hand: dict[str, Any]) -> None:
    stations = layout(propose(server, hand))
    status, body = move(server, hand, stations, "H", 4)
    assert status == 200, body
    # Station 3 is left empty, dropped, and the rest numbered again.
    figures = numbers(body)
    assert [(s["number"], s["op_ids"], s["allowed_min"]) for s in figures["stations"]] == [
        (1, ["A", "C", "E"], Decimal("0.770")), (2, ["B", "G"], Decimal("0.715")),
        (3, ["H", "D", "F"], Decimal("1.495")),
    ]
    assert {"reason": "station_past_target", "station": 3, "cycle_min": Decimal("1.495"),
            "over_by_min": Decimal("0.695")} in figures["flags"]
    assert body["moved"] == {"op_id": "H", "from": 3, "to": 3}


def test_a_step_can_move_to_a_new_station_at_the_end(server: tuple[str, int], hand: dict[str, Any]) -> None:
    stations = layout(propose(server, hand))
    status, body = move(server, hand, stations, "F", 5)
    assert status == 200, body
    assert layout(body) == [["A", "C", "E"], ["B", "G"], ["H"], ["D"], ["F"]]
    assert body["moved"] == {"op_id": "F", "from": 4, "to": 5}


def test_without_a_move_the_stations_are_worked_out_again_against_a_new_target(
        server: tuple[str, int], hand: dict[str, Any]) -> None:
    stations = layout(propose(server, hand))
    # Target 0.50 min: shift 60, demand 60, efficiency 50%.
    status, body = post(server, "/api/balance/stations", {"sequence": hand, "scenario": {**TARGET_080, "efficiency_pct": 50},
                                                          "stations": stations})
    assert status == 200, body
    assert layout(body) == stations
    assert [s["over_target"] for s in body["stations"]] == [True, True, True, True]


@pytest.mark.parametrize(("stations", "message"), [
    ([["A", "C", "E"], ["B", "G"], ["H"]], "stations: D, F are in no station"),
    ([["A", "C", "E", "G"], ["B"], ["H"], ["D", "F"]], "stations: G is in station 1, earlier than B in station 2, which it must follow"),
    ([["A", "C", "E", "A"], ["B", "G"], ["H"], ["D", "F"]], "stations: A is in more than one place"),
    ([["A", "C", "E", "Z"], ["B", "G"], ["H"], ["D", "F"]], "stations: 'Z' is not a step of this sequence"),
    ([["C", "E"], ["A", "B", "G"], ["H"], ["D", "F"]], "stations: C is in station 1, earlier than A in station 2, which it must follow"),
])
def test_stations_the_page_could_not_have_sent_are_refused_in_words(
        server: tuple[str, int], hand: dict[str, Any], stations: list[list[str]], message: str) -> None:
    status, body = post(server, "/api/balance/stations", {"sequence": hand, "scenario": TARGET_080, "stations": stations})
    assert status == 422
    assert message in body["errors"]


def test_a_move_to_a_station_that_does_not_exist_is_refused(server: tuple[str, int], hand: dict[str, Any]) -> None:
    stations = layout(propose(server, hand))
    status, body = move(server, hand, stations, "F", 6)
    assert status == 422
    assert body == {"errors": ["move: station 6 does not exist; give 1 to 4, or 5 for a new station"]}


def test_a_sequence_not_loaded_is_not_found(server: tuple[str, int]) -> None:
    status, _ = post(server, "/api/balance", {"sequence": {"key": "never-loaded", "version": 1}, "scenario": TARGET_080})
    assert status == 404


def test_a_scenario_refused_by_takt_is_refused_here_too(server: tuple[str, int], hand: dict[str, Any]) -> None:
    status, body = post(server, "/api/balance", {"sequence": hand, "scenario": {**TARGET_080, "demand_pieces": 0}})
    assert status == 422
    assert body == {"refused": [{"input": "demand_pieces", "reason": "not_positive"}]}


# A body that is not JSON is refused before the route reads it (tests/test_request_bodies.py).
@pytest.mark.parametrize("raw", [b"[1]", b'{"scenario": {}}'])
def test_a_body_that_is_not_a_balance_request_is_refused(server: tuple[str, int], raw: bytes) -> None:
    status, body = post(server, "/api/balance", raw)
    assert status == 422
    assert body["errors"]


def test_nothing_is_kept(server: tuple[str, int], hand: dict[str, Any], site: Path) -> None:
    import sqlite3
    db = sqlite3.connect(site.parent / "test.db")
    try:
        before = db.execute("SELECT name FROM sqlite_master ORDER BY name").fetchall()
        rows = db.execute("SELECT COUNT(*) FROM sequence").fetchone()
        stations = layout(propose(server, hand))
        move(server, hand, stations, "H", 4)
        assert db.execute("SELECT name FROM sqlite_master ORDER BY name").fetchall() == before
        assert db.execute("SELECT COUNT(*) FROM sequence").fetchone() == rows
    finally:
        db.close()


# The property: no proposed balance ever breaks a predecessor, and every accepted hand move keeps it so, on the shared
# valid example files and on made-up ones. Checked against the file itself: the predecessors are read from the file,
# not taken from the app's answer. Every step is balanced, a step per bundle with its share per piece.

def must_follow(data: dict[str, Any]) -> dict[str, set[str]]:
    """For each step, every step before it in the file's predecessors, directly or through others."""
    ops = {op["op_id"]: op for op in data["operations"]}
    found: dict[str, set[str]] = {}

    def before(name: str) -> set[str]:
        if name not in found:
            found[name] = set()
            for pred in ops[name]["predecessors"]:
                found[name] |= before(pred) | {pred}
        return found[name]

    return {name: before(name) for name in ops}


def check(data: dict[str, Any], body: dict[str, Any]) -> None:
    order = must_follow(data)
    where = {op_id: s["number"] for s in body["stations"] for op_id in s["op_ids"]}
    assert sorted(where) == sorted(order), "every step sits in exactly one station"
    assert sum(len(s["op_ids"]) for s in body["stations"]) == len(order)
    for name, earlier in order.items():
        for pred in earlier:
            assert where[pred] <= where[name], f"{name} in station {where[name]} before {pred} in {where[pred]}"
    allowed = {s["op_id"]: Decimal(s["allowed_min"]) for s in body["steps"]}
    for station in body["stations"]:
        assert Decimal(station["allowed_min"]) == sum(allowed[i] for i in station["op_ids"])


def made_up(seed: int) -> dict[str, Any]:
    rng = random.Random(seed)
    operations = []
    for n in range(rng.randint(1, 14)):
        earlier = [op["op_id"] for op in operations]
        preds = rng.sample(earlier, k=min(len(earlier), rng.choice([0, 1, 1, 2, 3])))
        kind = rng.choice(["manual", "machine_held", "machine_held", "bundle_handling"])
        operations.append(step(f"P{n}", kind, rng.choice([0, 0.05, 0.1, 0.15, 0.2, 0.35, 0.5, 0.8, 1.1]), preds,
                               per_bundle=kind == "bundle_handling" and rng.random() < 0.7))
    rng.shuffle(operations)  # the file's order need not follow the predecessors
    return sequence(f"made-up-{seed}", operations, pf=rng.choice([0, 10, 15]), md=rng.choice([0, 5]))


# Bundle sizes whose divisions end (10, 8, 20), so every share is shown exactly and a station's total is the sum of its
# steps' shown figures; a share whose division does not end is tested on its own (test_bundles.py).
SCENARIOS = [{**TARGET_080, "bundle_pieces": 10}, {**TARGET_080, "efficiency_pct": 30, "bundle_pieces": 8},
             {**TARGET_080, "demand_pieces": 20, "bundle_pieces": 20}]


CASES = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in VALID} | {f"made-up-{s}": made_up(s) for s in range(25)}


@pytest.mark.parametrize("name", list(CASES))
def test_no_proposed_balance_or_accepted_move_breaks_a_predecessor(
        server: tuple[str, int], examples: dict[str, dict[str, Any]], name: str) -> None:
    data = CASES[name]
    # A shared example is already loaded, once, by the module fixture; a made-up sequence is loaded here, once.
    ref = examples[name] if name in examples else load(server, data)
    rng = random.Random(data["sequence"]["key"])
    for scenario in SCENARIOS:
        body = propose(server, ref, scenario)
        check(data, body)
        target = Decimal(str(body["takt"]["target_cycle_min"]))
        for station in body["stations"]:
            # Within the target, or a single step longer than the target on its own.
            within = Decimal(station["allowed_min"]) <= target
            assert within or len(station["op_ids"]) == 1, station
        # Random hand moves: each is either refused for a real break, or made and still breaks nothing.
        stations = layout(body)
        for _ in range(6):
            if not stations:
                break
            op_id = rng.choice([i for s in stations for i in s])
            to = rng.randint(1, len(stations) + 1)
            status, moved = move(server, ref, stations, op_id, to, scenario)
            if status == 200:
                check(data, moved)
                stations = layout(moved)
            else:
                assert status == 422, moved
                problem = moved["move_refused"][0]
                order = must_follow(data)
                pair = {problem["op_id"], problem["other"]}
                assert any(a in order[b] for a in pair for b in pair if a != b)


def test_a_station_that_reaches_the_target_exactly_is_within_it(
        server: tuple[str, int], examples: dict[str, dict[str, Any]]) -> None:
    # product-2-v1: S10 0.230, S20 0.600, S25 0.180 allowed; target 0.41 min (shift 41, demand 100, efficiency 100%).
    # S10 -> station 1; S20 is longer than 0.41 -> station 2, flagged; S25 after S10: (0.230) + (0.180) = 0.410,
    # exactly the target, so within it -> station 1. S30, 1.380 per bundle ÷ 12 = 0.115 per piece, after S20 and S25:
    # station 2 would be 0.715 -> new station 3.
    ref = examples["product-2-v1-shared-predecessor"]
    body = propose(server, ref, {**TARGET_080, "shift_min": 41, "demand_pieces": 100, "efficiency_pct": 100})
    assert layout(body) == [["S10", "S25"], ["S20"], ["S30"]]
    assert [s["over_target"] for s in body["stations"]] == [False, True, False]
