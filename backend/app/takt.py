"""Takt and the labelled target cycle line for one scenario (SPEC S2, S9, AC2).

    available time = shift - breaks - planned downtime
    takt           = available time / demand              (pure: no efficiency factor)
    target cycle   = takt x planned efficiency            (the line people are sized to)
    pitch          = takt x pack-out quantity             (only once a pack-out quantity is entered)

Pitch and the pack-out quantity come from the approved build plan's levelling piece (K-26): the Lean Enterprise
Institute's Lean Lexicon, "Pitch", https://www.lean.org/lexicon-terms/pitch/, retrieved 2026-12-10: "takt time x
pack-out quantity = pitch", 1 minute x 20 pieces = 20 minutes. The pack-out quantity has no default: pitch is shown
only once a pack-out quantity is entered, and blank, there is no pitch. The scenario also holds the bundle size, the pieces in a
bundle, which the stations use to spread a step per bundle over its pieces (SPEC S5, app/balance.py): 12 by default
(SPEC D4, the owner's, 2026-12-26) when the request does not name it, and refused as blank when it names it blank.
Both are whole numbers above 0.

Planned efficiency is "line losses beyond PFD" (SPEC D3): the personal, fatigue and machine-delay allowances are
already inside each step's SAM, so none of them is applied here, and the efficiency is never used to divide.

Every input is checked before anything is divided. A blank (missing or null) is refused as blank, never read as 0.
Each problem names its input, as a code the page words in the interface language.

Each result is worked out exact first, as fractions from the inputs as written ("exact": "102/125" for 0.816), and
every calculation after this one uses those (exact_value): the stations, the target-line flags, staffing, machines and
capacity. Each shown figure is then that exact value rounded to the decimals the page shows it with, half up, never a
figure worked from another rounded figure (the owner's display rule: shown figures 2 decimals, half up, from the exact
value). Minutes are shown with 2 decimals, as SPEC.md's known-answer table gives them. With 480 min at 85% and a
demand of 500, the target is 0.816 min, shown as 0.82; a station of 0.818 min is past the line. At a demand of 534,
takt 0.898876... is shown 0.90 and the target 0.764044... is shown 0.76, though 0.90 × 0.85 is 0.765: a chain redone
by hand from the shown figures can differ in its last place.

A figure is only worked with while it can keep its decimals: an input, or takt, at or over LARGEST is refused as too
large, naming it, as is a takt the division cannot hold at all (past the largest float). A number too long to be a
float, such as a 400-digit integer, counts as too large, not as "not a number": it is one.
"""

import math
from decimal import Decimal
from fractions import Fraction
from typing import Any

# The decimals each result is shown with; the exact results go out beside them (takt(), "exact").
DECIMALS = {"available_min": 2, "takt_min": 2, "efficiency": 4, "target_cycle_min": 2, "pitch_min": 2}

# The inputs, in the order the page shows them.
INPUTS = ("shift_min", "breaks_min", "downtime_min", "demand_pieces", "efficiency_pct")

# The scenario's whole-number counts: the bundle size (SPEC S5, D4) and the pack-out quantity (pitch, K-26). A request
# that does not name the bundle size gets the SPEC's 12; the pack-out quantity has no default, so one that leaves it
# out or blank gets no pitch: pitch is shown only once a pack-out quantity is entered.
COUNTS = ("bundle_pieces", "packout_pieces")
DEFAULT_BUNDLE = 12

# Inputs that may be 0 (a scenario with no breaks); the rest must be more than 0.
MAY_BE_ZERO = ("breaks_min", "downtime_min")

# A float holds 15 significant digits for sure, so a figure carried with 2 decimals keeps them only under 10^13.
LARGEST = 1e13


class Refused(ValueError):
    """The scenario was refused before any division. Each item names an input and why."""

    def __init__(self, problems: list[dict[str, Any]]):
        super().__init__("; ".join(f"{p['input']}: {p['reason']}" for p in problems))
        self.problems = problems


def _shown(value: Fraction, decimals: int) -> Fraction:
    """An exact value rounded to `decimals` places, half up (away from 0 on a tie, as ROUND_HALF_UP and the page's
    toFixed round), still exact."""
    scale = 10 ** decimals
    whole = math.floor(abs(value) * scale + Fraction(1, 2))
    return Fraction(whole if value >= 0 else -whole, scale)


def _round(value: Fraction, decimals: int) -> float:
    """An exact value as shown: _shown, read as the float nearest that decimal. Only for a value under LARGEST."""
    return float(_shown(value, decimals))


def _exact(value: float) -> Fraction:
    # A checked input as the decimal it was written as: a float's repr is the shortest text that reads back as it.
    return Fraction(Decimal(repr(value)))


def exact_value(scenario: dict[str, Any], name: str) -> Fraction:
    """One of a scenario's results (available_min, takt_min, efficiency, target_cycle_min) exact, as takt() worked it
    out: the value every calculation uses. The rounded figure beside it is for display only."""
    return Fraction(scenario["exact"][name])


