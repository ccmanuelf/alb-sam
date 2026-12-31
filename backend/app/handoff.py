"""A calculator's hand-off file beside the balance: the calculator's own capacity answer, compared with ALB-SAM's plan
(SPEC S8, the owner's decisions of 2026-12-31).

The calculators are optional add-ons: ALB-SAM runs every calculation of its own without a hand-off file, and reading
one changes none of them. A file that carries the optional `capacity` block (format version 2) gives the calculator's
own capacity answer, a week's output in its own unit; ALB-SAM shows it as written, rounded for display, beside its own
plan for the balance on the page, and flags the plan when it is above the calculator's answer. ALB-SAM does no
arithmetic on the calculator's capacity figure: its own figure comes from its own code (only the hours a week the
calculator's answer used are borrowed, to put ALB-SAM's plan in the same week), and where the two differ, ALB-SAM's
governs every calculation here, since it may count variables or cases the calculator does not; that does not make the
calculator wrong (the owner, 2026-12-31).

This reader is ALB-SAM's own and kept small. It checks the envelope the calculators' conventions note sets (section 6,
conventions version 1.4): format_version, conventions_version, calculator, app_version, purpose, created_at,
settings_version, order {name, quantity, unit}, work_lines, material_lines and flags, and nothing else at the top but
the capacity block; a format 1 file has no block, a format 2 file has one. A newer format, a key that names a rate or a
cost (at any depth, balance_file.money_keys), or a field written another way is refused by name. Work and material
lines are checked only as lists of objects: ALB-SAM reads none of their minutes. The Sequence builder owns the
sequence file; this is not that format.

The block is read for the two calculators that write one, each by its README's field names:

    cutting-room              pieces_per_week, limited_by, hours_per_week (the hours a week its answer used),
                              plies_per_week, pieces_per_hour, efficiency_percent
    panel-harness-calculator  unit, units_per_week, limiting_area (with its people, people needed and hours per
                              person-week in areas), target_efficiency_percent, engineering_minutes_per_job, units_in_job

A figure the calculator has no people for is null (the panel harness README); a capacity answer that is null, or a
block from another calculator, leaves the comparison skipped, saying why. A file with no block (format 1, as the
thread and embroidery calculators write) carries no capacity answer: the comparison is skipped, and nothing else
changes.

ALB-SAM's plan is the balance's own forecast, the line's planned output: the slowest station's output × planned
efficiency (capacity.forecast_per_hour, the same figure the capacity panel shows per hour). The scenario holds one
shift and no week, so the plan is put in the calculator's week, over the hours a week the calculator's answer used:

    ALB-SAM's plan per week = ((forecast per hour) × (hours a week, from the calculator's file))

the cutting room's hours_per_week, or the limiting area's hours_per_person_week. One piece of the line counts as one
unit of the calculator's answer (a cut piece, a panel). The plan is above the calculator's capacity when its exact value
is above the calculator's figure as written. Both figures are shown rounded half up to 2 places, trailing zeros
dropped (shown), display only. Nothing is kept: the page sends the file's text with each comparison.
"""

import math
from fractions import Fraction
from typing import Any

from app.allowances import exact
from app.balance import BadRequest, restation_timed
from app.balance_file import BalanceFileRefused, money_keys, parse_json
from app.capacity import forecast_per_hour
from app.staffing import figure
from app.takt import LARGEST

# The format versions this reader takes: 1 (no capacity block) and 2 (with one).
FORMAT_VERSIONS = (1, 2)
TOP = ("format_version", "conventions_version", "calculator", "app_version", "purpose", "created_at",
       "settings_version", "order", "work_lines", "material_lines", "flags")
ORDER = ("name", "quantity", "unit")
CUTTING = "cutting-room"
HARNESS = "panel-harness-calculator"
# Each known block's fields, as the calculator's README names them: "number" (null allowed), "text" or "areas".
BLOCKS: dict[str, dict[str, str]] = {
    CUTTING: {"pieces_per_week": "number", "plies_per_week": "number", "pieces_per_hour": "number",
              "hours_per_week": "number", "limited_by": "text", "efficiency_percent": "number"},
    HARNESS: {"unit": "text", "units_per_week": "number", "limiting_area": "text", "limiting_area_people": "number",
              "limiting_area_people_needed": "number", "target_efficiency_percent": "number", "areas": "areas",
              "engineering_minutes_per_job": "number", "units_in_job": "number"},
}
AREA = {"area": "text", "people": "number", "hours_per_person_week": "number", "units_per_week": "number",
        "people_needed": "number"}
# Guards on a request's size, not rules of the format.
MOST_ITEMS = 2000
MOST_PROBLEMS = 50
TEXT_SHOWN = 120


class HandoffRefused(ValueError):
    """The hand-off file was refused. Each item names the field and why."""

    def __init__(self, problems: list[dict[str, Any]]):
        super().__init__("; ".join(f"{p['field']}: {p['reason']}" for p in problems))
        self.problems = problems


