"""Skill, crews and machine counts for a balance's stations (SPEC S6, D6, Expectations).

Skill. Each operator has a performance rate, 100% by default, and may have a grade on a step, from a list that starts
at A 100%, B 60% and C 40% of the hourly target, all editable (SPEC D6; ILO Factory Improvement Toolset, "Setting new
lines: Sewing room operations", 2019, p. 17, Table 2,
https://asiagarmenthub.net/resources/2021/sl4-setting-new-lines-sewing-room-operations-pdfen.pdf, retrieved
2026-12-10). A station the page names no operator for is worked by one operator at 100%. A grade counts only for the
operator who has it, on a step in that operator's station; a grade on any other step (the step was moved away, or the
operator was given another station or none) is dropped and named in the answer (drop_stray_grades).

    step time for its operator, min    = (allowed minutes) ÷ ((the grade on the step, or else the rate, %) ÷ (100))
    station time for its operator, min = the sum of its steps' times for its operator

Crews and parallel operators, the app's rules, decided with the owner on 2026-12-27. A step's crew (crew_size, 1 when
the file gives none) is the people who do that step together, so a crew does not shorten the step: a station's time
per piece is its time for its operator, never divided by the crew. A station may have more than one operator, each
doing the whole station's work on different pieces (parallel operators):

    station output per hour, pieces = sum over its operators of ((60) ÷ (station time for that operator, min))
    station cycle, min              = (60) ÷ (station output per hour)
    station people                  = (number of its operators) × (largest crew among its steps)

For one operator the cycle is that operator's time. Islam et al.'s target, manpower × hours × 60 × efficiency ÷ SMV
(European Scientific Journal 15(33), 2019, p. 150, https://core.ac.uk/download/493002794.pdf, retrieved 2026-12-10),
at 1 hour and 100% is the output of operators who each make whole pieces; summing per operator lets each have their
own rate. The stacked chart and the target-line flag use the station cycle; each step's part of the bar is the cycle ×
its average share of its operators' times (steps_cycle). Stations are still proposed on allowed minutes (balance.py),
since no operator stands at a station before there are stations. station_output, station_people and labour_content
keep these rules, each in one place; the line's people are the sum over stations.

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
basis is per bundle count their share per piece, as in the stations. Whole machines are machines needed rounded up,
worked out from the exact machines needed, never from the shown figure: this is the app's rule, decided with the owner on 2026-12-27, kept
in whole_machines alone.

Every figure is worked as fractions. One whose decimal ends is given in full, trailing zeros dropped; one whose
division does not end is rounded half up to 2 decimal places (PLACES), the rule takt.py uses (ROUND_HALF_UP): this is
the app's rule, decided with the owner on 2026-12-27, kept in figure alone. Only the text is rounded: every count and
flag here is worked from the exact value, and each figure the stacked chart draws also goes out as a float
(cycle_min_value), so a rounded figure never draws a station lower than its exact cycle. Nothing here is kept.
"""

import math
from decimal import Decimal
from fractions import Fraction
from typing import Any

from app.allowances import exact, exact_arithmetic
from app.allowances import text as exact_text
from app.takt import exact_value

# The built-in grade list (SPEC D6), editable on the page.
DEFAULT_GRADES = [{"name": "A", "pct": 100}, {"name": "B", "pct": 60}, {"name": "C", "pct": 40}]
DEFAULT_RATE = 100
# A rate or grade above 0 and at most 200%: a guard against a mistyped rate (2000 for 200, say), not a rule of
# work measurement. A name at most this long.
MOST_PCT = 200
NAME_LENGTH = 100
# The places a figure whose division does not end is rounded half up to.
PLACES = 2


def largest_crew(crews: list[int]) -> int:
    """The largest crew among a station's steps, the people each of its operators stands for (0 for no steps)."""
    return max(crews, default=0)


def station_people(operators: int, crews: list[int]) -> int:
    """A station's people: its operators (at least 1) × the largest crew among its steps (the app's rule, decided with
    the owner on 2026-12-27; 0 for a station with no steps)."""
    return max(operators, 1) * largest_crew(crews)


def station_output(times: list[Fraction]) -> Fraction | None:
    """A station's output per hour: the sum over its operators of 60 ÷ that operator's time (parallel operators, each
    doing the whole station's work on different pieces; the app's rule, decided with the owner on 2026-12-27). None
    when the station has no time to work, which sets no limit on output."""
    if not times or any(time <= 0 for time in times):
        return None
    return sum((Fraction(60) / time for time in times), Fraction(0))


