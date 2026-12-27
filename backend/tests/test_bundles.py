"""Small lots and bundles, waiting, each model on its own, and pitch (SPEC S4, S5, S9, D4, AC5, AC6), over HTTP through
the real routes, the stored file and back.

A step whose time basis is per bundle joins the balance with its share per piece: its allowed minutes per bundle (the
Sequence builder's rule, app/allowances.py) divided by the scenario's bundle size, 12 pieces by default (SPEC D4). The
owner's example (SPEC, known answers): 1.20 min at 15% personal and fatigue, 12 pieces, 1.20 x 1.15 / 12 = 0.115 min
per piece. Waiting per piece = (slowest station's cycle) - (this station's cycle). Pitch = takt x pack-out quantity,
Lean Enterprise Institute, Lean Lexicon, "Pitch", https://www.lean.org/lexicon-terms/pitch/, retrieved 2026-12-10:
1 minute x 20 pieces = 20 minutes (K-26).
"""

from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from tests.test_balance import TARGET_080, load, post, sequence, step

REPO = Path(__file__).resolve().parents[2]

# Takt 10.00 min at 100%: every step of these small lines fits one station.
ROOMY = {"shift_min": 600, "breaks_min": 0, "downtime_min": 0, "demand_pieces": 60, "efficiency_pct": 100}


@pytest.fixture(scope="module")
def bundle_line(server: tuple[str, int]) -> dict[str, Any]:
    """A cut step per piece, then the owner's bundle step: 1.20 basic min per bundle, at 15% personal and fatigue."""
    return load(server, sequence("bundle-line", [
        step("C", "manual", 0.2, []),
        step("T", "bundle_handling", 1.2, ["C"], per_bundle=True),
    ], pf=15, md=5))


def balance(server: tuple[str, int], ref: dict[str, Any], scenario: dict[str, Any]) -> dict[str, Any]:
    status, body = post(server, "/api/balance", {"sequence": ref, "scenario": scenario})
    assert status == 200, body
    return body


