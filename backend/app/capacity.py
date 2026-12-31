"""Capacity in output units, and balance measures, from the balance on the page (SPEC S1, S2, S9, Expectations).

Capacity is plain and deterministic, in pieces, with hours as working detail, and comes from the slowest station,
never the average (SPEC, Expectations). A station's output and people follow the crew and parallel-operator rules of
app/staffing.py (station_output, station_people), the app's rules, decided with the owner on 2026-12-27: a crew does
its step together, so it does not shorten the station's time, and parallel operators each make whole pieces.

    station output per hour, pieces = sum over its operators of ((60) ÷ (station time for that operator, min))
    station cycle, min              = (60) ÷ (station output per hour)
    line output per hour            = the smallest station output per hour: the bottleneck station's
    line output per shift           = (line output per hour) × ((available time, min) ÷ (60))

Two operators at a station of 0.823 min make 2 × 60 ÷ 0.823 = 145.81 pieces an hour. The output of operators who
each make whole pieces is Islam et al.'s target, manpower × hours × 60 × efficiency ÷ SMV, European Scientific
Journal 15(33), 2019, p. 150, https://core.ac.uk/download/493002794.pdf, at 1 hour and 100% (retrieved 2026-12-10).
The bottleneck is the station with the longest cycle (ILO Cairo Office, Lean Manufacturing Techniques For Ready Made
Garments Industry, 2017, pp. 44-45,
https://www.ilo.org/sites/default/files/wcmsp5/groups/public/%40africa/%40ro-abidjan/%40sro-cairo/documents/publication/wcms_621950.pdf,
retrieved 2026-12-10), which is the lowest output. On a tie, the first station.

    labour content per piece, min = sum over the balanced steps of ((allowed minutes) × (crew))
    theoretical output per hour   = ((60) × (operators)) ÷ (labour content per piece)
    balance efficiency, %         = ((line output per hour) ÷ (theoretical output per hour)) × (100)
    forecast per hour             = (line output per hour) × (planned efficiency, as a decimal)
    pieces per operator per hour  = (line output per hour) ÷ (operators)

Operators are the line's people (the sum over stations). Labour content counts each of a crew's people on its step
(labour_content in app/staffing.py, the app's rule of 2026-12-27; a step per bundle counts its share per piece,
app/balance.py); it is the allowed minutes per piece when every crew is 1. The theoretical output is Islam et al.'s operators
term (p. 150, above): every operator busy all the time. With one operator per station and every crew 1, at 100%, the
balance efficiency is Σ station times ÷ (stations × longest station), Han and Park (2025), APEM 20(2), p. 250 (Table 2
notes), https://www.apem-journal.org/Archives/2025/APEM20-2_239-253.pdf (retrieved 2026-12-10). The forecast applies
the planned efficiency to the slowest station's output, as the ILO target, (hours × 60 ÷ SMV) × line efficiency,
applies line efficiency (ILO Factory Improvement Toolset, "Line balancing: Sewing room operations", 2019, p. 7,
https://asiagarmenthub.net/resources/2021/sl8-line-balancing-sewing-room-operations-pdfen.pdf, retrieved
2026-12-10), never to the theoretical output. Per shift, each hourly figure × (available time ÷ 60).

Against the scenario's demand: demand per hour = ((demand) × (60)) ÷ (available time); the line falls short when the
forecast per shift is below the demand, and the gap is demand less forecast, per hour and per shift; covers, % =
((forecast per shift) ÷ (demand)) × (100). For one operator per station this is the target-line test said in pieces
(a station within takt × efficiency makes the demand at that efficiency), exactly: the available time and planned
efficiency here are takt.py's exact values (exact_value), and the stations are flagged against its exact target, so
the two tests agree; the rounded figures are for display only.

An actual result (optional): pieces made, minutes worked (every operator's attended minutes, all together) and
off-standard minutes as a list that is summed.

    earned minutes          = (pieces made) × (labour content per piece)
    on-standard efficiency  = ((earned) ÷ ((minutes worked) − (off-standard minutes))) × (100)
    global efficiency       = ((earned) ÷ (minutes worked)) × (100)
    efficiency over the scenario's available time
                            = ((earned) ÷ (((operators) × (hours)) × (60))) × (100), hours = available time ÷ 60

Earned minutes are output × SMV, the SMV here being the labour content, so a crew's step earns each of its people's
minutes; the operators form is Islam et al. (2019), p. 151 (above): 1380 × 5.5 ÷ (23 × 10 × 60) = 55%. Global
efficiency is "Standard Minutes earned / actual Minutes attended", and on-standard efficiency is the glossary's
"operative performance", "SM earned on standard / minutes spent on standard": e-PG Pathshala (INFLIBNET), Apparel
Production Management, Quadrant 4 glossary,
https://vidyamitra.inflibnet.ac.in/data-server/eacharya-documents/56b0853a8ae36ca7bfe81449_INFIEP_79/29/LM/79-29-LM-V1-S1__references.pdf
(retrieved 2026-12-10); here every minute worked that is not off standard counts as on standard.

The line target for a number of people (the front door, SPEC S1, and its known answer): Islam et al.'s target,
manpower × hours × 60 × efficiency ÷ SMV (p. 150, above), with the labour content per piece as the SMV:

    line target per hour at 100%  = ((60) × (people)) ÷ (labour content per piece)   (theoretical, above)
    line target per shift at 100% = (line target per hour at 100%) × ((available time, min) ÷ (60))
    line target per shift         = (line target per shift at 100%) × (planned efficiency, as a decimal)

12 people over 480 min at 85% on the basic t-shirt sample's 6.840 SAM: 12 × 8 × 60 × 0.85 ÷ 6.840 = 715.8 pieces,
842.1 at 100% (SPEC, known answers). It counts every person busy all the time, so it is a target, not the output:
the output and the forecast still come from the slowest station. The line falls short of its target when the target
per shift is below the demand, by demand less target.

Every figure is worked as fractions and shown by staffing.figure: in full when its decimal ends, otherwise rounded
half up to 2 places. A percentage is shown as the page shows planned efficiency, at most 2 decimals, rounded half up
(pct). Only the text is rounded. Nothing here is kept.
"""