def _number(value: Any) -> float | None:
    """The value as a float; None when it is not a number, and an infinity when it is one too large for a float."""
    # JSON true and false arrive as bool, which Python counts as int: neither is a number of minutes or pieces.
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    try:
        number = float(value)
    except OverflowError:
        # An integer too long for a float is still a number: it is refused below as too large, not as not a number.
        return math.inf if value > 0 else -math.inf
    return None if math.isnan(number) else number


def _check(body: Any) -> dict[str, Any]:
    if not isinstance(body, dict):
        raise Refused([{"input": "scenario", "reason": "not_an_object"}])
    problems: list[dict[str, Any]] = []
    values: dict[str, Any] = {}
    for name in INPUTS:
        raw = body.get(name)
        if raw is None:
            problems.append({"input": name, "reason": "blank"})
            continue
        number = _number(raw)
        if number is None:
            problems.append({"input": name, "reason": "not_a_number"})
        elif name in MAY_BE_ZERO and number < 0:
            problems.append({"input": name, "reason": "negative"})
        elif name not in MAY_BE_ZERO and number <= 0:
            problems.append({"input": name, "reason": "not_positive"})
        elif name == "efficiency_pct" and number > 100:
            # SPEC D3: planned efficiency counts line losses beyond PFD, so it sits above 0 and at most 100%; over
            # 100 the target line would sit above takt, and at 0 or less (above) there would be no line to size to.
            problems.append({"input": name, "reason": "over_100"})
        elif number >= LARGEST:
            problems.append({"input": name, "reason": "too_large", "limit": LARGEST})
        else:
            values[name] = number
    for name in COUNTS:
        raw = body.get(name, DEFAULT_BUNDLE) if name == "bundle_pieces" else body.get(name)
        if raw is None:
            if name == "bundle_pieces":
                problems.append({"input": name, "reason": "blank"})
            continue
        number = _number(raw)
        if number is None:
            problems.append({"input": name, "reason": "not_a_number"})
        elif number <= 0:
            problems.append({"input": name, "reason": "not_positive"})
        elif number >= LARGEST:
            problems.append({"input": name, "reason": "too_large", "limit": LARGEST})
        elif not number.is_integer():
            problems.append({"input": name, "reason": "not_whole"})
        else:
            values[name] = int(number)
    if all(name in values for name in ("shift_min", "breaks_min", "downtime_min")):
        available = _round(_exact(values["shift_min"]) - _exact(values["breaks_min"]) - _exact(values["downtime_min"]),
                           DECIMALS["available_min"])
        if available <= 0:
            problems.append({"input": "available_min", "reason": "not_positive", "value": available})
    if problems:
        raise Refused(problems)
    return values


def takt(body: Any) -> dict[str, Any]:
    """The scenario's available time, takt, target cycle and pitch (None with no pack-out quantity), in minutes, with
    the inputs they came from, the bundle size among them, each rounded for display and, under "exact", exact."""
    inputs = _check(body)
    # Exact first: what the stations, flags, staffing and capacity work with (exact_value). Every shown figure below is
    # one of these rounded, never one worked from another rounded figure.
    available_exact = _exact(inputs["shift_min"]) - _exact(inputs["breaks_min"]) - _exact(inputs["downtime_min"])
    efficiency_exact = _exact(inputs["efficiency_pct"]) / 100
    takt_exact = available_exact / _exact(inputs["demand_pieces"])
    target_exact = takt_exact * efficiency_exact
    # Every input is under LARGEST, so the available time is too; a tiny demand can still make takt too large to keep
    # its decimals, or too large for a float at all. Refused, naming takt, before it is read as a float.
    if _shown(takt_exact, DECIMALS["takt_min"]) >= LARGEST:
        raise Refused([{"input": "takt_min", "reason": "too_large", "limit": LARGEST}])
    available = _round(available_exact, DECIMALS["available_min"])
    takt_min = _round(takt_exact, DECIMALS["takt_min"])
    efficiency = _round(efficiency_exact, DECIMALS["efficiency"])
    target = _round(target_exact, DECIMALS["target_cycle_min"])
    # A result under half the last decimal would show as 0: refused rather than shown as 0 min.
    small = [{"input": name, "reason": "too_small"}
             for name, value in (("takt_min", takt_min), ("target_cycle_min", target)) if value <= 0]
    if small:
        raise Refused(small[:1])
    pitch = None
    if "packout_pieces" in inputs:
        pitch = _round(takt_exact * inputs["packout_pieces"], DECIMALS["pitch_min"])
        if pitch >= LARGEST:
            raise Refused([{"input": "pitch_min", "reason": "too_large", "limit": LARGEST}])
    inputs.setdefault("packout_pieces", None)
    return {
        "inputs": inputs,
        "available_min": available,
        "takt_min": takt_min,
        "efficiency": efficiency,
        "target_cycle_min": target,
        "pitch_min": pitch,
        "decimals": DECIMALS,
        "exact": {"available_min": str(available_exact), "takt_min": str(takt_exact),
                  "efficiency": str(efficiency_exact), "target_cycle_min": str(target_exact)},
    }