def by_id(body: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {s["op_id"]: s for s in body["steps"]}


def test_the_owners_bundle_example_gives_0_115_min_per_piece(server: tuple[str, int], bundle_line: dict[str, Any]) -> None:
    # Known answer, exact: 1.20 x 1.15 / 12 = 0.115 (SPEC, known answers; the owner's decision of 2026-12-25).
    body = balance(server, bundle_line, {**ROOMY, "bundle_pieces": 12})
    bundle = by_id(body)["T"]
    assert (bundle["time_basis"], bundle["bundle_allowed_min"], bundle["allowed_min"]) == ("per_bundle", "1.38", "0.115")
    assert body["bundle_pieces"] == 12
    # It joins the balance: in a station, its share in the station's total (0.23 + 0.115) and in the labour content.
    assert body["stations"][0]["op_ids"] == ["C", "T"]
    assert body["stations"][0]["allowed_min"] == "0.345"
    assert body["capacity"]["inputs"]["labour_min"] == "0.345"


def test_the_default_bundle_size_is_12(server: tuple[str, int], bundle_line: dict[str, Any]) -> None:
    # SPEC D4: 12 pieces unless changed. A request that does not name the bundle size gets 12.
    body = balance(server, bundle_line, ROOMY)
    assert body["bundle_pieces"] == 12
    assert body["takt"]["inputs"]["bundle_pieces"] == 12
    assert by_id(body)["T"]["allowed_min"] == "0.115"


def test_a_smaller_lot_costs_more_per_piece(server: tuple[str, int], bundle_line: dict[str, Any]) -> None:
    twelve = balance(server, bundle_line, {**ROOMY, "bundle_pieces": 12})
    six = balance(server, bundle_line, {**ROOMY, "bundle_pieces": 6})
    # 1.38 / 6 = 0.23 per piece, twice the 0.115 at 12; the per-bundle figure does not change.
    assert by_id(six)["T"]["allowed_min"] == "0.23"
    assert by_id(six)["T"]["bundle_allowed_min"] == by_id(twelve)["T"]["bundle_allowed_min"] == "1.38"
    assert Decimal(by_id(six)["T"]["allowed_min"]) > Decimal(by_id(twelve)["T"]["allowed_min"])
    # So the piece costs more labour, and the station is slower: 0.23 + 0.23 = 0.46 min against 0.345.
    assert six["capacity"]["inputs"]["labour_min"] == "0.46"
    assert six["stations"][0]["cycle_min"] == "0.46"
    assert Decimal(six["capacity"]["line"]["per_hour"]) < Decimal(twelve["capacity"]["line"]["per_hour"])


def test_a_share_whose_division_does_not_end_is_shown_rounded_and_worked_exactly(server: tuple[str, int]) -> None:
    # 1 min per bundle at 0% over 12 pieces = 0.08333... per piece: shown half up to 2 decimals (staffing.figure, the
    # app's rule of 2026-12-27), drawn and counted from the exact value.
    ref = load(server, sequence("bundle-twelfth", [step("T", "bundle_handling", 1, [], per_bundle=True)], pf=0, md=0))
    body = balance(server, ref, {**ROOMY, "bundle_pieces": 12})
    assert by_id(body)["T"]["allowed_min"] == "0.08"
    assert body["stations"][0]["cycle_min_value"] == pytest.approx(1 / 12, abs=1e-12)
    # 60 / (1/12) = 720 pieces an hour, exactly: from the exact share, not from 0.08 (which would give 750).
    assert body["capacity"]["line"]["per_hour"] == "720"


def test_each_station_shows_its_waiting_from_the_slowest_station(server: tuple[str, int]) -> None:
    # Three steps in a row at 0%: 0.5, 0.75, 0.3, target 0.80 -> stations of 0.5, 0.75 and 0.3 (no two fit together).
    ref = load(server, sequence("waiting-line", [
        step("A", "manual", 0.5, []), step("B", "manual", 0.75, ["A"]), step("C", "manual", 0.3, ["B"]),
    ], pf=0, md=0))
    body = balance(server, ref, TARGET_080)
    assert [s["cycle_min"] for s in body["stations"]] == ["0.5", "0.75", "0.3"]
    # (0.75) - (0.5) = 0.25; (0.75) - (0.75) = 0; (0.75) - (0.3) = 0.45.
    assert [s["waiting_min"] for s in body["stations"]] == ["0.25", "0", "0.45"]
    # A second operator at station 2 halves its cycle to 0.375, so station 1 is now the slowest.
    status, body = post(server, "/api/balance/stations", {
        "sequence": ref, "scenario": TARGET_080, "stations": [s["op_ids"] for s in body["stations"]],
        "skill": {"operators": [{"name": "Op 1", "station": 1}, {"name": "Op 2", "station": 2},
                                {"name": "Op 3", "station": 2}, {"name": "Op 4", "station": 3}]}})
    assert status == 200, body
    assert [s["cycle_min"] for s in body["stations"]] == ["0.5", "0.375", "0.3"]
    assert [s["waiting_min"] for s in body["stations"]] == ["0", "0.125", "0.2"]


# Each model on its own (SPEC S4, AC5). Two models on one scenario, target cycle 0.80 min: model 1's first station is
# 0.9 min, past the line; model 2's are 0.6 and 0.6. Averaged over the four stations, (0.9 + 0.5 + 0.6 + 0.6) / 4 =
# 0.65 min, under the line, which would hide model 1's overload: no such figure may appear.

def model(server: tuple[str, int], key: str, minutes: list[float]) -> dict[str, Any]:
    return load(server, sequence(key, [step(f"{key}-{k}", "manual", m, [f"{key}-{k - 1}"] if k else [])
                                       for k, m in enumerate(minutes)], pf=0, md=0))


def test_one_models_overload_is_shown_for_that_model_and_never_averaged_away(server: tuple[str, int]) -> None:
    first = balance(server, model(server, "mix-1", [0.9, 0.5]), TARGET_080)
    second = balance(server, model(server, "mix-2", [0.6, 0.6]), TARGET_080)
    # Each model has its own stations, of its own steps only.
    assert [s["op_ids"] for s in first["stations"]] == [["mix-1-0"], ["mix-1-1"]]
    assert [s["op_ids"] for s in second["stations"]] == [["mix-2-0"], ["mix-2-1"]]
    # Model 1's station 1 is past the line, flagged for model 1; model 2 has no station past it.
    assert [s["over_target"] for s in first["stations"]] == [True, False]
    assert [f for f in first["flags"] if f["reason"] == "station_past_target"] == [
        {"reason": "station_past_target", "station": 1, "cycle_min": "0.9", "over_by_min": "0.1"}]
    assert [s["over_target"] for s in second["stations"]] == [False, False]
    assert second["flags"] == []
    # Each model's capacity comes from its own slowest station: 60 / 0.9 for model 1, 60 / 0.6 for model 2.
    assert (first["capacity"]["line"]["bottleneck"], first["capacity"]["line"]["per_hour"]) == (1, "66.67")
    assert second["capacity"]["line"]["per_hour"] == "100"
    # The averaged figure, 0.65 min and 60 / 0.65 = 92.31 pieces an hour, sits within the line and appears nowhere.
    averaged = {"0.65", "92.31"}
    for body in (first, second):
        shown = {s["cycle_min"] for s in body["stations"]} | {body["capacity"]["line"]["bottleneck_cycle_min"],
                                                             body["capacity"]["line"]["per_hour"]}
        assert not shown & averaged


def test_a_second_model_does_not_change_the_first(server: tuple[str, int]) -> None:
    ref = model(server, "alone-1", [0.9, 0.5])
    before = balance(server, ref, TARGET_080)
    balance(server, model(server, "alone-2", [0.6, 0.6]), TARGET_080)
    assert balance(server, ref, TARGET_080) == before


def test_a_model_whose_file_fails_the_reader_is_refused_naming_the_step(server: tuple[str, int]) -> None:
    first = model(server, "reader-1", [0.4, 0.4])
    raw = (REPO / "format" / "examples" / "invalid" / "unknown-predecessor.json").read_bytes()
    status, body = post(server, "/api/sequences", raw)
    assert status == 422
    assert body == {"errors": ["S20: predecessor S99 is not in this file"]}
    # The model already planned still balances; the refused one was never kept, so it cannot be planned.
    assert balance(server, first, TARGET_080)["stations"]
    status, _ = post(server, "/api/balance", {"sequence": {"key": "product-1", "version": 99}, "scenario": TARGET_080})
    assert status == 404


@pytest.mark.parametrize(("value", "reason"), [
    (0, "not_positive"), (-6, "not_positive"), (2.5, "not_whole"), ("12", "not_a_number"), (True, "not_a_number"),
    (None, "blank"), (1e13, "too_large"),
])
def test_a_bundle_size_that_is_not_a_whole_number_above_0_is_refused_naming_it(
        server: tuple[str, int], bundle_line: dict[str, Any], value: Any, reason: str) -> None:
    status, body = post(server, "/api/takt", {**ROOMY, "bundle_pieces": value})
    assert status == 422
    assert [(p["input"], p["reason"]) for p in body["refused"]] == [("bundle_pieces", reason)]
    # The balance route refuses it the same way, before any station is worked out.
    status, body = post(server, "/api/balance", {"sequence": bundle_line, "scenario": {**ROOMY, "bundle_pieces": value}})
    assert status == 422
    assert [(p["input"], p["reason"]) for p in body["refused"]] == [("bundle_pieces", reason)]


def test_a_whole_bundle_size_written_with_a_point_is_taken(server: tuple[str, int], bundle_line: dict[str, Any]) -> None:
    body = balance(server, bundle_line, {**ROOMY, "bundle_pieces": 6.0})
    assert body["bundle_pieces"] == 6


def test_pitch_is_takt_times_the_pack_out_quantity(server: tuple[str, int]) -> None:
    # K-26: takt 1 min (60 min over 60 pieces), pack-out 20 -> pitch 20 min (Lean Lexicon, "Pitch"), exact.
    status, body = post(server, "/api/takt", {**TARGET_080, "packout_pieces": 20})
    assert status == 200, body
    assert (body["takt_min"], body["pitch_min"]) == (1.0, 20.0)
    assert body["inputs"]["packout_pieces"] == 20
    # From the exact takt, never the shown one (the owner's display rule): 100 / 3 = 33.33 min shown, x 3 = 100.00
    # min (not 33.33 x 3 = 99.99).
    status, body = post(server, "/api/takt", {**ROOMY, "shift_min": 100, "demand_pieces": 3, "packout_pieces": 3})
    assert status == 200, body
    assert (body["takt_min"], body["pitch_min"]) == (33.33, 100.0)


@pytest.mark.parametrize("packout", [None, "absent"])
def test_no_pack_out_quantity_gives_no_pitch(server: tuple[str, int], packout: Any) -> None:
    scenario = dict(TARGET_080) if packout == "absent" else {**TARGET_080, "packout_pieces": None}
    status, body = post(server, "/api/takt", scenario)
    assert status == 200, body
    assert body["pitch_min"] is None
    assert body["inputs"]["packout_pieces"] is None


@pytest.mark.parametrize(("value", "reason"), [(0, "not_positive"), (-20, "not_positive"), (2.5, "not_whole"),
                                               ("20", "not_a_number")])
def test_a_pack_out_quantity_that_is_not_a_whole_number_above_0_is_refused_naming_it(
        server: tuple[str, int], value: Any, reason: str) -> None:
    status, body = post(server, "/api/takt", {**TARGET_080, "packout_pieces": value})
    assert status == 422
    assert [(p["input"], p["reason"]) for p in body["refused"]] == [("packout_pieces", reason)]


def test_a_pitch_too_large_to_keep_its_decimals_is_refused_naming_it(server: tuple[str, int]) -> None:
    status, body = post(server, "/api/takt", {**ROOMY, "shift_min": 9e12, "demand_pieces": 1, "packout_pieces": 2})
    assert status == 422
    assert [(p["input"], p["reason"]) for p in body["refused"]] == [("pitch_min", "too_large")]
