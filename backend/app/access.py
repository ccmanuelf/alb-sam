"""Who may call each route: the one permission table (SPEC S7, D5, AC7).

Follows the Sequence builder's backend/app/access.py (main 621b14c): the same four roles, the same functions and the
same refusals; what differs is the table itself, ALB-SAM's routes, and the actions the page offers.

The four account roles every app of the family shares, least first: a Reader opens and reviews, a Creator also makes and
edits, a PowerUser also changes the values others use, an Admin also manages accounts and turns team mode on or off.
Each route maps to the least role that may call it; a higher role may call it too. "public" routes are the ones a page
needs before anyone signs in. In solo mode the one user is Admin; in team mode the role comes from the signed-in
account (app/accounts.py).

In ALB-SAM a Reader opens the loaded sequences and reviews the front door's answer, with its balance, people,
capacity and chart, and its exports, which carry no rate for a Reader, and compares a balance with a calculator's
capacity answer, which keeps nothing. A Creator also loads sequences (a file, or the
two samples), sets a scenario on the engineer screens, has its stations proposed, moves steps by hand and loads a
balance file back: everything the engineer screens work out from the Creator's own inputs. Nothing a Reader or a
Creator does is kept but a loaded sequence. A PowerUser also sees and edits the rate card and the cost view, the values
others' quotes rest on (SPEC S7, D5: rates and costs only PowerUser and Admin). An Admin also manages the accounts and
team mode.

Supervisor, planner-scheduler, line leader and operations manager are positions, not roles; each scenario's default
owner sets scenarios and edits balances, so each is at least a Creator. The engineer is an optional position too, with
no switch and no permission here, so every floor path completes without it (SPEC AC10).
"""

from typing import Any

ROLES = ("reader", "creator", "poweruser", "admin")
RANK = {role: n for n, role in enumerate(ROLES)}
PUBLIC = "public"
# How a role is named in a message, as the page names it.
NAMES = {"reader": "Reader", "creator": "Creator", "poweruser": "PowerUser", "admin": "Admin"}

PERMISSIONS: dict[tuple[str, str], str] = {
    # Before anyone signs in: the page's health check, who is using it, signing in and out.
    ("GET", "/api/health"): PUBLIC,
    ("GET", "/api/session"): PUBLIC,
    ("POST", "/api/session"): PUBLIC,
    ("DELETE", "/api/session"): PUBLIC,
    # A Reader opens and reviews: the loaded sequences, the front door's answer and its exports, the balance file
    # included. The exports carry the cost lines only for a session that may see rates (may_see_rates, below).
    ("GET", "/api/sequences"): "reader",
    ("GET", "/api/sequences/{key}/{version}"): "reader",
    ("POST", "/api/front-door"): "reader",
    ("GET", "/api/front-door/export/{kind}"): "reader",
    ("POST", "/api/balance/file"): "reader",
    # A calculator's hand-off file beside a balance the session sees (the front door's, or its own): nothing is kept.
    ("POST", "/api/handoff/compare"): "reader",
    # A Creator also loads sequences, sets scenarios and edits balances by hand, and loads a balance file back.
    ("POST", "/api/sequences"): "creator",
    ("POST", "/api/samples"): "creator",
    ("POST", "/api/takt"): "creator",
    ("POST", "/api/balance"): "creator",
    ("POST", "/api/balance/stations"): "creator",
    ("POST", "/api/balance/file/read"): "creator",
    # A PowerUser also sees and edits rates and costs (SPEC S7, D5).
    ("GET", "/api/rate-card"): "poweruser",
    ("POST", "/api/rate-card"): "poweruser",
    ("POST", "/api/cost"): "poweruser",
    # An Admin also manages accounts and turns team mode on or off.
    ("GET", "/api/accounts"): "admin",
    ("POST", "/api/accounts"): "admin",
    ("PUT", "/api/accounts/{account_id}"): "admin",
    ("PUT", "/api/accounts/{account_id}/password"): "admin",
    ("PUT", "/api/team"): "admin",
}

