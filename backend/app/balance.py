"""Stations for an opened sequence against its takt scenario, by the ranked positional weight method, and hand moves
(SPEC S3, D2, AC3).

    positional weight = (the step's allowed minutes) + (the allowed minutes of every step that follows it)

Steps are taken heaviest first (Supriyono, Suryanto, Hendra and Efendi (2020), "Line Balancing Analysis by Used Rank
Positional Weight (RPW)", SINTEK 14(2), p. 124, https://jurnal.umj.ac.id/index.php/sintek/article/download/7598/5104;
Kayar and Akyalçın (2014), Fibres & Textiles in Eastern Europe 22, 6(108), p. 12,
https://yadda.icm.edu.pl/baztech/element/bwmeta1.element.baztech-f3f5399d-46ba-4903-98ba-a8e59a91fd90/c/FTEE_108_8.pdf;
both retrieved 2026-12-10). Each goes to the first station that is not earlier than any station holding one of its
predecessors and whose allowed minutes, with the step added, stay within the target cycle; when none does, a new
station opens at the end. A step longer than the target cycle can fit no station, so it gets one of its own, and is
flagged. Equal weights keep the order of the predecessors (a step before the steps that follow it, then file order),
so every step comes after all of its predecessors and the proposal can never break one. A sequence of more than one
step where no step has a predecessor is flagged (no_step_links): with no links the proposal has no build order to
keep, so its stations may break the real one. It warns and never blocks.

A step whose time basis is per bundle (bundle handling, timed once per bundle) joins the balance with its share per
piece, spread over the pieces in a bundle by the scenario's bundle size (SPEC S5, D4; app/takt.py, 12 by default):

    allowed minutes per bundle = (basic minutes) x (allowance factor)    (app/allowances.py, as for any step)
    allowed minutes per piece  = (allowed minutes per bundle) / (bundle size, pieces)

So a smaller lot costs more per piece: the owner's example, 1.20 min at 15% personal and fatigue, gives
1.20 x 1.15 / 12 = 0.115 min per piece at 12 pieces (SPEC, known answers) and 0.23 at 6. Its machine run time, if it
has any, is spread the same way. From there it is a step like any other: it has a weight, a station and an operator.
Imbalance shows as waiting: each station waits, per piece, the slowest station's cycle less its own (app/staffing.py).

A hand move takes the current stations and moves one step to another station, or to a new one at the end. A move that
puts a step in an earlier station than one of its predecessors is refused, naming both steps; a move that takes a
station past the target line is made, and flagged. A station left empty is dropped and the rest numbered again.
Nothing here is kept: the page sends the stations back with each move.

Allowed minutes come from app/allowances.py, the Sequence builder's rule kept here as an exact copy, so a step gives
the same allowed minutes in both apps. They are worked as exact fractions, never rounded, and station minutes and
weights are their exact sums; every figure goes out by staffing.figure: in full, with no trailing zeros and never an
exponent, when its decimal ends (every per-piece step's does), otherwise rounded half up to 2 decimals (a step per
bundle spread over a bundle size whose division does not end), the app's rule for such a figure. Each station's
operators, the time for each, its cycle, its people and the line's machines come from app/staffing.py (SPEC S6, D6):
the page sends its operators and grade list with the stations, and an operator moves with its station. A station is
proposed on allowed minutes; it is flagged past the target line on its cycle. Capacity in pieces, the
balance measures and, when the page sends one, an actual result's efficiencies come from app/capacity.py. Rates and
costs never go out here: the cost view works them from the same stations (app/costing.py, SPEC S7).
"""

import heapq
import math
from fractions import Fraction
from typing import Any

from app.allowances import allowed_minutes, exact
from app.allowances import text as exact_text
from app.capacity import ActualMalformed, capacity, read_actual
from app.sequence_file import read_sequence
from app.staffing import Malformed, Skill, figure, labour_content, read_skill, renumber, staff
from app.takt import exact_value, takt


