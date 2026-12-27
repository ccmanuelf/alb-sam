"""The front door's answer to the floor question, "Can my line make N pieces today with these people?" (SPEC S1, AC8).

No arithmetic of its own: every figure comes from the functions the engineer screens use, so the front door and those
screens never give two answers for the same inputs.

    the scenario                  takt.py: takt and the target cycle line, N as the demand
    the proposed balance          balance.py, propose: stations by ranked positional weight against the target line,
                                  one operator at 100% at each, as "Propose stations" gives them; then, at each station
                                  past the target line, parallel operators (PARALLEL, below), worked out again by
                                  balance.py, restation, as the stations screen does with those operators; its chart
    people needed                 that balance's people (staffing.py: the sum over its stations of operators × largest
                                  crew)
    the balance's forecast        capacity.py: the slowest station's output × planned efficiency, and its gap
    line target                   capacity.py, line_target: Islam et al.'s target for the people present

Parallel operators. Proposing stations puts a step longer than the target cycle in a station of its own, which no
regrouping brings under the line; one operator there would cap the line's output, and every demand past it would
answer no with no one short. So each station whose cycle (with one operator at 100%) is past the exact target gets
ceil(cycle ÷ target) operators at 100%, each doing the whole station's work on different pieces (staffing.py), which
brings its cycle to the target or under it. Every station is then at or under the target, so the forecast covers the
demand, and the question becomes whether the people present reach the people needed. This is the owner's rule, taken
for him on 2026-12-27 ("move on and do no wait on me") and his to reverse: parallel_operators() returning 1 gives
back the proposal alone, one operator per station.

The answer is yes when the people present are at least the people needed and that balance's forecast covers the
demand; otherwise no. The people short are the people needed less the people present. Both gaps in pieces stand in
the answer: the balance's, demand less its forecast per shift (capacity's gap, the one the engineer screens show), and
the line target of the people present, every one of them busy all the time, against the demand. The headline gives
the pieces short for the people the line has (HEADLINE): with fewer present than needed, the balance's forecast counts
people who are not there, so the headline is the line target of the people present (people present × available minutes × planned
efficiency ÷ labour content per piece, capacity.line_target) and how far it falls short of the demand ("present");
with enough present, the proposed balance's forecast and its gap ("balance"). The owner's rule of 2026-12-27, taken
for him ("move on and do no wait on me") and his to reverse: _headline() returning the "balance" basis always gives
back the forecast's gap as the headline. A yes always has that target at or above the demand: the balance's labour content is at most its slowest cycle × its
people, parallel operators included, so the line target of that many people or more is at least its forecast
(tests/test_front_door.py). The answer rests on that one balance; a hand move on the engineer screens may do better.
A sequence whose steps have no minutes at all gives no output and no target: no rule applies (answer null), never a
figure. Only a released version is answered. Nothing is kept.
"""

import math
from fractions import Fraction
from typing import Any

from app.balance import BadRequest, labour, propose, restation, station_minutes
from app.capacity import line_target
from app.sequence_file import read_sequence
from app.takt import Refused, exact_value, takt

# The most people present the question takes: a guard against a mistyped count, not a rule of line balancing.
MOST_PEOPLE = 10000


def _people(raw: Any) -> list[dict[str, Any]]:
    if raw is None:
        return [{"input": "people_present", "reason": "blank"}]
    # JSON true and false arrive as bool, which Python counts as int; NaN is not a number of people.
    if isinstance(raw, bool) or not isinstance(raw, int | float) or raw != raw:
        return [{"input": "people_present", "reason": "not_a_number"}]
    if raw <= 0:
        return [{"input": "people_present", "reason": "not_positive"}]
    if raw > MOST_PEOPLE:
        return [{"input": "people_present", "reason": "too_large", "limit": MOST_PEOPLE}]
    if raw != int(raw):
        return [{"input": "people_present", "reason": "not_whole"}]
    return []


