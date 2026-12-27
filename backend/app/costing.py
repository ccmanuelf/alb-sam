"""The quote cost view: cost per piece from post-balance minutes and the rate card (SPEC S7, D5, AC7).

The rate card is a cost per hour for each skill level (SPEC D5). The skill levels are the ones a balance's minutes are
worked at (SPEC D6, app/staffing.py): each grade of the grade list by its name (A, B, C, or what the page renames them
to), and "no grade", a step an operator works at its own performance rate (level None). The card names its currency
as free text the user types, empty until typed; no symbol or currency is assumed. It is kept per install, append-only:
saving a changed card keeps the next version, and no version is ever edited or removed (app/storage.py).

Post-balance minutes are the minutes the line's people are paid for per piece once the stations are balanced, waiting
included: every person on the line stays the whole hour, and the line makes its slowest station's output an hour
(app/capacity.py, slowest), so each person costs the line's cycle per piece.

    line cycle, min                    = (60) ÷ (line output per hour)
    post-balance minutes per piece     = (people on the line) × (line cycle)

A station's people are its operators × the largest crew among its steps (app/staffing.py, station_people), so each
operator stands for (largest crew) people. Those people's minutes are split over the operator's steps by the share of
the operator's time each step takes, and each step's share goes to the level the operator works it at (its grade, or
no grade):

    minutes at a level, one operator   = ((people per operator) × (line cycle))
                                         × ((the operator's minutes on steps at that level) ÷ (the operator's time))
    minutes at a level per piece       = the sum of those over every operator
    cost per piece at a level          = ((minutes at the level) × (rate per hour for the level)) ÷ (60)
    cost per piece                     = the sum over the levels
    cost for the volume                = (cost per piece) × (volume, pieces)

An operator whose steps take no time at all puts its people's minutes at no grade. The levels' minutes add up to the
post-balance minutes. The volume is the scenario's demand, the pieces the balance is planned for. No planned
efficiency is applied: the cost rests on post-balance minutes, as SPEC S7 says.

Every value is worked exactly, as fractions. Minutes are shown by staffing.figure (in full when the decimal ends, else
rounded half up to 2 places); money, a rate or a cost, is always shown rounded half up to 2 places from its exact
value (money), and the cost per piece also goes out exact (exact_figure), the value the cost for the volume is worked
from, so each shown cost is rounded once, from its own exact value. A level the balance works minutes at that the card gives no rate for is named, and no cost is given.
Nothing here is kept: the card is read from storage, the balance worked again from what the page sends.

Rates are seen and edited only by PowerUser and Admin: app/main.py, may_see_rates, is the one check, and every route
that returns or accepts a rate or a cost goes through it.
"""

import math
from fractions import Fraction
from typing import Any

from app.allowances import exact
from app.allowances import text as exact_text
from app.capacity import slowest
from app.staffing import NAME_LENGTH, figure
from app.takt import LARGEST

# The longest currency text and the most rows a card may hold: guards on the request's size, not rules of costing.
CURRENCY_LENGTH = 40
MOST_RATES = 100
# The public demo's rate card (SPEC S7, D1): placeholder rates, made up to show the view, not real figures. Loaded
# only in demo mode (app/main.py, DEMO_ENV); a real install starts with no card.
PLACEHOLDER_RATES = [{"level": None, "per_hour": "10"}, {"level": "A", "per_hour": "12"},
                     {"level": "B", "per_hour": "9"}, {"level": "C", "per_hour": "7"}]


class RateCardRefused(ValueError):
    """The rate card was refused. Each item names the row (from 1), its level, the input and why."""

    def __init__(self, problems: list[dict[str, Any]]):
        super().__init__("; ".join(f"{p['input']} {p.get('index') or ''}: {p['reason']}" for p in problems))
        self.problems = problems


def money(value: Fraction) -> str:
    """A rate or a cost as the page shows it: rounded half up to 2 places from its exact value, both places written.
    Every rate and cost here is 0 or more."""
    whole, part = divmod(math.floor(value * 100 + Fraction(1, 2)), 100)
    return f"{whole}.{part:02d}"


def exact_figure(value: Fraction) -> str:
    """An exact value as text: its decimal in full when it ends, else the fraction ("7/75"), so the math view can show
    the cost per piece the cost for the volume is worked from."""
    denominator = value.denominator
    for factor in (2, 5):
        while denominator % factor == 0:
            denominator //= factor
    return figure(value) if denominator == 1 else f"{value.numerator}/{value.denominator}"