def shown(value: Fraction) -> str:
    """A figure as this comparison shows it: rounded half up to 2 places, trailing zeros dropped, display only (the
    rounding capacity.pct and takt.py use). Every figure here is 0 or more."""
    whole, part = divmod(math.floor(value * 100 + Fraction(1, 2)), 100)
    return f"{whole}.{part:02d}".rstrip("0").rstrip(".")


def _number(raw: Any, field: str, problems: list[dict[str, Any]], null: bool = True) -> None:
    if raw is None:
        if not null:
            problems.append({"field": field, "reason": "blank"})
        return
    if isinstance(raw, bool) or not isinstance(raw, int | float) or (isinstance(raw, float) and not math.isfinite(raw)):
        problems.append({"field": field, "reason": "not_a_number"})
    elif raw < 0:
        problems.append({"field": field, "reason": "negative"})
    elif raw >= LARGEST:
        problems.append({"field": field, "reason": "too_large", "limit": LARGEST})


def _text(raw: Any, field: str, problems: list[dict[str, Any]], blank_ok: bool = False) -> None:
    if not isinstance(raw, str):
        problems.append({"field": field, "reason": "blank" if raw is None else "not_text"})
    elif not blank_ok and not raw.strip():
        problems.append({"field": field, "reason": "blank"})


def _fields(item: Any, names: tuple[str, ...] | list[str], field: str, problems: list[dict[str, Any]],
            optional: tuple[str, ...] = ()) -> bool:
    """Whether `item` is an object; every field of `names` it lacks, and every other it has, is a problem."""
    if not isinstance(item, dict):
        problems.append({"field": field, "reason": "not_an_object"})
        return False
    for key in item:
        if key not in names and key not in optional:
            problems.append({"field": f"{field}.{key}"[:TEXT_SHOWN] if field != "file" else str(key)[:TEXT_SHOWN],
                             "reason": "unknown_field"})
    for key in names:
        if key not in item:
            problems.append({"field": f"{field}.{key}" if field != "file" else key, "reason": "missing"})
    return True


def _list(raw: Any, field: str, problems: list[dict[str, Any]], of: str) -> list[Any]:
    if not isinstance(raw, list) or len(raw) > MOST_ITEMS:
        problems.append({"field": field, "reason": "not_a_list", "limit": MOST_ITEMS})
        return []
    for i, item in enumerate(raw):
        if of == "object" and not isinstance(item, dict):
            problems.append({"field": f"{field}[{i}]", "reason": "not_an_object"})
        elif of == "text" and not isinstance(item, str):
            problems.append({"field": f"{field}[{i}]", "reason": "not_text"})
    return raw


def _block(calculator: str, block: Any, problems: list[dict[str, Any]]) -> None:
    fields = BLOCKS[calculator]
    if not _fields(block, list(fields), "capacity", problems):
        return
    for name, kind in fields.items():
        if name not in block:
            continue
        here = f"capacity.{name}"
        if kind == "number":
            _number(block[name], here, problems)
        elif kind == "text":
            _text(block[name], here, problems)
        else:
            for i, area in enumerate(_list(block[name], here, problems, "object")):
                if _fields(area, list(AREA), f"{here}[{i}]", problems):
                    for key, area_kind in AREA.items():
                        if key in area:
                            (_number if area_kind == "number" else _text)(area[key], f"{here}[{i}].{key}", problems)
    if calculator == HARNESS and isinstance(block.get("limiting_area"), str) and isinstance(block.get("areas"), list):
        names = [area.get("area") for area in block["areas"] if isinstance(area, dict)]
        if block["limiting_area"] not in names:
            problems.append({"field": "capacity.limiting_area", "reason": "not_an_area",
                             "value": block["limiting_area"][:TEXT_SHOWN]})


def read(text: Any) -> dict[str, Any]:
    """The hand-off file's text, checked: its envelope, and its capacity block when it has one. Raises HandoffRefused
    naming every problem found."""
    if not isinstance(text, str):
        raise BadRequest(["request: file must be the hand-off file's text"])
    try:
        data = parse_json(text)
    except BalanceFileRefused as exc:
        raise HandoffRefused(exc.problems) from exc
    if not isinstance(data, dict):
        raise HandoffRefused([{"field": "file", "reason": "not_an_object"}])
    # Its version and money first: past either, the other fields are not this format's to check.
    problems: list[dict[str, Any]] = []
    version = data.get("format_version")
    if isinstance(version, bool) or not isinstance(version, int):
        problems.append({"field": "format_version", "reason": "not_supported"})
    elif version > max(FORMAT_VERSIONS):
        problems.append({"field": "format_version", "reason": "newer", "value": version})
    elif version not in FORMAT_VERSIONS:
        problems.append({"field": "format_version", "reason": "not_supported", "value": version})
    problems += [{"field": path, "reason": "rate_or_cost"} for path in money_keys(data)]
    if problems:
        raise HandoffRefused(problems[:MOST_PROBLEMS])

    _fields(data, TOP, "file", problems, optional=("capacity",))
    if version == 1 and "capacity" in data:
        problems.append({"field": "capacity", "reason": "block_needs_format_2"})
    if version == 2 and "capacity" not in data:
        problems.append({"field": "capacity", "reason": "format_2_needs_block"})
    for name in ("conventions_version", "calculator", "app_version", "purpose", "created_at"):
        if name in data:
            _text(data[name], name, problems)
    if "settings_version" in data and (isinstance(data["settings_version"], bool)
                                       or not isinstance(data["settings_version"], int)):
        problems.append({"field": "settings_version", "reason": "not_whole"})
    order = data.get("order")
    if "order" in data and _fields(order, ORDER, "order", problems):
        if "name" in order:
            _text(order["name"], "order.name", problems, blank_ok=True)
        if "quantity" in order:
            _number(order["quantity"], "order.quantity", problems, null=False)
        if "unit" in order:
            _text(order["unit"], "order.unit", problems)
    for name in ("work_lines", "material_lines"):
        if name in data:
            _list(data[name], name, problems, "object")
    if "flags" in data:
        _list(data["flags"], "flags", problems, "text")
    calculator = data.get("calculator")
    if version == 2 and "capacity" in data and calculator in BLOCKS:
        _block(calculator, data["capacity"], problems)
    if problems:
        raise HandoffRefused(problems[:MOST_PROBLEMS])
    return data