class BadRequest(ValueError):
    """The request is not a balance request this route can work: each item says what is wrong, in plain English."""

    def __init__(self, errors: list[str]):
        super().__init__("; ".join(errors))
        self.errors = errors


class MoveRefused(ValueError):
    """The move would put a step in an earlier station than one of its predecessors. Each item names both steps."""

    def __init__(self, problems: list[dict[str, Any]]):
        super().__init__("; ".join(f"{p['op_id']} and {p['other']}" for p in problems))
        self.problems = problems


class _Line:
    """The sequence's steps in rank order, with each one's allowed minutes per piece, weight and predecessors. A step
    per bundle counts its allowed minutes per bundle spread over the bundle size."""

    def __init__(self, data: dict[str, Any], bundle: int):
        operations = data["operations"]
        settings = data["settings"]
        index = {op["op_id"]: i for i, op in enumerate(operations)}
        order = _topological(operations, index)
        per_bundle = [op["time_basis"] == "per_bundle" for op in operations]
        # Allowed minutes for the time basis the file gives (per piece, or per bundle), then per piece.
        basis = [allowed_minutes(op, settings) for op in operations]
        allowed = [Fraction(basis[i]) / bundle if per_bundle[i] else Fraction(basis[i]) for i in range(len(operations))]
        run = [Fraction(exact(op.get("machine_run_min", 0))) / (bundle if per_bundle[i] else 1)
               for i, op in enumerate(operations)]
        follows: list[list[int]] = [list(dict.fromkeys(index[name] for name in op["predecessors"])) for op in operations]

        # Every step after each one, as a bit set over the file's order, worked from the last step back.
        children: list[list[int]] = [[] for _ in operations]
        for i, op in enumerate(operations):
            for name in op["predecessors"]:
                children[index[name]].append(i)
        after = [0] * len(operations)
        for i in reversed(order):
            for c in children[i]:
                after[i] |= (1 << c) | after[c]
        # Each weight sums the allowed minutes of the steps in its bit set. They are exact fractions, so they are summed
        # as whole units of their common denominator, a byte of the set at a time: for each group of 8 steps, a table
        # of the sums of every subset of them. A long sequence stays quick this way (a bit at a time, 10,000 steps in a
        # row took over half a minute).
        scale = math.lcm(1, *(a.denominator for a in allowed))
        units = [int(a * scale) for a in allowed]
        blocks = (len(operations) + 7) // 8
        tables = []
        for b in range(blocks):
            table = [0] * 256
            for v in range(1, 256):
                low = (v & -v).bit_length() - 1
                j = 8 * b + low
                table[v] = table[v & (v - 1)] + (units[j] if j < len(operations) else 0)
            tables.append(table)
        weight = [Fraction(units[i] + sum(map(list.__getitem__, tables, after[i].to_bytes(blocks, "little"))), scale)
                  for i in range(len(operations))]
        followers: list[list[int]] = [[] for _ in operations]
        for c in range(len(operations)):
            for p in follows[c]:
                followers[p].append(c)

        position = {i: n for n, i in enumerate(order)}
        self.operations = operations
        self.index = index
        self.bundle = bundle
        self.per_bundle = per_bundle
        self.basis = basis
        self.allowed = allowed
        self.run = run
        self.weight = weight
        self.follows = follows
        self.followers = followers
        # Heaviest first; equal weights in the order above, which puts every step after its predecessors.
        self.ranked = sorted(range(len(operations)), key=lambda i: (-weight[i], position[i]))
        self.rank = {i: n + 1 for n, i in enumerate(self.ranked)}
        self.steps = list(range(len(operations)))


def _topological(operations: list[dict[str, Any]], index: dict[str, int]) -> list[int]:
    """The steps in an order where each comes after its predecessors, and otherwise in file order. The reader has
    already refused a file with a predecessor loop, so every step is reached."""
    waiting = [len(op["predecessors"]) for op in operations]
    children: list[list[int]] = [[] for _ in operations]
    for i, op in enumerate(operations):
        for name in op["predecessors"]:
            children[index[name]].append(i)
    ready = [i for i, count in enumerate(waiting) if count == 0]
    heapq.heapify(ready)
    order: list[int] = []
    while ready:
        i = heapq.heappop(ready)
        order.append(i)
        for c in children[i]:
            waiting[c] -= 1
            if waiting[c] == 0:
                heapq.heappush(ready, c)
    return order


