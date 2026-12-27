"""Skill, crews and machine counts for a balance's stations (SPEC S6, D6, Expectations).

Skill. Each operator has a performance rate, 100% by default, and may have a grade on a step, from a list that starts
at A 100%, B 60% and C 40% of the hourly target, all editable (SPEC D6; ILO Factory Improvement Toolset, "Setting new
lines: Sewing room operations", 2019, p. 17, Table 2,
https://asiagarmenthub.net/resources/2021/sl4-setting-new-lines-sewing-room-operations-pdfen.pdf, retrieved
2026-12-10). One operator works a station; a station the page names no operator for is worked at 100%. A grade counts
only for the operator who has it, on a step in that operator's station; a grade on any other step (the step was moved
away, or the operator was given another station or none) is dropped and named in the answer (drop_stray_grades).

    step time for its operator, min    = (allowed minutes) ÷ ((the grade on the step, or else the rate, %) ÷ (100))
    station time for its operator, min = the sum of its steps' times for its operator

The stacked chart and the target-line flag use the station time for its operator. Stations are still proposed on
allowed minutes (balance.py), since no operator stands at a station before there are stations.

Crews. A step needs its crew_size people (1 when the file gives none); the line's people are the sum over stations.
A station's people are the largest crew among its steps: this is the app's rule, decided with the owner on
2026-12-27, kept in station_people alone. The rate and grades are the named operator's; the others of a crew are not rated apart.

Machines. For each machine type a step names (machine_tool; a step with none needs no machine), with the scenario's
demand, available time and planned efficiency (takt.py):

    machine time per piece, min = (allowed minutes of its steps) + (machine run minutes of its steps)
    machines needed             = ((machine time per piece) × (demand)) ÷ ((available time) × (planned efficiency))
    whole machines              = round up of (machines needed)

The machines-needed formula is Prasanta Sarkar's, "How to Calculate Machine Requirements for Sewing Operations?",
Online Clothing Study, https://www.onlineclothingstudy.com/2011/10/how-to-calculate-machine-requirement.html, retrieved
2026-12-27: machines = (A × C) ÷ (B × 60 × D), with A the target pieces, C the SMV, B the shift hours and D the
efficiency; here the scenario's available minutes stand for B × 60. The page's own example, 800 pieces at SMV 0.45 in
8 hours at 70%, gives 1.07 machines (tests/test_staffing.py). The unattended run time term is not Sarkar's: it is added
per SPEC S6. Unattended run time (machine_run_min) keeps the machine busy but not the operator, so it counts toward
machine time and not toward any station's time; it is added as the file gives it, with no allowance. Steps whose time
basis is per bundle are left out, as in the stations. Whole machines are machines needed rounded up, worked out from the
exact machines needed, never from the shown figure: this is the app's rule, decided with the owner on 2026-12-27, kept
in whole_machines alone.

Every figure is worked as fractions. One whose decimal ends is given in full, trailing zeros dropped; one whose
division does not end is rounded half up to 2 decimal places (PLACES), the rule takt.py uses (ROUND_HALF_UP): this is
the app's rule, decided with the owner on 2026-12-27, kept in figure alone. Only the text is rounded: every count and
flag here is worked from the exact value, and each figure the stacked chart draws also goes out as a float
(operator_min_value), so a rounded figure never draws a station lower than its exact time. Nothing here is kept.
"""

import math
from decimal import Decimal
from fractions import Fraction
from typing import Any

from app.allowances import exact, exact_arithmetic
from app.allowances import text as exact_text

# The built-in grade list (SPEC D6), editable on the page.
DEFAULT_GRADES = [{"name": "A", "pct": 100}, {"name": "B", "pct": 60}, {"name": "C", "pct": 40}]
DEFAULT_RATE = 100
# A rate or grade above 0 and at most 200%: a guard against a mistyped rate (2000 for 200, say), not a rule of
# work measurement. A name at most this long.
MOST_PCT = 200
NAME_LENGTH = 100
# The places a figure whose division does not end is rounded half up to.
PLACES = 2


def station_people(crews: list[int]) -> int:
    """A station's people: the largest crew among its steps (the app's rule, decided with the owner on 2026-12-27; 0
    for a station with none)."""
    return max(crews, default=0)


def whole_machines(needed: Fraction) -> int:
    """Whole machines for a machine type: its exact machines needed, rounded up (the app's rule, decided with the
    owner on 2026-12-27); never the shown figure."""
    return math.ceil(needed)


class SkillRefused(ValueError):
    """The operators or grades were refused. Each item names the operator or grade, the input and why."""

    def __init__(self, problems: list[dict[str, Any]]):
        super().__init__("; ".join(f"{p['field']} {p['index']} {p['input']}: {p['reason']}" for p in problems))
        self.problems = problems


