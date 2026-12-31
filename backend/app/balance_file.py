"""The balance file: the balance on the page written to JSON, and read back to restore it.

ALB-SAM owns this format: its schema and an example are in balance-format/ at the repository's top, with their checksum
list, as the Sequence builder keeps format/ for its file. It carries a format name and version, then what a reader
needs, in minutes and quantities only, never a rate or a cost: an operator's performance rate goes as performance_pct,
a percent of the hourly target (SPEC D6), and a key that names a rate or a cost is refused when a file is read back.

    format, format_version     "alb-sam-balance", 1
    created_at                 when it was written, UTC
    sequence                   the sequence key and version it balances, and the product's name
    scenario                   the scenario's inputs, as takt.py accepted them
    grades, operators          the grade list, and each operator's name, performance, station and grades
    stations                   each station's steps (id, operation, allowed minutes), operators, cycle, people, waiting
    figures                    takt, the target cycle, people, the bottleneck, output, forecast, machines

Every figure is worked out again by the same code the page's balance uses (app/balance.py), never taken from the file:
reading a file back checks it (its name and version, no rate or cost, the schema, and the sequence version loaded and
open, each refused by name) and answers the inputs that restore the balance, with whether the figures it holds are
the ones worked out now. Nothing here is kept.
"""

import json
import re
from fractions import Fraction
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

from app.allowances import exact
from app.balance import restation
from app.sequence_file import read_sequence
from app.staffing import figure

FORMAT = "alb-sam-balance"
FORMAT_VERSION = 1
FORMAT_DIR = Path(__file__).resolve().parents[2] / "balance-format"
SCHEMA_PATH = FORMAT_DIR / "balance-v1.schema.json"
# The parts a file read back is compared on: everything but when it was written.
COMPARED = ("sequence", "scenario", "grades", "operators", "stations", "figures")
# A key holding any of these words names a money figure, which a balance file never carries.
MONEY = {"rate", "rates", "cost", "costs"}


class BalanceFileRefused(ValueError):
    """The balance file was refused. Each item names the field and why."""

    def __init__(self, problems: list[dict[str, Any]]):
        super().__init__("; ".join(f"{p['field']}: {p['reason']}" for p in problems))
        self.problems = problems


def _shown(value: float | int | None) -> str | None:
    return None if value is None else figure(Fraction(exact(value)))


def money_keys(value: Any, path: str = "") -> list[str]:
    """The path of every key, at any depth, whose words name a rate or a cost ("labor_rate", "costPerUnit")."""
    found: list[str] = []
    if isinstance(value, dict):
        for key, item in value.items():
            here = f"{path}.{key}" if path else str(key)
            words = re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+", str(key))
            if any(word.lower() in MONEY for word in words):
                found.append(here[:120])
            found += money_keys(item, here)
    elif isinstance(value, list):
        for i, item in enumerate(value):
            found += money_keys(item, f"{path}[{i}]")
    return found


class _Repeated(ValueError):
    pass