def labour_content(allowed: list[Fraction], crews: list[int]) -> Fraction:
    """Labour content per piece, person-min: Σ (allowed minutes × crew), a crew's people each spending the step's
    minutes on it (the app's rule, decided with the owner on 2026-12-27)."""
    return sum((minutes * crew for minutes, crew in zip(allowed, crews, strict=True)), Fraction(0))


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


def staff(skill: Skill, stations: list[list[int]], operations: list[dict[str, Any]], allowed: list[Fraction],
          run: list[Fraction], target: Fraction, scenario: dict[str, Any], steps: list[int]) -> dict[str, Any]:
    """Each station's operators, the time for each, its cycle, waiting, people and machine types; the line's people;
    the machines. `allowed` and `run` are each step's minutes per piece (a step per bundle's share of its bundle's,
    app/balance.py). A grade on a step outside its operator's station is dropped first (drop_stray_grades)."""
    dropped = drop_stray_grades(skill, stations, operations)
    by_station: dict[int, list[dict[str, Any]]] = {}
    for op in skill.operators:
        if op["station"] is not None:
            by_station.setdefault(op["station"], []).append(op)
    grade_pct = {grade["name"]: grade["_pct"] for grade in skill.grades}
    goal = Fraction(target)
    shown = []
    cycles: list[Fraction] = []
    for number, members in enumerate(stations, start=1):
        # The page's operators for this station, in list order; with none named, one operator at 100%.
        workers: list[dict[str, Any] | None] = list(by_station.get(number, [])) or [None]
        # Each step's crew, for the station's people and the people each operator stands for (one rule, two uses).
        crews = [operations[i].get("crew_size", 1) for i in members]
        timed, times = [], []
        for operator in workers:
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
                              "operator_min_value": float(minutes), "_exact": minutes})
            times.append(total)
            timed.append({"name": operator["name"] if operator else None, "rate_pct": figure(rate),
                          "operator_min": figure(total), "operator_min_value": float(total), "steps_operator": lines})
        # Each operator's exact minutes on each of its steps, with the grade it works the step at (None: at its rate),
        # for the cost view (app/costing.py); balance.py takes them out before answering.
        levels = [[(line["grade"], line["_exact"]) for line in t["steps_operator"]] for t in timed]
        output = station_output(times)
        cycle = Fraction(60) / output if output is not None else Fraction(0)
        # Each step's part of the cycle: the cycle × its average share of its operators' times (a sum of the cycle).
        shares = []
        for k, i in enumerate(members):
            part = cycle * sum((t["steps_operator"][k]["_exact"] / time for t, time in zip(timed, times, strict=True)),
                               Fraction(0)) / len(timed) if output is not None else Fraction(0)
            shares.append({"op_id": operations[i]["op_id"], "cycle_min": figure(part), "cycle_min_value": float(part)})
        for t in timed:
            for line in t["steps_operator"]:
                del line["_exact"]
        tools = []
        for i in members:
            tool = operations[i].get("machine_tool")
            if tool is not None and tool not in tools:
                tools.append(tool)
        cycles.append(cycle)
        shown.append({
            "operators": timed,
            "cycle_min": figure(cycle),
            "cycle_min_value": float(cycle),
            "steps_cycle": shares,
            # The exact times, for capacity (app/capacity.py); balance.py takes them out before answering.
            "_times": times,
            "_levels": levels,
            "_crew": largest_crew(crews),
            "over_target": cycle > goal,
            "over_by_min": figure(cycle - goal) if cycle > goal else "0",
            "people": station_people(len(timed), crews),
            "machine_tools": tools,
        })

    # Imbalance as waiting (SPEC S5): each station waits, per piece, the slowest station's cycle less its own.
    slowest = max(cycles, default=Fraction(0))
    for station, cycle in zip(shown, cycles, strict=True):
        station["waiting_min"] = figure(slowest - cycle)
        station["waiting_min_value"] = float(slowest - cycle)

    demand = Fraction(exact(scenario["inputs"]["demand_pieces"]))
    available = exact_value(scenario, "available_min")
    efficiency = exact_value(scenario, "efficiency")
    machines: dict[str, dict[str, Any]] = {}
    for i in steps:
        tool = operations[i].get("machine_tool")
        if tool is None:
            continue
        entry = machines.setdefault(tool, {"op_ids": [], "allowed": Fraction(0), "run": Fraction(0)})
        entry["op_ids"].append(operations[i]["op_id"])
        entry["allowed"] += Fraction(allowed[i])
        entry["run"] += run[i]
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