def figure(value: Fraction) -> str:
    """The exact value in full, trailing zeros dropped, when its decimal ends; otherwise rounded half up to PLACES
    decimals, every place written (the app's rule for a division that does not end, decided with the owner on
    2026-12-27; ROUND_HALF_UP, as in takt.py)."""
    denominator = value.denominator
    for factor in (2, 5):
        while denominator % factor == 0:
            denominator //= factor
    if denominator == 1:
        with exact_arithmetic():
            return exact_text(Decimal(value.numerator) / Decimal(value.denominator))
    # Every figure here is 0 or more: times, counts and how far past the target line a station is. Half up on the
    # exact fraction: add one half of the last place, then drop what is left below it.
    whole, part = divmod(math.floor(value * 10 ** PLACES + Fraction(1, 2)), 10 ** PLACES)
    return f"{whole}.{part:0{PLACES}d}"


def _pct(raw: Any) -> tuple[Fraction | None, str | None]:
    if raw is None:
        return None, "blank"
    if isinstance(raw, bool) or not isinstance(raw, int | float) or (isinstance(raw, float) and not math.isfinite(raw)):
        return None, "not_a_number"
    if raw <= 0:
        return None, "not_positive"
    if raw > MOST_PCT:
        return None, "over_200"
    return Fraction(exact(raw)), None


def _name(raw: Any) -> tuple[str | None, str | None]:
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        return None, "blank"
    if not isinstance(raw, str):
        return None, "not_text"
    if len(raw.strip()) > NAME_LENGTH:
        return None, "too_long"
    return raw.strip(), None


class Malformed(ValueError):
    """The skill part is not one the page could have sent: each item says what is wrong, in plain English."""

    def __init__(self, errors: list[str]):
        super().__init__("; ".join(errors))
        self.errors = errors


class Skill:
    """The grade list and the operators, checked, with each operator's station counted from 1 (None: no station)."""

    def __init__(self, grades: list[dict[str, Any]], operators: list[dict[str, Any]]):
        self.grades = grades
        self.operators = operators


def read_skill(raw: Any, steps: dict[str, int]) -> Skill:
    """The request's skill part, or the built-in grades and no operators when it has none. `steps` holds the per-piece
    steps' ids. Every problem is named; nothing is worked out until all pass."""
    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        raise Malformed(["skill: must be an object with grades and operators"])
    raw_grades = raw.get("grades", DEFAULT_GRADES)
    raw_operators = raw.get("operators", [])
    if not isinstance(raw_grades, list) or not isinstance(raw_operators, list) or len(raw_operators) > 1000 or len(raw_grades) > 100:
        raise Malformed(["skill: grades and operators must each be a list"])
    problems: list[dict[str, Any]] = []
    grades: list[dict[str, Any]] = []
    by_grade: dict[str, Fraction] = {}
    for n, item in enumerate(raw_grades, start=1):
        if not isinstance(item, dict):
            raise Malformed([f"skill: grade {n} must be an object with a name and a pct"])
        name, why = _name(item.get("name"))
        if why:
            problems.append({"field": "grade", "index": n, "name": None, "input": "name", "reason": why})
        elif name in by_grade:
            problems.append({"field": "grade", "index": n, "name": name, "input": "name", "reason": "repeated"})
        pct, why = _pct(item.get("pct"))
        if why:
            problems.append({"field": "grade", "index": n, "name": name, "input": "pct", "reason": why})
        if name is not None and name not in by_grade:
            by_grade[name] = pct if pct is not None else Fraction(0)
            grades.append({"name": name, "pct": item.get("pct"), "_pct": pct})
    operators: list[dict[str, Any]] = []
    names: set[str] = set()
    held: dict[int, str] = {}
    for n, item in enumerate(raw_operators, start=1):
        if not isinstance(item, dict):
            raise Malformed([f"skill: operator {n} must be an object"])
        name, why = _name(item.get("name"))
        if why:
            problems.append({"field": "operator", "index": n, "name": None, "input": "name", "reason": why})
        elif name in names:
            problems.append({"field": "operator", "index": n, "name": name, "input": "name", "reason": "repeated"})
        rate, why = _pct(item.get("rate_pct", DEFAULT_RATE))
        if why:
            problems.append({"field": "operator", "index": n, "name": name, "input": "rate_pct", "reason": why})
        station = item.get("station")
        if station is not None and (isinstance(station, bool) or not isinstance(station, int) or station < 1):
            raise Malformed([f"skill: operator {n}'s station must be a whole number from 1, or null"])
        if station is not None and station in held:
            problems.append({"field": "operator", "index": n, "name": name, "input": "station", "reason": "taken",
                             "station": station, "other": held[station]})
        raw_marks = item.get("grades", {})
        if not isinstance(raw_marks, dict) or len(raw_marks) > len(steps):
            raise Malformed([f"skill: operator {n}'s grades must map step ids to grade names"])
        marks: dict[str, str] = {}
        for op_id, grade in raw_marks.items():
            if op_id not in steps:
                problems.append({"field": "operator", "index": n, "name": name, "input": "grade", "reason": "not_a_step",
                                 "op_id": op_id[:64]})
            elif not isinstance(grade, str) or grade not in by_grade:
                problems.append({"field": "operator", "index": n, "name": name, "input": "grade",
                                 "reason": "grade_not_in_list", "op_id": op_id,
                                 "grade": grade[:64] if isinstance(grade, str) else None})
            else:
                marks[op_id] = grade
        if name is not None:
            names.add(name)
            if station is not None and station not in held:
                held[station] = name
        operators.append({"name": name, "rate_pct": item.get("rate_pct", DEFAULT_RATE), "_rate": rate,
                          "station": station, "grades": marks})
    if problems:
        raise SkillRefused(problems[:50])
    return Skill(grades, operators)