def _propose(line: _Line, target: Fraction) -> list[list[int]]:
    stations: list[list[int]] = []
    loads: list[Fraction] = []
    where: dict[int, int] = {}
    for i in line.ranked:
        earliest = max((where[p] for p in line.follows[i]), default=0)
        fit = next((s for s in range(earliest, len(stations)) if loads[s] + line.allowed[i] <= target), None)
        if fit is None:
            stations.append([])
            loads.append(Fraction(0))
            fit = len(stations) - 1
        stations[fit].append(i)
        loads[fit] += line.allowed[i]
        where[i] = fit
    return stations


def _labour(line: _Line) -> Fraction:
    """The line's labour content per piece (staffing.labour_content), its steps per bundle at their share per piece."""
    ops = line.operations
    return labour_content([line.allowed[i] for i in line.steps], [ops[i].get("crew_size", 1) for i in line.steps])


def labour(data: dict[str, Any], bundle: int) -> Fraction:
    """The labour content per piece of a sequence read by the reader, at a bundle size: the figure a balance's capacity
    uses, for the front door's line target (app/front_door.py)."""
    return _labour(_Line(data, bundle))


def station_minutes(data: dict[str, Any], bundle: int, stations: list[list[str]]) -> list[Fraction]:
    """Each station's allowed minutes per piece, exact, its steps named by id: with one operator at 100%, the station's
    cycle (staffing.py). For the front door's parallel operators (app/front_door.py)."""
    line = _Line(data, bundle)
    return [sum((line.allowed[line.index[op_id]] for op_id in members), Fraction(0)) for members in stations]


def _answer(data: dict[str, Any], line: _Line, scenario: dict[str, Any], stations: list[list[int]],
            moved: dict[str, Any] | None, skill: Skill,
            actual: dict[str, Any] | None) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """The answer, and each station's exact times for its operators, people and crew, which the cost view uses
    (app/costing.py) and which never go out in the answer."""
    target = exact_value(scenario, "target_cycle_min")
    ops = line.operations
    stations = [sorted(members, key=line.rank.__getitem__) for members in stations]
    staffed = staff(skill, stations, ops, line.allowed, line.run, target, scenario, line.steps)
    labour = _labour(line)
    shown, flags, timed = [], [], []
    # A sequence of more than one step with no step links at all: the proposal then has no build order to keep, so
    # its stations may break one. A warning only; the balance is made as for any sequence.
    if len(line.steps) > 1 and not any(line.follows[i] for i in line.steps):
        flags.append({"reason": "no_step_links"})
    for number, (members, crew) in enumerate(zip(stations, staffed["stations"], strict=True), start=1):
        timed.append({"number": number, "operators": [t["name"] for t in crew["operators"]], "people": crew["people"],
                      "times": crew.pop("_times"), "levels": crew.pop("_levels"), "crew": crew.pop("_crew")})
        total = sum((line.allowed[i] for i in members), Fraction(0))
        shown.append({
            "number": number,
            "op_ids": [ops[i]["op_id"] for i in members],
            "allowed_min": figure(total),
            **crew,
        })
        for i in members:
            if line.allowed[i] > target:
                flags.append({"reason": "step_longer_than_target", "op_id": ops[i]["op_id"], "station": number,
                              "allowed_min": figure(line.allowed[i])})
        if crew["over_target"]:
            flags.append({"reason": "station_past_target", "station": number, "cycle_min": crew["cycle_min"],
                          "over_by_min": crew["over_by_min"]})
    return {
        "sequence": {"key": data["sequence"]["key"], "version": data["sequence"]["version"]},
        "takt": scenario,
        "settings": {name: data["settings"][name] for name in ("personal_fatigue_percent", "machine_delay_percent")},
        "steps": [{
            "op_id": ops[i]["op_id"],
            "step": ops[i]["step"],
            "operation": ops[i]["operation"],
            "kind": ops[i]["kind"],
            "basic_time_min": ops[i]["basic_time_min"],
            "time_basis": ops[i]["time_basis"],
            # Per piece: a step per bundle's share of its bundle's allowed minutes, which bundle_allowed_min gives.
            "allowed_min": figure(line.allowed[i]),
            "bundle_allowed_min": exact_text(line.basis[i]) if line.per_bundle[i] else None,
            "weight_min": figure(line.weight[i]),
            "rank": line.rank[i],
            "crew_size": ops[i].get("crew_size", 1),
            "machine_tool": ops[i].get("machine_tool"),
            "machine_run_min": figure(line.run[i]),
        } for i in line.ranked],
        "bundle_pieces": line.bundle,
        "stations": shown,
        "flags": flags,
        "moved": moved,
        "people_total": staffed["people_total"],
        "machines": staffed["machines"],
        "machine_inputs": staffed["machine_inputs"],
        "grades": staffed["grades"],
        "operators": staffed["operators"],
        "grades_dropped": staffed["grades_dropped"],
        "capacity": capacity(timed, labour, scenario, actual),
    }, timed