import math
from fractions import Fraction
from typing import Any

from app.allowances import exact
from app.staffing import figure, station_output
from app.takt import LARGEST, exact_value

# How many off-standard items a request may hold: a guard on the request's size, not a rule of work measurement.
MOST_ITEMS = 200


class ActualRefused(ValueError):
    """The actual result was refused. Each item names the input (and the off-standard item, from 1) and why."""

    def __init__(self, problems: list[dict[str, Any]]):
        super().__init__("; ".join(f"{p['input']} {p.get('index') or ''}: {p['reason']}" for p in problems))
        self.problems = problems


class ActualMalformed(ValueError):
    """The actual part is not one the page could have sent: each item says what is wrong, in plain English."""

    def __init__(self, errors: list[str]):
        super().__init__("; ".join(errors))
        self.errors = errors


def pct(value: Fraction) -> str:
    """A percentage as the page already shows planned efficiency (lib/takt.ts, percent): at most 2 decimals, trailing
    zeros dropped, rounded half up as takt.py rounds (ROUND_HALF_UP). Every percentage here is 0 or more."""
    whole, part = divmod(math.floor(value * 100 + Fraction(1, 2)), 100)
    return f"{whole}.{part:02d}".rstrip("0").rstrip(".")


def _value(raw: Any) -> tuple[Fraction | None, str | None]:
    if raw is None:
        return None, "blank"
    if isinstance(raw, bool) or not isinstance(raw, int | float) or (isinstance(raw, float) and not math.isfinite(raw)):
        return None, "not_a_number"
    if raw < 0:
        return None, "negative"
    if raw >= LARGEST:
        return None, "too_large"
    return Fraction(exact(raw)), None