def parallel_operators(cycle: Fraction, target: Fraction) -> int:
    """PARALLEL, the front door's one rule for a station past the target line: ceil(cycle ÷ target) operators at 100%,
    1 at or under the line. The owner's rule, taken for him on 2026-12-27 and reversible: return 1 here to answer from
    the proposal alone, as before."""
    return max(1, math.ceil(cycle / target))


def _with_parallel(balance: dict[str, Any], data: dict[str, Any], body: dict[str, Any], file_text: Any) -> dict[str, Any]:
    """The proposed balance with parallel operators at each station past the exact target line, worked out again by
    restation; the proposal itself when no station is past it. Operators are named by station and count ("1-2")."""
    scenario = balance["takt"]
    target = exact_value(scenario, "target_cycle_min")
    stations = [station["op_ids"] for station in balance["stations"]]
    operators = []
    for number, cycle in enumerate(station_minutes(data, scenario["inputs"]["bundle_pieces"], stations), start=1):
        count = parallel_operators(cycle, target)
        if count > 1:
            operators += [{"name": f"{number}-{n}", "rate_pct": 100, "station": number, "grades": {}}
                          for n in range(1, count + 1)]
    if not operators:
        return balance
    return restation({"sequence": body["sequence"], "scenario": body["scenario"], "stations": stations,
                      "skill": {"operators": operators}}, file_text)


def _headline(people: int, needed: int, line: dict[str, Any] | None, target: dict[str, Any] | None) -> dict[str, Any] | None:
    """HEADLINE, the pieces the people the line has make a shift and how far short of the demand: the line target of
    the people present when they are fewer than needed ("present"), else the proposed balance's forecast ("balance").
    None when no rule applies. The owner's rule, taken for him on 2026-12-27 and reversible: return the "balance"
    basis always to give the forecast's gap as the headline, as before."""
    if line is None or target is None:
        return None
    if people < needed:
        return {"basis": "present", "pieces_per_shift": target["per_shift"], "short": target["short"],
                "gap_per_shift": target["gap_per_shift"]}
    return {"basis": "balance", "pieces_per_shift": line["forecast_per_shift"], "short": line["short"],
            "gap_per_shift": line["gap_per_shift"]}


def answer(body: Any, file_text: Any) -> dict[str, Any]:
    """The front door's answer. `file_text` gives a loaded sequence's text by key and version."""
    if not isinstance(body, dict):
        raise BadRequest(["request: not an object"])
    # The scenario and the people present are checked together, so every problem is named at once.
    problems = _people(body.get("people_present"))
    try:
        takt(body.get("scenario"))
    except Refused as exc:
        problems = exc.problems + problems
    if problems:
        raise Refused(problems)
    people = int(body["people_present"])
    balance = propose({"sequence": body.get("sequence"), "scenario": body["scenario"]}, file_text)
    data = read_sequence(file_text(balance["sequence"]["key"], balance["sequence"]["version"]))
    if data["sequence"]["status"] != "released":
        raise BadRequest([f"sequence: version {data['sequence']['version']} of {data['sequence']['key']!r} is a draft;"
                          " the front door answers for released versions"])
    balance = _with_parallel(balance, data, body, file_text)
    scenario = balance["takt"]
    line = balance["capacity"]["line"]
    target = line_target(people, labour(data, scenario["inputs"]["bundle_pieces"]), scenario)
    needed = balance["people_total"]
    verdict = None if line is None or target is None else ("yes" if people >= needed and not line["short"] else "no")
    return {
        "sequence": {**balance["sequence"], "product_name": data["sequence"]["product_name"]},
        "people_present": people,
        "answer": verdict,
        "people_needed": needed,
        "people_short": max(needed - people, 0),
        "headline": _headline(people, needed, line, target),
        "target": target,
        "forecast": None if line is None else {key: line[key] for key in (
            "bottleneck", "bottleneck_cycle_min", "per_shift", "forecast_per_shift", "short", "gap_per_shift")},
        "balance": balance,
    }