def _body(body: Any, names: tuple[str, ...]) -> dict[str, Any]:
    if not isinstance(body, dict):
        raise BadRequest(["request: not an object"])
    missing = [name for name in names if name not in body]
    if missing:
        raise BadRequest([f"request: {name} is missing" for name in missing])
    sequence = body["sequence"]
    if (not isinstance(sequence, dict) or not isinstance(sequence.get("key"), str)
            or isinstance(sequence.get("version"), bool) or not isinstance(sequence.get("version"), int)):
        raise BadRequest(["request: sequence must name a key and a whole version number"])
    return body


def _whole(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _skill(body: dict[str, Any], line: _Line) -> Skill:
    try:
        return read_skill(body.get("skill"), {line.operations[i]["op_id"]: i for i in line.ranked})
    except Malformed as exc:
        raise BadRequest(exc.errors) from exc


def _actual(body: dict[str, Any]) -> dict[str, Any] | None:
    try:
        return read_actual(body.get("actual"))
    except ActualMalformed as exc:
        raise BadRequest(exc.errors) from exc


def propose(body: Any, file_text: Any) -> dict[str, Any]:
    """The proposed stations. `file_text` is a callable giving the loaded file's text for a key and version. An
    operator keeps its station number; one past the last proposed station is left with none."""
    body = _body(body, ("sequence", "scenario"))
    scenario = takt(body["scenario"])
    data = read_sequence(file_text(body["sequence"]["key"], body["sequence"]["version"]))
    line = _Line(data, scenario["inputs"]["bundle_pieces"])
    skill = _skill(body, line)
    actual = _actual(body)
    stations = _propose(line, exact_value(scenario, "target_cycle_min"))
    renumber(skill, None, len(stations))
    return _answer(data, line, scenario, stations, None, skill, actual)[0]


def restation(body: Any, file_text: Any) -> dict[str, Any]:
    """The given stations worked out again, after one hand move when the request has one."""
    return restation_timed(body, file_text)[0]


def restation_timed(body: Any, file_text: Any) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """restation's answer, and each station's exact times, people and crew, for the cost view (app/costing.py)."""
    body = _body(body, ("sequence", "scenario", "stations"))
    scenario = takt(body["scenario"])
    data = read_sequence(file_text(body["sequence"]["key"], body["sequence"]["version"]))
    line = _Line(data, scenario["inputs"]["bundle_pieces"])
    stations = _stations(body["stations"], line)
    skill = _skill(body, line)
    actual = _actual(body)
    where = _where(stations)
    conflicts = [problem for i in line.ranked for problem in _conflicts(line, where, i)]
    if conflicts:
        raise BadRequest([f"stations: {p['op_id']} is in station {p['station']}, earlier than {p['other']} in station"
                          f" {p['other_station']}, which it must follow" for p in conflicts if p["reason"] == "predecessor_later"])
    moved, mapping = None, None
    if body.get("move") is not None:
        stations, moved, mapping = _move(body["move"], line, stations)
    renumber(skill, mapping, len(stations))
    return _answer(data, line, scenario, stations, moved, skill, actual)


def _stations(raw: Any, line: _Line) -> list[list[int]]:
    """The stations as the page sent them: every step exactly once, no station empty."""
    ops = line.operations
    if not isinstance(raw, list) or not all(isinstance(s, list) and s for s in raw) or len(raw) > len(line.ranked):
        raise BadRequest(["stations: must be a list of stations, each a list of at least one step id"])
    errors: list[str] = []
    seen: set[int] = set()
    stations: list[list[int]] = []
    for members in raw:
        station = []
        for name in members:
            i = line.index.get(name) if isinstance(name, str) else None
            if i is None:
                errors.append(f"stations: {str(name)[:64]!r} is not a step of this sequence")
            elif i in seen:
                errors.append(f"stations: {name} is in more than one place")
            else:
                seen.add(i)
                station.append(i)
        stations.append(station)
    missing = [ops[i]["op_id"] for i in line.ranked if i not in seen]
    if missing:
        errors.append(f"stations: {', '.join(missing[:20])} {'is' if len(missing) == 1 else 'are'} in no station")
    if errors:
        raise BadRequest(errors[:50])
    return stations


def _where(stations: list[list[int]]) -> dict[int, int]:
    """Each step's station, counted from 0."""
    return {j: s for s, members in enumerate(stations) for j in members}


def _conflicts(line: _Line, where: dict[int, int], i: int) -> list[dict[str, Any]]:
    """Each predecessor of step i in a later station than i, and each step that must follow i in an earlier one."""
    ops = line.operations
    found = []
    for p in line.follows[i]:
        if where[p] > where[i]:
            found.append({"reason": "predecessor_later", "op_id": ops[i]["op_id"], "station": where[i] + 1,
                          "other": ops[p]["op_id"], "other_station": where[p] + 1})
    for c in line.followers[i]:
        if where[c] < where[i]:
            found.append({"reason": "follower_earlier", "op_id": ops[i]["op_id"], "station": where[i] + 1,
                          "other": ops[c]["op_id"], "other_station": where[c] + 1})
    return found


def _move(raw: Any, line: _Line, stations: list[list[int]]) -> tuple[list[list[int]], dict[str, Any], list[int | None]]:
    """The stations after the move, the move as made, and each old station's new number (None: emptied, dropped)."""
    if not isinstance(raw, dict) or not isinstance(raw.get("op_id"), str) or not _whole(raw.get("to")):
        raise BadRequest(["move: must name a step (op_id) and a station number (to)"])
    i = line.index.get(raw["op_id"])
    if i is None:
        raise BadRequest([f"move: {raw['op_id'][:64]!r} is not a step in the stations"])
    to = raw["to"]
    if not 1 <= to <= len(stations) + 1:
        raise BadRequest([f"move: station {to} does not exist; give 1 to {len(stations)}, or {len(stations) + 1} for a"
                          " new station"])
    start = next(s for s, members in enumerate(stations) if i in members) + 1
    after = [[j for j in members if j != i] for members in stations] + [[]]
    after[to - 1].append(i)
    problems = [{**problem, "to": to} for problem in _conflicts(line, _where(after), i)]
    if problems:
        raise MoveRefused(problems)
    kept = [members for members in after if members]
    final = next(s for s, members in enumerate(kept) if i in members) + 1
    numbers = [n for n in range(len(after)) if after[n]]
    mapping = [numbers.index(n) + 1 if after[n] else None for n in range(len(stations))]
    return kept, {"op_id": line.operations[i]["op_id"], "from": start, "to": final}, mapping