def read_actual(raw: Any) -> dict[str, Any] | None:
    """The request's actual result, checked, or None when it has none. Every problem is named; nothing is worked out
    until all pass."""
    if raw is None:
        return None
    if not isinstance(raw, dict):
        raise ActualMalformed(["actual: must be an object with pieces_made, minutes_worked and off_standard_min"])
    items = raw.get("off_standard_min", [])
    if not isinstance(items, list) or len(items) > MOST_ITEMS:
        raise ActualMalformed([f"actual: off_standard_min must be a list of at most {MOST_ITEMS} numbers"])
    problems: list[dict[str, Any]] = []
    values: dict[str, Fraction] = {}
    for name in ("pieces_made", "minutes_worked"):
        value, why = _value(raw.get(name))
        if why is None and name == "minutes_worked" and value == 0:
            why = "not_positive"
        if why:
            problems.append({"input": name, "index": None, "reason": why, **({"limit": LARGEST} if why == "too_large" else {})})
        else:
            values[name] = value
    off: list[Fraction] = []
    for n, item in enumerate(items, start=1):
        value, why = _value(item)
        if why:
            problems.append({"input": "off_standard_min", "index": n, "reason": why,
                             **({"limit": LARGEST} if why == "too_large" else {})})
        else:
            off.append(value)
    total = sum(off, Fraction(0))
    if len(off) == len(items) and "minutes_worked" in values and total >= values["minutes_worked"]:
        # On-standard minutes would be 0 or less: refused before the division, naming both totals.
        problems.append({"input": "off_standard_min", "index": None, "reason": "not_below_worked",
                         "total": figure(total), "worked": figure(values["minutes_worked"])})
    if problems:
        raise ActualRefused(problems[:50])
    return {"pieces": values["pieces_made"], "worked": values["minutes_worked"], "off": off, "off_total": total}


def theoretical(people: int, labour: Fraction) -> Fraction:
    """Output per hour with every person busy all the time: ((60) × (people)) ÷ (labour content per piece). The one
    place it is worked out: the balance measures and the line target both use it. `labour` is above 0."""
    return Fraction(60) * people / labour


def line_target(people: int, labour: Fraction, scenario: dict[str, Any]) -> dict[str, Any] | None:
    """The line target of `people` for the scenario, per shift, at 100% and at planned efficiency, against the demand;
    None when the labour content is 0, so no target rule applies."""
    if labour <= 0:
        return None
    available = exact_value(scenario, "available_min")
    efficiency = exact_value(scenario, "efficiency")
    demand = Fraction(exact(scenario["inputs"]["demand_pieces"]))
    per_hour = theoretical(people, labour)
    at_100 = per_hour * available / 60
    target = at_100 * efficiency
    short = target < demand
    return {
        "people": people,
        "per_hour_100": figure(per_hour),
        "per_shift_100": figure(at_100),
        "per_shift": figure(target),
        "demand_per_shift": figure(demand),
        "short": short,
        "gap_per_shift": figure(demand - target) if short else "0",
    }


def slowest(stations: list[dict[str, Any]]) -> tuple[Fraction, Fraction, dict[str, Any]] | None:
    """The line's output per hour, its cycle (60 ÷ that output) and its bottleneck station: the station with the lowest
    output, the first on a tie. None when no station has time to work. The one place the line's output is picked: the
    capacity figures and the cost view (app/costing.py) both use it."""
    outputs = []
    for station in stations:
        output = station_output(station["times"])
        if output is not None:
            outputs.append((output, Fraction(60) / output, station))
    return min(outputs, key=lambda item: item[0]) if outputs else None


def forecast_per_hour(stations: list[dict[str, Any]], scenario: dict[str, Any]) -> Fraction | None:
    """The forecast per hour, exact: (the slowest station's output per hour) × (planned efficiency, as a decimal); None
    when no station has time to work. The one place the line's forecast is worked out: the line's capacity figures and the
    comparison with a calculator's capacity answer (app/handoff.py) both use it (each station's own row works its
    forecast inline)."""
    picked = slowest(stations)
    return None if picked is None else picked[0] * exact_value(scenario, "efficiency")