def read_card(raw: Any) -> dict[str, Any]:
    """A rate card as the page sends it, checked: the version it was edited from (base_version: a saved version, or
    None for no card yet; app/storage.py refuses a save based on one that is no longer the newest), its currency (free
    text, may be empty) and its rates, each a level (a name, or None for no grade) and a cost per hour of 0 or more.
    Every problem is named; nothing is kept until all pass."""
    if not isinstance(raw, dict) or not isinstance(raw.get("rates"), list) or len(raw["rates"]) > MOST_RATES:
        raise RateCardRefused([{"input": "card", "index": None, "level": None, "reason": "malformed"}])
    base = raw.get("base_version", False)
    if base is not None and (isinstance(base, bool) or not isinstance(base, int) or base < 1):
        raise RateCardRefused([{"input": "card", "index": None, "level": None, "reason": "malformed"}])
    problems: list[dict[str, Any]] = []
    currency = raw.get("currency", "")
    if not isinstance(currency, str):
        problems.append({"input": "currency", "index": None, "level": None, "reason": "not_text"})
        currency = ""
    elif len(currency.strip()) > CURRENCY_LENGTH:
        problems.append({"input": "currency", "index": None, "level": None, "reason": "too_long",
                         "limit": CURRENCY_LENGTH})
    rates: list[dict[str, Any]] = []
    seen: set[str | None] = set()
    for n, item in enumerate(raw["rates"], start=1):
        if not isinstance(item, dict):
            raise RateCardRefused([{"input": "card", "index": n, "level": None, "reason": "malformed"}])
        level = item.get("level")
        if level is not None:
            if not isinstance(level, str) or not level.strip():
                problems.append({"input": "level", "index": n, "level": None, "reason": "blank"})
                level = None
                continue
            level = level.strip()
            if len(level) > NAME_LENGTH:
                problems.append({"input": "level", "index": n, "level": level[:64], "reason": "too_long"})
                continue
        if level in seen:
            problems.append({"input": "level", "index": n, "level": level, "reason": "repeated"})
            continue
        seen.add(level)
        value = item.get("per_hour")
        if value is None:
            problems.append({"input": "per_hour", "index": n, "level": level, "reason": "blank"})
        elif isinstance(value, bool) or not isinstance(value, int | float) or (isinstance(value, float) and not math.isfinite(value)):
            problems.append({"input": "per_hour", "index": n, "level": level, "reason": "not_a_number"})
        elif value < 0:
            problems.append({"input": "per_hour", "index": n, "level": level, "reason": "negative"})
        elif value >= LARGEST:
            problems.append({"input": "per_hour", "index": n, "level": level, "reason": "too_large", "limit": LARGEST})
        else:
            rates.append({"level": level, "per_hour": exact_text(exact(value))})
    if problems:
        raise RateCardRefused(problems[:50])
    return {"base_version": base, "currency": currency.strip(), "rates": rates}


def placeholder_card() -> dict[str, Any]:
    """The public demo's card: placeholder rates, labelled as such wherever they show, with no currency named."""
    return {"version": None, "currency": "", "rates": [dict(rate) for rate in PLACEHOLDER_RATES], "saved_at": None,
            "placeholder": True}


def cost(balance: dict[str, Any], timed: list[dict[str, Any]], card: dict[str, Any] | None) -> dict[str, Any]:
    """The cost view for a balance (app/balance.py, restation_timed: its answer and its stations' exact times), with
    the rate card, or None when none is saved. The card's own fields go out with it."""
    volume = Fraction(exact(balance["takt"]["inputs"]["demand_pieces"]))
    shown_card = None if card is None else {key: card[key] for key in ("version", "currency", "rates", "saved_at",
                                                                         "placeholder")}
    answer: dict[str, Any] = {"card": shown_card, "volume_pieces": figure(volume), "reason": None, "missing": [],
                              "line": None, "operators": [], "levels": [], "cost_per_piece": None,
                              "cost_per_piece_exact": None, "cost_for_volume": None}
    picked = slowest(timed)
    if picked is None or balance["capacity"]["line"] is None:
        # No station has time to work, so the line has no output and no rule gives post-balance minutes.
        answer["reason"] = "no_station_time"
        return answer
    output, cycle, _ = picked
    people = sum(station["people"] for station in timed)
    order = [None] + [grade["name"] for grade in balance["grades"]]
    totals: dict[str | None, Fraction] = {}
    for station in timed:
        each = station["crew"] * cycle
        for name, time, steps in zip(station["operators"], station["times"], station["levels"], strict=True):
            on: dict[str | None, Fraction] = {}
            for grade, minutes in steps:
                on[grade] = on.get(grade, Fraction(0)) + minutes
            if time <= 0:
                on = {None: Fraction(0)}
            parts = []
            for level in sorted(on, key=order.index):
                share = each * on[level] / time if time > 0 else each
                totals[level] = totals.get(level, Fraction(0)) + share
                parts.append({"level": level, "level_min": figure(on[level]), "min": figure(share)})
            answer["operators"].append({"station": station["number"], "name": name, "people": station["crew"],
                                        "time_min": figure(time), "levels": parts})
    answer["line"] = {"per_hour": figure(output), "cycle_min": figure(cycle), "people": people,
                      "post_balance_min": figure(people * cycle)}
    rates = {} if card is None else {rate["level"]: Fraction(rate["per_hour"]) for rate in card["rates"]}
    levels = [level for level in order if level in totals]
    answer["missing"] = [level for level in levels if level not in rates and totals[level] > 0]
    if card is None:
        answer["reason"] = "no_rate_card"
    elif answer["missing"]:
        answer["reason"] = "missing_rates"
    total = Fraction(0)
    for level in levels:
        rate = rates.get(level)
        part = totals[level] * rate / 60 if rate is not None else None
        if part is not None:
            total += part
        answer["levels"].append({"level": level, "min": figure(totals[level]),
                                 "per_hour": money(rate) if rate is not None else None,
                                 "cost_per_piece": money(part) if part is not None else None})
    if answer["reason"] is None:
        answer["cost_per_piece"] = money(total)
        answer["cost_per_piece_exact"] = exact_figure(total)
        answer["cost_for_volume"] = money(total * volume)
    return answer