# What the page may offer, each by the route it calls: the page hides a control its session may not use, and the
# backend refuses the call anyway (the table above is the guard). "see_rates" is also the one check for the cost lines
# of the front door's exports (may_see_rates).
ACTIONS: dict[str, tuple[str, str]] = {
    "load_sequences": ("POST", "/api/sequences"),
    "load_samples": ("POST", "/api/samples"),
    "set_scenario": ("POST", "/api/takt"),
    "edit_balance": ("POST", "/api/balance/stations"),
    "see_rates": ("GET", "/api/rate-card"),
    "edit_rates": ("POST", "/api/rate-card"),
    "manage_accounts": ("PUT", "/api/team"),
}


# What the public demo refuses to everyone, before the table above is read (SPEC D1): it stays in solo mode, with no
# accounts and no sign-in, since every visitor works on a private copy that is not kept (app/demo.py).
DEMO_SOLO = "the public demo stays in solo mode"
DEMO_NO_ACCOUNTS = "the public demo has no accounts and no sign-in: run the app on your own machine for team mode"
DEMO_REFUSED: dict[tuple[str, str], str] = {
    ("POST", "/api/session"): DEMO_NO_ACCOUNTS,
    ("DELETE", "/api/session"): DEMO_NO_ACCOUNTS,
    ("PUT", "/api/team"): DEMO_SOLO,
    ("GET", "/api/accounts"): DEMO_NO_ACCOUNTS,
    ("POST", "/api/accounts"): DEMO_NO_ACCOUNTS,
    ("PUT", "/api/accounts/{account_id}"): DEMO_NO_ACCOUNTS,
    ("PUT", "/api/accounts/{account_id}/password"): DEMO_NO_ACCOUNTS,
}


def least_role(method: str, path: str) -> str | None:
    """The least role that may call a route, by its method and path template; None for a route the table does not
    name, which no one may call (and which stops the app at its start, app/main.py)."""
    return PERMISSIONS.get((method, path))


def allows(session: dict[str, Any] | None, method: str, path: str) -> bool:
    """Whether a session may call a route. A session is None in team mode before anyone signs in."""
    need = least_role(method, path)
    if need is None:
        return False
    if need == PUBLIC:
        return True
    return session is not None and RANK[session["role"]] >= RANK[need]


def may(session: dict[str, Any] | None) -> dict[str, bool]:
    """Each action the page offers, and whether this session may take it."""
    return {action: allows(session, *route) for action, route in ACTIONS.items()}


def may_see_rates(session: dict[str, Any] | None) -> bool:
    """Whether a session may see or edit rates and costs: the table's entry for the rate card (SPEC S7, D5, AC7). The
    rate card and cost routes are guarded by their own entries; the front door's exports, which a Reader may download,
    carry the cost lines only when this holds."""
    return allows(session, *ACTIONS["see_rates"])


def refusal(session: dict[str, Any] | None, method: str, path: str, demo: bool = False) -> tuple[int, str] | None:
    """Why a session may not call a route, as a status and a message, or None when it may. In the public demo, the
    routes DEMO_REFUSED names are refused to everyone."""
    if demo and (method, path) in DEMO_REFUSED:
        return 403, DEMO_REFUSED[(method, path)]
    if allows(session, method, path):
        return None
    least = least_role(method, path)
    if least is None:
        return 403, f"{method} {path} has no entry in the permission table"
    if session is None:
        return 401, "sign in first: this install is in team mode"
    need = ROLES[RANK[least]:]
    who = " or ".join(("an " if role == "admin" else "a ") + NAMES[role] for role in need)
    return 403, f"only {who} may do this; this session is a {NAMES[session['role']]}"


def missing(routes: list[tuple[str, str]]) -> list[str]:
    """The routes the table does not name, and the entries it, or the demo's refusals, hold for no route."""
    named = set(PERMISSIONS)
    found = set(routes)
    demo_only = [f"{method} {path}: refused by the public demo, but no such route"
                 for method, path in sorted(set(DEMO_REFUSED) - found)]
    return (demo_only
            + [f"{method} {path}: no entry in the permission table (app/access.py)" for method, path in sorted(found - named)]
            + [f"{method} {path}: in the permission table, but no such route" for method, path in sorted(named - found)])