def renumber(skill: Skill, mapping: list[int | None] | None, count: int) -> None:
    """Moves each operator with its station: `mapping` gives each old station's new number (None when it was emptied
    and dropped); a station past the last one leaves its operator with no station."""
    for operator in skill.operators:
        station = operator["station"]
        if station is not None and mapping is not None:
            station = mapping[station - 1] if station <= len(mapping) else None
        operator["station"] = station if station is not None and station <= count else None


def drop_stray_grades(skill: Skill, stations: list[list[int]], operations: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Drops each grade on a step outside its operator's station, and names each one dropped."""
    dropped = []
    for operator in skill.operators:
        station = operator["station"]
        here = {operations[i]["op_id"] for i in stations[station - 1]} if station is not None else set()
        for op_id in [op_id for op_id in operator["grades"] if op_id not in here]:
            dropped.append({"operator": operator["name"], "op_id": op_id, "grade": operator["grades"].pop(op_id)})
    return dropped


def staff(skill: Skill, stations: list[list[int]], operations: list[dict[str, Any]], allowed: list[Decimal],
          target: Decimal, scenario: dict[str, Any], per_piece: list[int]) -> dict[str, Any]:
    """Each station's operator, time for that operator, people and machine types; the line's people; the machines.
    A grade on a step outside its operator's station is dropped first (drop_stray_grades)."""
    dropped = drop_stray_grades(skill, stations, operations)
    by_station = {op["station"]: op for op in skill.operators if op["station"] is not None}
    grade_pct = {grade["name"]: grade["_pct"] for grade in skill.grades}
    goal = Fraction(target)
    shown = []
    for number, members in enumerate(stations, start=1):
        operator = by_station.get(number)
        rate = operator["_rate"] if operator else Fraction(DEFAULT_RATE)
        lines = []
        total = Fraction(0)
        for i in members:
            op_id = operations[i]["op_id"]
            grade = operator["grades"].get(op_id) if operator else None
            pct = grade_pct[grade] if grade else rate
            minutes = Fraction(allowed[i]) * 100 / pct
            total += minutes
            lines.append({"op_id": op_id, "grade": grade, "pct": figure(pct), "operator_min": figure(minutes),
                          "operator_min_value": float(minutes)})
        tools = []
        for i in members:
            tool = operations[i].get("machine_tool")
            if tool is not None and tool not in tools:
                tools.append(tool)
        shown.append({
            "operator": operator["name"] if operator else None,
            "rate_pct": figure(rate),
            "operator_min": figure(total),
            "operator_min_value": float(total),
            "over_target": total > goal,
            "over_by_min": figure(total - goal) if total > goal else "0",
            "steps_operator": lines,
            "people": station_people([operations[i].get("crew_size", 1) for i in members]),
            "machine_tools": tools,
        })

    demand = Fraction(exact(scenario["inputs"]["demand_pieces"]))
    available = Fraction(exact(scenario["available_min"]))
    efficiency = Fraction(exact(scenario["efficiency"]))
    machines: dict[str, dict[str, Any]] = {}
    for i in per_piece:
        tool = operations[i].get("machine_tool")
        if tool is None:
            continue
        entry = machines.setdefault(tool, {"op_ids": [], "allowed": Fraction(0), "run": Fraction(0)})
        entry["op_ids"].append(operations[i]["op_id"])
        entry["allowed"] += Fraction(allowed[i])
        entry["run"] += Fraction(exact(operations[i].get("machine_run_min", 0)))
    table = []
    for tool, entry in machines.items():
        piece = entry["allowed"] + entry["run"]
        needed = piece * demand / (available * efficiency)
        table.append({
            "machine_tool": tool,
            "op_ids": entry["op_ids"],
            "allowed_min": figure(entry["allowed"]),
            "run_min": figure(entry["run"]),
            "piece_min": figure(piece),
            "needed": figure(needed),
            "whole": whole_machines(needed),
        })
    return {
        "stations": shown,
        "people_total": sum(station["people"] for station in shown),
        "machines": table,
        "machine_inputs": {"demand_pieces": figure(demand), "available_min": figure(available),
                           "efficiency": figure(efficiency)},
        "grades": [{"name": grade["name"], "pct": grade["pct"]} for grade in skill.grades],
        "operators": [{"name": op["name"], "rate_pct": op["rate_pct"], "station": op["station"], "grades": op["grades"]}
                      for op in skill.operators],
        "grades_dropped": dropped,
    }
