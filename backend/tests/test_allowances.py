"""Allowed minutes from the file's basic minutes and settings (SPEC › Expectations, AC9), through the balance route the
page uses, and the copied rule (app/allowances.py, the Sequence builder's, byte for byte) directly.

The known answers are the Sequence builder's SPEC (the owner's decisions of 2026-12-25), exact: 0.50 basic,
machine_held, at 15% personal and fatigue + 5% machine delay gives 0.600, the number 0.6; 0.20 basic, manual, at 15%
gives 0.230, the number 0.23. SPEC.md's bundle answer gives 1.380 for a bundle handling step of 1.2 basic at 15% (its
per-piece spread is ALB6). Every figure is compared as a number: the page writes them with no trailing zeros.
"""

import copy
import http.client
import json
from collections.abc import Callable
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from app.allowances import NoRule, allowed_minutes, minutes, text

REPO = Path(__file__).resolve().parents[2]
EXAMPLE = json.loads((REPO / "format" / "examples" / "valid" / "product-1-v3.json").read_text(encoding="utf-8"))
SCENARIO = {"shift_min": 480, "breaks_min": 40, "downtime_min": 0, "demand_pieces": 85, "efficiency_pct": 85}


def post(server: tuple[str, int], path: str, body: Any) -> tuple[int, Any]:
    connection = http.client.HTTPConnection(*server, timeout=10)
    try:
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        connection.request("POST", path, body=data, headers={"content-type": "application/json"})
        response = connection.getresponse()
        return response.status, json.loads(response.read())
    finally:
        connection.close()


def variant(key: str, change: Callable[[dict[str, Any]], None]) -> dict[str, Any]:
    data = copy.deepcopy(EXAMPLE)
    data["sequence"]["key"] = key
    change(data)
    return data


# The sequences the balance route is asked about: the example itself, and two made from it under keys of their own.
SEQUENCES = {
    "example": EXAMPLE,
    # Machine delay 50%.
    "delay": variant("allowance-delay", lambda data: data["settings"].update(machine_delay_percent=50)),
    # S10, manual: 0.13 × 1.15 = 0.1495, not 0.150.
    "exact": variant("allowance-exact", lambda data: data["operations"][0].update(basic_time_min=0.13)),
}


@pytest.fixture(scope="module")
def loaded(server: tuple[str, int]) -> set[str]:
    """Each sequence above, loaded once for the whole module: new to the module's own database, so 201."""
    for data in SEQUENCES.values():
        status, body = post(server, "/api/sequences", json.dumps(data).encode())
        assert status == 201, body
    return set(SEQUENCES)


def balanced(server: tuple[str, int], loaded: set[str], name: str) -> dict[str, Any]:
    assert name in loaded
    data = SEQUENCES[name]
    status, body = post(server, "/api/balance", {"sequence": {"key": data["sequence"]["key"],
                                                              "version": data["sequence"]["version"]},
                                                 "scenario": SCENARIO})
    assert status == 200, body
    return {step["op_id"]: Decimal(step["allowed_min"]) for step in body["steps"]}


def test_the_two_known_answers_through_the_balance_route(server: tuple[str, int], loaded: set[str]) -> None:
    # product-1-v3: S10 manual 0.2 basic, S20 machine_held 0.5 basic, at 15% + 5%.
    allowed = balanced(server, loaded, "example")
    assert allowed["S20"] == Decimal("0.600")  # 0.50 machine at 15% + 5% (owner's decision, 2026-12-25)
    assert allowed["S10"] == Decimal("0.230")  # 0.20 manual at 15% (owner's decision, 2026-12-25)


def test_the_machine_delay_counts_only_for_a_machine_held_step(server: tuple[str, int], loaded: set[str]) -> None:
    allowed = balanced(server, loaded, "delay")
    assert allowed["S20"] == Decimal("0.825")  # (0.5) × ((1) + ((15) ÷ (100)) + ((50) ÷ (100)))
    assert allowed["S10"] == Decimal("0.23")  # unchanged: no machine delay on a manual step


def test_the_balance_route_carries_the_exact_figure_never_rounded(server: tuple[str, int], loaded: set[str]) -> None:
    assert balanced(server, loaded, "exact")["S10"] == Decimal("0.1495")  # 0.13 × 1.15, not 0.150


def test_the_rule_directly_on_the_known_answers_and_the_bundle_answer() -> None:
    settings = EXAMPLE["settings"]
    assert allowed_minutes({"kind": "machine_held", "basic_time_min": 0.5}, settings) == Decimal("0.600")
    assert allowed_minutes({"kind": "manual", "basic_time_min": 0.2}, settings) == Decimal("0.230")
    # SPEC.md's known answer: a bundle handling step of 1.380 allowed minutes; 1.2 basic at 15%, no machine delay.
    assert allowed_minutes({"kind": "bundle_handling", "basic_time_min": 1.2}, settings) == Decimal("1.380")


def test_it_is_exact_on_the_figures_as_written_never_rounded() -> None:
    # 0.13 × 1.15 = 0.1495 exactly: not 0.150 rounded, and not the float 0.149499... either.
    allowed = allowed_minutes({"kind": "manual", "basic_time_min": 0.13}, EXAMPLE["settings"])
    assert allowed == Decimal("0.1495")
    assert text(allowed) == "0.1495"


def test_the_page_text_has_no_trailing_zeros_and_no_exponent() -> None:
    settings = EXAMPLE["settings"]
    assert text(allowed_minutes({"kind": "machine_held", "basic_time_min": 0.5}, settings)) == "0.6"
    assert text(allowed_minutes({"kind": "manual", "basic_time_min": 0.2}, settings)) == "0.23"
    assert text(allowed_minutes({"kind": "manual", "basic_time_min": 1e-7}, settings)) == "0.000000115"


def test_the_balance_uses_the_same_rule_as_the_sequence_builder() -> None:
    # minutes() is the Sequence builder's own page figure; this app's per-step rule is the same function.
    answer = minutes(EXAMPLE)
    for op, step in zip(EXAMPLE["operations"], answer["steps"], strict=True):
        assert Decimal(step["allowed_min"]) == allowed_minutes(op, EXAMPLE["settings"])


def test_an_allowance_form_the_rule_does_not_cover_gives_no_figure() -> None:
    # Format v1 only allows "add-on"; any other form answers "no rule applies", never a number.
    settings = {**EXAMPLE["settings"], "allowance_form": "multiplicative"}
    with pytest.raises(NoRule, match="no rule applies"):
        allowed_minutes({"kind": "manual", "basic_time_min": 0.2}, settings)