def _no_repeats(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    keys = [key for key, _ in pairs]
    if len(set(keys)) != len(keys):
        raise _Repeated(next(key for key in keys if keys.count(key) > 1))
    return dict(pairs)


def _constant(name: str) -> Any:
    raise ValueError(name)


MAX_DEPTH = 64


def too_deep(value: Any, limit: int = MAX_DEPTH) -> bool:
    """Whether lists and objects are nested more than `limit` levels deep in the value, walked without recursion, so
    the walks that follow (money_keys among them) never meet a depth past Python's own limit."""
    stack = [(value, 1)]
    while stack:
        item, depth = stack.pop()
        if isinstance(item, (dict, list)):
            if depth > limit:
                return True
            stack.extend((child, depth + 1) for child in (item.values() if isinstance(item, dict) else item))
    return False


def parse_json(text: str) -> Any:
    """The text as JSON: no NaN or Infinity, no key twice in one object, nested no more than MAX_DEPTH levels deep. A
    failure is refused by name."""
    try:
        data = json.loads(text, parse_constant=_constant, object_pairs_hook=_no_repeats)
    except _Repeated as exc:
        raise BalanceFileRefused([{"field": "file", "reason": "repeated_key", "key": str(exc)[:64]}]) from exc
    except RecursionError as exc:
        raise BalanceFileRefused([{"field": "file", "reason": "too_deep", "limit": MAX_DEPTH}]) from exc
    except ValueError as exc:
        raise BalanceFileRefused([{"field": "file", "reason": "not_json"}]) from exc
    if too_deep(data):
        raise BalanceFileRefused([{"field": "file", "reason": "too_deep", "limit": MAX_DEPTH}])
    return data


def export(body: Any, file_text: Any, created_at: str) -> dict[str, Any]:
    """The balance file for the page's stations, operators, grades and scenario. `file_text` gives a loaded sequence's
    text by key and version."""
    if not isinstance(body, dict):
        body = {}
    # The balance as the page has it, worked out again: no hand move, no actual result (the file holds neither).
    answer = restation({key: body[key] for key in ("sequence", "scenario", "stations", "skill") if key in body}, file_text)
    product = read_sequence(file_text(answer["sequence"]["key"], answer["sequence"]["version"]))["sequence"]
    steps = {step["op_id"]: step for step in answer["steps"]}
    line = answer["capacity"]["line"]
    takt = answer["takt"]
    return {
        "format": FORMAT,
        "format_version": FORMAT_VERSION,
        "created_at": created_at,
        "sequence": {"key": answer["sequence"]["key"], "version": answer["sequence"]["version"],
                     "product_name": product["product_name"]},
        "scenario": dict(takt["inputs"]),
        "grades": [{"name": grade["name"], "pct": grade["pct"]} for grade in answer["grades"]],
        "operators": [{"name": op["name"], "performance_pct": op["rate_pct"], "station": op["station"],
                       "grades": dict(op["grades"])} for op in answer["operators"]],
        "stations": [{
            "number": station["number"],
            "steps": [{"op_id": op_id, "operation": steps[op_id]["operation"], "allowed_min": steps[op_id]["allowed_min"]}
                      for op_id in station["op_ids"]],
            "allowed_min": station["allowed_min"],
            "operators": [operator["name"] for operator in station["operators"]],
            "cycle_min": station["cycle_min"],
            "people": station["people"],
            "waiting_min": station["waiting_min"],
            "over_target": station["over_target"],
        } for station in answer["stations"]],
        "figures": {
            "available_min": _shown(takt["available_min"]),
            "takt_min": _shown(takt["takt_min"]),
            "target_cycle_min": _shown(takt["target_cycle_min"]),
            "pitch_min": _shown(takt["pitch_min"]),
            "stations": len(answer["stations"]),
            "people_total": answer["people_total"],
            "bottleneck_station": line["bottleneck"] if line else None,
            "bottleneck_cycle_min": line["bottleneck_cycle_min"] if line else None,
            "output_per_hour": line["per_hour"] if line else None,
            "output_per_shift": line["per_shift"] if line else None,
            "forecast_per_shift": line["forecast_per_shift"] if line else None,
            "short": line["short"] if line else None,
            "gap_per_shift": line["gap_per_shift"] if line else None,
            "machines": [{"machine_tool": m["machine_tool"], "op_ids": m["op_ids"], "piece_min": m["piece_min"],
                          "needed": m["needed"], "whole": m["whole"]} for m in answer["machines"]],
        },
    }


def _schema_problems(data: Any) -> list[dict[str, Any]]:
    validator = Draft202012Validator(json.loads(SCHEMA_PATH.read_text(encoding="utf-8")))
    problems = []
    for error in sorted(validator.iter_errors(data), key=lambda e: [str(p) for p in e.absolute_path]):
        path = "".join(f"[{p}]" if isinstance(p, int) else f".{p}" for p in error.absolute_path).lstrip(".")
        # jsonschema's own message can quote a whole value, so only its kind of check is named.
        problems.append({"field": (path or "file")[:120], "reason": "schema", "check": error.validator})
    return problems[:50]


def read(text: str, expected: tuple[str, int] | None, file_text: Any, not_found: type[Exception],
         created_at: str) -> dict[str, Any]:
    """A balance file read back: checked, then the inputs that restore it, and whether its figures are the ones worked
    out now. `expected` is the sequence the page has open, when it names one."""
    data = parse_json(text)
    if not isinstance(data, dict):
        raise BalanceFileRefused([{"field": "file", "reason": "not_an_object"}])
    problems: list[dict[str, Any]] = []
    if data.get("format") != FORMAT:
        problems.append({"field": "format", "reason": "not_a_balance_file",
                         "value": data["format"][:64] if isinstance(data.get("format"), str) else None})
    version = data.get("format_version")
    if isinstance(version, bool) or not isinstance(version, int):
        problems.append({"field": "format_version", "reason": "not_supported"})
    elif version > FORMAT_VERSION:
        problems.append({"field": "format_version", "reason": "newer", "value": version})
    elif version != FORMAT_VERSION:
        problems.append({"field": "format_version", "reason": "not_supported", "value": version})
    problems += [{"field": path, "reason": "rate_or_cost"} for path in money_keys(data)]
    if problems:
        raise BalanceFileRefused(problems[:50])
    problems = _schema_problems(data)
    if problems:
        raise BalanceFileRefused(problems)

    sequence = data["sequence"]
    try:
        file_text(sequence["key"], sequence["version"])
    except not_found:
        problems.append({"field": "sequence", "reason": "sequence_not_loaded", "key": sequence["key"][:64],
                         "version": sequence["version"]})
    if expected is not None and (sequence["key"], sequence["version"]) != expected:
        problems.append({"field": "sequence", "reason": "other_sequence", "key": sequence["key"][:64],
                         "version": sequence["version"], "open_key": expected[0][:64], "open_version": expected[1]})
    if problems:
        raise BalanceFileRefused(problems)

    restore = {
        "sequence": {"key": sequence["key"], "version": sequence["version"]},
        "scenario": data["scenario"],
        "stations": [[step["op_id"] for step in station["steps"]] for station in data["stations"]],
        "skill": {"grades": data["grades"],
                  "operators": [{"name": op["name"], "rate_pct": op["performance_pct"], "station": op["station"],
                                 "grades": op["grades"]} for op in data["operators"]]},
    }
    again = export(restore, file_text, created_at)
    differences = [part for part in COMPARED if again[part] != data[part]]
    return {**restore, "product_name": again["sequence"]["product_name"], "figures_match": not differences,
            "differences": differences}
