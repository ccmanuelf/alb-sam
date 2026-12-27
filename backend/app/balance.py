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
so every step comes after all of its predecessors and the proposal can never break one.

Steps whose time basis is per bundle are left out, with a note, whatever their kind: spreading a bundle over its pieces
comes later (SPEC S5). The order they stand in still holds: a step after one left out follows that step's own
predecessors.

A hand move takes the current stations and moves one step to another station, or to a new one at the end. A move that
puts a step in an earlier station than one of its predecessors is refused, naming both steps; a move that takes a
station past the target line is made, and flagged. A station left empty is dropped and the rest numbered again.
Nothing here is kept: the page sends the stations back with each move.

Allowed minutes come from app/allowances.py, the Sequence builder's rule kept here as an exact copy, so a step gives
the same allowed minutes in both apps. They are exact decimals, never rounded, and station minutes and weights are
their exact sums; every figure goes out as decimal text with no trailing zeros and never an exponent. Each station's
operators, the time for each, its cycle, its people and the line's machines come from app/staffing.py (SPEC S6, D6):
the page sends its operators and grade list with the stations, and an operator moves with its station. A station is
proposed on allowed minutes; it is flagged past the target line on its cycle. Capacity in pieces, the
balance measures and, when the page sends one, an actual result's efficiencies come from app/capacity.py. Rates and
costs come later (SPEC S7).
"""

import heapq
from decimal import Decimal
from fractions import Fraction
from typing import Any

from app.allowances import allowed_minutes, exact, exact_arithmetic
from app.allowances import text as exact_text
from app.capacity import ActualMalformed, capacity, read_actual
from app.sequence_file import read_sequence
from app.staffing import Malformed, Skill, labour_content, read_skill, renumber, staff
from app.takt import takt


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
    """The sequence's per-piece steps in rank order, with each one's allowed minutes, weight and predecessors."""

    def __init__(self, data: dict[str, Any]):
        operations = data["operations"]
        settings = data["settings"]
        index = {op["op_id"]: i for i, op in enumerate(operations)}
        order = _topological(operations, index)
        per_piece = [op["time_basis"] == "per_piece" for op in operations]
        allowed = [allowed_minutes(op, settings) if per_piece[i] else Decimal(0) for i, op in enumerate(operations)]

        # The per-piece steps each step must follow: its own per-piece predecessors, and through a step left out (its
        # time basis is per bundle), that step's. Worked in an order where every predecessor comes first, so no recursion.
        follows: list[list[int]] = [[] for _ in operations]
        for i in order:
            seen: dict[int, None] = {}
            for name in operations[i]["predecessors"]:
                p = index[name]
                for q in ([p] if per_piece[p] else follows[p]):
                    seen.setdefault(q, None)
            follows[i] = list(seen)

        # Every step after each one, as a bit set over the file's order, worked from the last step back.
        children: list[list[int]] = [[] for _ in operations]
        for i, op in enumerate(operations):
            for name in op["predecessors"]:
                children[index[name]].append(i)
        after = [0] * len(operations)
        for i in reversed(order):
            for c in children[i]:
                after[i] |= (1 << c) | after[c]
        # Each weight sums the allowed minutes of the steps in its bit set. Allowed minutes are exact decimals, so they
        # are summed as whole units of the smallest place any of them uses, a byte of the set at a time: for each group
        # of 8 steps, a table of the sums of every subset of them. A long sequence stays quick this way (a bit at a
        # time, 10,000 steps in a row took over half a minute).
        places = max([0, *(-a.as_tuple().exponent for a in allowed)])
        with exact_arithmetic():
            units = [int(a.scaleb(places)) for a in allowed]
        blocks = (len(operations) + 7) // 8
        tables = []
        for b in range(blocks):
            table = [0] * 256
            for v in range(1, 256):
                low = (v & -v).bit_length() - 1
                j = 8 * b + low
                table[v] = table[v & (v - 1)] + (units[j] if j < len(operations) else 0)
            tables.append(table)
        with exact_arithmetic():
            weight = [Decimal(units[i] + sum(map(list.__getitem__, tables, after[i].to_bytes(blocks, "little"))))
                      .scaleb(-places) for i in range(len(operations))]
        followers: list[list[int]] = [[] for _ in operations]
        for c in range(len(operations)):
            if per_piece[c]:
                for p in follows[c]:
                    followers[p].append(c)

        position = {i: n for n, i in enumerate(order)}
        self.operations = operations
        self.index = index
        self.allowed = allowed
        self.weight = weight
        self.follows = follows
        self.followers = followers
        # Heaviest first; equal weights in the order above, which puts every step after its predecessors.
        self.ranked = sorted((i for i in range(len(operations)) if per_piece[i]), key=lambda i: (-weight[i], position[i]))
        self.rank = {i: n + 1 for n, i in enumerate(self.ranked)}
        self.left_out = [i for i in order if not per_piece[i]]
        self.per_piece = [i for i in range(len(operations)) if per_piece[i]]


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


def _propose(line: _Line, target: Decimal) -> list[list[int]]:
    stations: list[list[int]] = []
    loads: list[Decimal] = []
    where: dict[int, int] = {}
    with exact_arithmetic():
        for i in line.ranked:
            earliest = max((where[p] for p in line.follows[i]), default=0)
            fit = next((s for s in range(earliest, len(stations)) if loads[s] + line.allowed[i] <= target), None)
            if fit is None:
                stations.append([])
                loads.append(Decimal(0))
                fit = len(stations) - 1
            stations[fit].append(i)
            loads[fit] += line.allowed[i]
            where[i] = fit
    return stations


def _answer(data: dict[str, Any], line: _Line, scenario: dict[str, Any], stations: list[list[int]],
            moved: dict[str, Any] | None, skill: Skill, actual: dict[str, Any] | None) -> dict[str, Any]:
    target = exact(scenario["target_cycle_min"])
    ops = line.operations
    stations = [sorted(members, key=line.rank.__getitem__) for members in stations]
    staffed = staff(skill, stations, ops, line.allowed, target, scenario, line.per_piece)
    labour = labour_content([Fraction(line.allowed[i]) for i in line.per_piece],
                            [ops[i].get("crew_size", 1) for i in line.per_piece])
    shown, flags, timed = [], [], []
    for number, (members, crew) in enumerate(zip(stations, staffed["stations"], strict=True), start=1):
        timed.append({"number": number, "operators": [t["name"] for t in crew["operators"]], "people": crew["people"],
                      "times": crew.pop("_times")})
        with exact_arithmetic():
            total = sum((line.allowed[i] for i in members), Decimal(0))
        shown.append({
            "number": number,
            "op_ids": [ops[i]["op_id"] for i in members],
            "allowed_min": exact_text(total),
            **crew,
        })
        for i in members:
            if line.allowed[i] > target:
                flags.append({"reason": "step_longer_than_target", "op_id": ops[i]["op_id"], "station": number,
                              "allowed_min": exact_text(line.allowed[i])})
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
            "allowed_min": exact_text(line.allowed[i]),
            "weight_min": exact_text(line.weight[i]),
            "rank": line.rank[i],
            "crew_size": ops[i].get("crew_size", 1),
            "machine_tool": ops[i].get("machine_tool"),
            "machine_run_min": exact_text(exact(ops[i].get("machine_run_min", 0))),
        } for i in line.ranked],
        "stations": shown,
        "flags": flags,
        "left_out": [{"op_id": ops[i]["op_id"], "operation": ops[i]["operation"], "reason": "per_bundle"}
                     for i in line.left_out],
        "moved": moved,
        "people_total": staffed["people_total"],
        "machines": staffed["machines"],
        "machine_inputs": staffed["machine_inputs"],
        "grades": staffed["grades"],
        "operators": staffed["operators"],
        "grades_dropped": staffed["grades_dropped"],
        "capacity": capacity(timed, labour, scenario, actual),
    }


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
    line = _Line(data)
    skill = _skill(body, line)
    actual = _actual(body)
    stations = _propose(line, exact(scenario["target_cycle_min"]))
    renumber(skill, None, len(stations))
    return _answer(data, line, scenario, stations, None, skill, actual)


def restation(body: Any, file_text: Any) -> dict[str, Any]:
    """The given stations worked out again, after one hand move when the request has one."""
    body = _body(body, ("sequence", "scenario", "stations"))
    scenario = takt(body["scenario"])
    data = read_sequence(file_text(body["sequence"]["key"], body["sequence"]["version"]))
    line = _Line(data)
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
    """The stations as the page sent them: every per-piece step exactly once, no station empty."""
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
            elif i not in line.rank:
                errors.append(f"stations: {name} is a step whose time basis is per bundle, which is left out of the balance")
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
    if i is None or i not in line.rank:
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