def _exact(raw: Any) -> Fraction | None:
    return None if raw is None else Fraction(exact(raw))


def capacity_answer(data: dict[str, Any]) -> tuple[dict[str, Any] | None, str | None]:
    """The calculator's capacity answer as this comparison uses it (its kind, unit, figure a week, what limits it, the
    hours a week it used and its efficiency, each exact), or None with why the comparison is skipped."""
    block = data.get("capacity")
    if block is None:
        return None, "no_capacity_block"
    calculator = data["calculator"]
    if calculator not in BLOCKS:
        return None, "no_reader"
    if calculator == CUTTING:
        answer = {"kind": "cutting", "unit": "pieces", "per_week": _exact(block["pieces_per_week"]),
                  "limited_by": block["limited_by"], "hours_per_week": _exact(block["hours_per_week"]),
                  "efficiency_pct": _exact(block["efficiency_percent"])}
    else:
        limiting = next(area for area in block["areas"] if area["area"] == block["limiting_area"])
        answer = {"kind": "harness", "unit": block["unit"], "per_week": _exact(block["units_per_week"]),
                  "limited_by": block["limiting_area"], "hours_per_week": _exact(limiting["hours_per_person_week"]),
                  "efficiency_pct": _exact(block["target_efficiency_percent"])}
    if answer["per_week"] is None:
        return None, "no_figure"
    return answer, None


def summary(data: dict[str, Any]) -> dict[str, Any]:
    """What the page shows of the file itself: who wrote it, when, for which order, and its own notes."""
    order = data["order"]
    return {
        "calculator": data["calculator"][:TEXT_SHOWN],
        "format_version": data["format_version"],
        "conventions_version": data["conventions_version"][:TEXT_SHOWN],
        "app_version": data["app_version"][:TEXT_SHOWN],
        "created_at": data["created_at"][:TEXT_SHOWN],
        "order": {"name": order["name"][:TEXT_SHOWN], "quantity": figure(Fraction(exact(order["quantity"]))),
                  "unit": order["unit"][:TEXT_SHOWN]},
        "flags": [flag[:400] for flag in data["flags"][:50]],
    }


def compare(body: Any, file_text: Any) -> dict[str, Any]:
    """The page's balance, worked out again (app/balance.py, restation_timed), and the hand-off file it sends (`file`,
    its text): the file's summary and, when it carries a capacity answer, that answer beside ALB-SAM's plan per week.
    `file_text` gives a loaded sequence's text by key and version. Nothing is kept."""
    if not isinstance(body, dict):
        raise BadRequest(["request: not an object"])
    data = read(body.get("file"))
    balance, timed = restation_timed({key: body[key] for key in ("sequence", "scenario", "stations", "skill")
                                      if key in body}, file_text)
    answer, skipped = capacity_answer(data)
    comparison = None
    if answer is not None:
        hours = answer["hours_per_week"]
        line = balance["capacity"]["line"]
        forecast = forecast_per_hour(timed, balance["takt"]) if line is not None else None
        plan = forecast * hours if forecast is not None and hours else None
        comparison = {
            "kind": answer["kind"],
            "unit": answer["unit"][:TEXT_SHOWN],
            "per_week": shown(answer["per_week"]),
            "limited_by": answer["limited_by"][:TEXT_SHOWN],
            "hours_per_week": None if hours is None else shown(hours),
            "efficiency_pct": None if answer["efficiency_pct"] is None else shown(answer["efficiency_pct"]),
            # The capacity panel's own forecast figure, the one this plan is worked from.
            "plan_per_hour": None if line is None else line["forecast_per_hour"],
            "plan_per_week": None if plan is None else shown(plan),
            "plan_reason": "no_station_time" if line is None else ("no_hours" if plan is None else None),
            "above": None if plan is None else plan > answer["per_week"],
        }
    return {"file": summary(data), "comparison": comparison, "skipped": skipped}