def capacity(stations: list[dict[str, Any]], labour: Fraction, scenario: dict[str, Any],
             actual: dict[str, Any] | None) -> dict[str, Any]:
    """Output from the slowest station, the balance measures and, when given, the actual result's efficiencies.
    `stations` holds each station's number, operators' names, people and exact time for each operator; `labour` is
    the labour content per piece."""
    available = exact_value(scenario, "available_min")
    efficiency = exact_value(scenario, "efficiency")
    demand = Fraction(exact(scenario["inputs"]["demand_pieces"]))
    hours = available / 60
    operators = sum(station["people"] for station in stations)

    rows = []
    for station in stations:
        # A station with no time to work (every step 0 allowed minutes) sets no limit on output.
        output = station_output(station["times"])
        cycle = Fraction(60) / output if output is not None else Fraction(0)
        rows.append({
            "number": station["number"],
            "operators": [{"name": name, "operator_min": figure(time)}
                          for name, time in zip(station["operators"], station["times"], strict=True)],
            "people": station["people"],
            "cycle_min": figure(cycle),
            "per_hour": figure(output) if output is not None else None,
            "forecast_per_hour": figure(output * efficiency) if output is not None else None,
            "forecast_per_shift": figure(output * efficiency * hours) if output is not None else None,
        })
    inputs = {"available_min": figure(available), "hours": figure(hours), "efficiency": figure(efficiency),
              "demand_pieces": figure(demand), "operators": operators, "labour_min": figure(labour)}
    picked = slowest(stations)
    if picked is None or labour <= 0:
        # No station has time to work, so no output rule applies.
        return {"stations": rows, "line": None, "reason": "no_station_time", "inputs": inputs,
                "actual": _actual(actual, labour, operators, available)}

    output, cycle, bottleneck = picked
    theoretical_hour = theoretical(operators, labour)
    forecast = forecast_per_hour(stations, scenario)
    demand_hour = demand * 60 / available
    short = forecast * hours < demand
    line = {
        "bottleneck": bottleneck["number"],
        "bottleneck_operators": bottleneck["operators"],
        "bottleneck_cycle_min": figure(cycle),
        "bottleneck_people": bottleneck["people"],
        "per_hour": figure(output),
        "per_shift": figure(output * hours),
        "theoretical_per_hour": figure(theoretical_hour),
        "balance_efficiency_pct": pct(output / theoretical_hour * 100),
        "forecast_per_hour": figure(forecast),
        "forecast_per_shift": figure(forecast * hours),
        "per_operator_per_hour": figure(output / operators),
        "per_operator_per_shift": figure(output * hours / operators),
        "demand_per_hour": figure(demand_hour),
        "demand_per_shift": figure(demand),
        "covers_pct": pct(forecast * hours / demand * 100),
        "short": short,
        "gap_per_hour": figure(demand_hour - forecast) if short else "0",
        "gap_per_shift": figure(demand - forecast * hours) if short else "0",
    }
    return {"stations": rows, "line": line, "reason": None, "inputs": inputs,
            "actual": _actual(actual, labour, operators, available)}


def _actual(actual: dict[str, Any] | None, labour: Fraction, operators: int, available: Fraction) -> dict[str, Any] | None:
    if actual is None:
        return None
    earned = actual["pieces"] * labour
    on_standard = actual["worked"] - actual["off_total"]
    attended = operators * (available / 60) * 60
    return {
        "pieces_made": figure(actual["pieces"]),
        "minutes_worked": figure(actual["worked"]),
        "off_standard_items": [figure(item) for item in actual["off"]],
        "off_standard_min": figure(actual["off_total"]),
        "earned_min": figure(earned),
        "on_standard_min": figure(on_standard),
        "on_standard_pct": pct(earned / on_standard * 100),
        "global_pct": pct(earned / actual["worked"] * 100),
        # Over the scenario's available time with the line's people; none when the line has no people.
        "scenario_pct": pct(earned / attended * 100) if attended > 0 else None,
    }
