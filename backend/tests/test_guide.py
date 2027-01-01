"""The User Guide's worked examples, read from the guide's own text in both languages and run through the app.

The guide lives in frontend/src/locales/{en,es}.json under "guide". Each worked example states its inputs ("given")
and its result in words; this test reads both from that text, sends the inputs through the same route the page uses,
and compares what the app answers with what the guide says. Changing the guide's figures or the code alone fails it
(CLAUDE.md › User Guide).
"""

import http.client
import json
import re
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from app import balance_file
from app.storage import NotFound
from tests.test_cost import serve

REPO = Path(__file__).resolve().parents[2]
LOCALES = REPO / "frontend" / "src" / "locales"
LANGUAGES = ("en", "es")

# The words each guide uses for the takt inputs and results, as its examples write them.
INPUT_WORDS = {
    "en": {"shift": "shift_min", "breaks": "breaks_min", "planned downtime": "downtime_min",
           "demand": "demand_pieces", "planned efficiency": "efficiency_pct"},
    "es": {"turno": "shift_min", "descansos": "breaks_min", "paro planeado": "downtime_min",
           "demanda": "demand_pieces", "eficiencia planeada": "efficiency_pct"},
}
UNITS = {"shift_min": "min", "breaks_min": "min", "downtime_min": "min", "efficiency_pct": "%",
         "demand_pieces": {"en": "pieces", "es": "piezas"}}
RESULT_WORDS = {
    "en": {"available time": "available_min", "takt": "takt_min", "target cycle": "target_cycle_min", "pitch": "pitch_min"},
    "es": {"tiempo disponible": "available_min", "takt": "takt_min", "ciclo objetivo": "target_cycle_min", "pitch": "pitch_min"},
}
# How each guide says a scenario is refused before any division.
REFUSED = {"en": "refused before any division", "es": "se rechaza antes de cualquier división"}
NUMBER = r"-?\d+(?:[.,]\d+)?"


def guide(language: str) -> dict[str, Any]:
    return json.loads((LOCALES / f"{language}.json").read_text(encoding="utf-8"))["guide"]


def number(text: str, language: str) -> float:
    # The Spanish guide writes decimals with a comma, as the page shows them in Spanish.
    return float(text.replace(",", ".") if language == "es" else text)


def parse_given(text: str, language: str) -> dict[str, float]:
    """"Shift 480 min, breaks 40 min, ..." as the five inputs; every part must be one known input, each once."""
    inputs: dict[str, float] = {}
    for part in text.split(", "):
        match = re.fullmatch(rf"(?P<word>[^\d]+?) (?P<value>{NUMBER}) ?(?P<unit>min|%|pieces|piezas)", part.strip())
        assert match, f"{language}: cannot read the input {part!r} in {text!r}"
        name = INPUT_WORDS[language].get(match["word"].lower())
        assert name, f"{language}: {match['word']!r} is not an input the takt screen has"
        unit = UNITS[name]
        assert match["unit"] == (unit[language] if isinstance(unit, dict) else unit), f"{language}: unit of {part!r}"
        assert name not in inputs, f"{language}: {name} given twice in {text!r}"
        inputs[name] = number(match["value"], language)
    assert sorted(inputs) == sorted(INPUT_WORDS[language].values()), f"{language}: not every input given in {text!r}"
    return inputs


def parse_result(text: str, language: str) -> dict[str, float]:
    """"available time 440 min; takt 5.18 min (311 s)" as results in minutes; seconds, when given, must agree."""
    results: dict[str, float] = {}
    for part in text.split("; "):
        match = re.fullmatch(rf"(?P<word>[^\d]+?) (?P<value>{NUMBER}) min(?: \((?P<seconds>{NUMBER}) s\))?", part)
        assert match, f"{language}: cannot read the result {part!r} in {text!r}"
        name = RESULT_WORDS[language].get(match["word"].lower())
        assert name, f"{language}: {match['word']!r} is not a result the takt screen shows"
        value = number(match["value"], language)
        if match["seconds"] is not None:
            assert number(match["seconds"], language) == pytest.approx(value * 60, abs=1e-9), (
                f"{language}: {part!r} gives minutes and seconds that disagree")
        results[name] = value
    return results


def post(server: tuple[str, int], path: str, body: bytes) -> tuple[int, Any]:
    connection = http.client.HTTPConnection(*server, timeout=10)
    try:
        connection.request("POST", path, body=body, headers={"Content-Type": "application/json"})
        response = connection.getresponse()
        return response.status, json.loads(response.read())
    finally:
        connection.close()


def takt_examples() -> list[tuple[str, str, dict[str, str]]]:
    return [(language, name, example) for language in LANGUAGES
            for name, example in guide(language)["sections"]["takt"]["examples"].items()]


def load_examples() -> list[tuple[str, str, dict[str, str]]]:
    return [(language, name, example) for language in LANGUAGES
            for name, example in guide(language)["sections"]["load"]["examples"].items()]


# The sections whose feature works nothing out, so they hold no worked example.
NO_CALCULATION = {"apps", "team", "demo"}


def test_each_language_has_worked_examples_for_each_feature() -> None:
    for language in LANGUAGES:
        sections = guide(language)["sections"]
        assert list(sections) == ["frontDoor", "load", "takt", "stations", "skill", "capacity", "cost", "bundles", "models",
                                 "file", "calculators", "apps", "team", "demo"]
        for key, section in sections.items():
            # Working with the other apps, team mode and roles, and the public demo work nothing out, so they have no
            # calculation to give a worked example of (CLAUDE.md › User Guide: the calculation underneath, wherever one
            # is involved).
            if key in NO_CALCULATION:
                assert section["examples"] == {}, f"{language}: the {key} section has an example with nothing to run"
                continue
            assert section["examples"], f"{language}: the {key} section has no worked example"
            for example in section["examples"].values():
                assert example["source"].strip(), f"{language}: a {key} example names no source"


@pytest.mark.parametrize(("language", "name", "example"), takt_examples(), ids=lambda v: v if isinstance(v, str) else "")
def test_a_takt_example_in_the_guide_is_what_the_app_works_out(
    server: tuple[str, int], language: str, name: str, example: dict[str, str]
) -> None:
    inputs = parse_given(example["given"], language)
    status, body = post(server, "/api/takt", json.dumps(inputs).encode())
    result = example["result"]
    if result.startswith(REFUSED[language]):
        # The refusal names the inputs it is about, in the guide's words; the app must refuse naming exactly those.
        named = {code for word, code in INPUT_WORDS[language].items() if re.search(rf"\b{word}\b", result.lower())}
        assert named, f"{language}: the refusal {result!r} names no input"
        assert status == 422, body
        assert {problem["input"] for problem in body["refused"]} == named
        return
    expected = parse_result(result, language)
    assert expected, f"{language}: {name} states no result"
    assert status == 200, body
    for key, value in expected.items():
        assert body[key] == value, f"{language} {name}: the guide says {key} = {value}, the app gives {body[key]}"


@pytest.mark.parametrize(("language", "name", "example"), load_examples(), ids=lambda v: v if isinstance(v, str) else "")
def test_a_loading_example_in_the_guide_is_what_the_reader_answers(
    server: tuple[str, int], language: str, name: str, example: dict[str, str]
) -> None:
    # The example names one of the shared example files; the guide quotes the reader's refusal for it, word for word.
    found = re.findall(r"format/examples/[\w/.-]+\.json", example["given"])
    assert len(found) == 1, f"{language}: {name} names no single example file"
    status, body = post(server, "/api/sequences", (REPO / found[0]).read_bytes())
    assert status == 422, body
    assert body["errors"] == [example["result"]]


# The stations section: a proposal from a shared example file and a scenario, then hand moves from it. The words each
# guide uses for what it states, and how it writes a move, a made-and-flagged move and a refused one.
STATIONS = {
    "en": {"settings": r"personal and fatigue (?P<pf>{n})%, machine delay (?P<md>{n})%", "target": "target cycle",
           "allowed": "allowed", "weight": "weight", "station": "station",
           "move": r"move (?P<step>\w+) to station (?P<to>\d+)", "flagged": "made and flagged past the target line: ",
           "refused": r"refused: (?P<other>\w+), in station (?P<at>\d+), must follow (?P<step>\w+)"},
    "es": {"settings": r"personal y por fatiga (?P<pf>{n})%, demoras de máquina (?P<md>{n})%", "target": "ciclo objetivo",
           "allowed": "permitidos", "weight": "peso", "station": "estación",
           "move": r"mover (?P<step>\w+) a la estación (?P<to>\d+)",
           "flagged": "se hace y se señala más allá de la línea objetivo: ",
           "refused": r"se rechaza: (?P<other>\w+), en la estación (?P<at>\d+), debe ir después de (?P<step>\w+)"},
}


def stations_examples(language: str) -> dict[str, dict[str, str]]:
    return guide(language)["sections"]["stations"]["examples"]


def figure(text: str, language: str) -> Decimal:
    """Allowed minutes as the exact number written: 0.41 and 0.410 are one number."""
    return Decimal(text.replace(",", ".") if language == "es" else text)


def parse_stations(parts: list[str], language: str) -> list[tuple[int, list[str], Decimal]]:
    """"station 1: S10, S25, 0.41 min" as (number, steps, minutes), for each part that is one."""
    word = STATIONS[language]["station"]
    found = []
    for part in parts:
        match = re.fullmatch(rf"{word} (?P<n>\d+): (?P<steps>(?:\w+, )+)(?P<min>{NUMBER}) min", part)
        if match:
            found.append((int(match["n"]), match["steps"].rstrip(", ").split(", "), figure(match["min"], language)))
    return found


def parse_figures(part: str, word: str, language: str) -> dict[str, Decimal]:
    """"allowed S10 0.23, S20 0.6" as {step: minutes}."""
    assert part.startswith(word + " "), f"{language}: {part!r} does not start with {word!r}"
    pairs = [item.split(" ") for item in part[len(word) + 1:].split(", ")]
    return {step: figure(value, language) for step, value in pairs}


@pytest.fixture(scope="module")
def loaded(server: tuple[str, int]) -> set[str]:
    """Every shared valid example file, loaded once for the whole module: new to its own database, so 201."""
    paths = sorted((REPO / "format" / "examples" / "valid").glob("*.json"))
    for path in paths:
        status, body = post(server, "/api/sequences", path.read_bytes())
        assert status == 201, body
    return {path.relative_to(REPO).as_posix() for path in paths}


def proposed(
        server: tuple[str, int], loaded: set[str], language: str) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    """The first stations example, sent through the app: the request it makes and the app's answer."""
    example = stations_examples(language)["propose"]
    found = re.findall(r"format/examples/[\w/.-]+\.json", example["given"])
    assert len(found) == 1, f"{language}: the proposal names no single example file"
    assert found[0] in loaded, f"{language}: the proposal names {found[0]}, not a shared valid example"
    data = json.loads((REPO / found[0]).read_text(encoding="utf-8"))
    settings = re.search(STATIONS[language]["settings"].format(n=NUMBER), example["given"])
    assert settings, f"{language}: the proposal does not state the file's allowances"
    assert number(settings["pf"], language) == data["settings"]["personal_fatigue_percent"]
    assert number(settings["md"], language) == data["settings"]["machine_delay_percent"]
    request = {"sequence": {"key": data["sequence"]["key"], "version": data["sequence"]["version"]},
               "scenario": parse_given(example["given"].split("; ", 1)[1], language)}
    status, body = post(server, "/api/balance", json.dumps(request).encode())
    assert status == 200, body
    return example, request, body


@pytest.mark.parametrize("language", LANGUAGES)
def test_the_stations_proposal_in_the_guide_is_what_the_app_proposes(
        server: tuple[str, int], loaded: set[str], language: str) -> None:
    example, _, body = proposed(server, loaded, language)
    words = STATIONS[language]
    parts = example["result"].split("; ")
    target = next(p for p in parts if p.startswith(words["target"] + " "))
    assert parse_result(target, language) == {"target_cycle_min": body["takt"]["target_cycle_min"]}
    allowed = parse_figures(next(p for p in parts if p.startswith(words["allowed"] + " ")), words["allowed"], language)
    weight = parse_figures(next(p for p in parts if p.startswith(words["weight"] + " ")), words["weight"], language)
    assert allowed == {s["op_id"]: Decimal(s["allowed_min"]) for s in body["steps"]}
    assert weight == {s["op_id"]: Decimal(s["weight_min"]) for s in body["steps"]}
    assert parse_stations(parts, language) == [(s["number"], s["op_ids"], Decimal(s["allowed_min"]))
                                               for s in body["stations"]]
    # Every part is one of those, so nothing the guide states goes unchecked.
    assert len(parts) == 3 + len(body["stations"])


@pytest.mark.parametrize("language", LANGUAGES)
@pytest.mark.parametrize("name", ["flagged", "refused"])
def test_a_hand_move_in_the_guide_is_what_the_app_answers(
        server: tuple[str, int], loaded: set[str], language: str, name: str) -> None:
    _, request, body = proposed(server, loaded, language)
    example = stations_examples(language)[name]
    words = STATIONS[language]
    wanted = re.search(words["move"], example["given"])
    assert wanted, f"{language}: {name} names no move"
    status, moved = post(server, "/api/balance/stations", json.dumps({
        **request, "stations": [s["op_ids"] for s in body["stations"]],
        "move": {"op_id": wanted["step"], "to": int(wanted["to"])}}).encode())
    result = example["result"]
    if name == "flagged":
        assert result.startswith(words["flagged"]), result
        assert status == 200, moved
        stated = parse_stations(result[len(words["flagged"]):].split("; "), language)
        assert stated, f"{language}: {name} states no station"
        for n, steps, minutes in stated:
            station = moved["stations"][n - 1]
            assert (station["op_ids"], Decimal(station["allowed_min"]), station["over_target"]) == (steps, minutes, True)
            assert any(f["reason"] == "station_past_target" and f["station"] == n for f in moved["flags"])
    else:
        refused = re.fullmatch(words["refused"], result)
        assert refused, f"{language}: cannot read the refusal {result!r}"
        assert status == 422, moved
        assert [(p["op_id"], p["other"], p["other_station"]) for p in moved["move_refused"]] == [
            (refused["step"], refused["other"], int(refused["at"]))]


# The skill, crews and machines section: each example builds the line it states (its allowances 0%, so allowed minutes
# are the basic minutes it gives), sends it through the real routes and compares the app's answer with the guide's.
SKILL = {
    "en": {
        "machines": r"One machine type, (?P<tool>\w+), its steps (?P<allowed>{n}) allowed min and (?P<run>{n}) min run time; (?P<scenario>.+)",
        "machines_result": r"machine time (?P<piece>{n}) min per piece; machines needed (?P<needed>{n}); whole machines (?P<whole>\d+)",
        "grade": r"A step of (?P<allowed>{n}) allowed min, its operator at grade (?P<grade>\w+) \((?P<pct>{n})%\)",
        "rate": r"A station of (?P<allowed>{n}) allowed min, its operator's rate (?P<rate>{n})%",
        "time": r"time for its operator (?P<min>{n}) min",
        "crew": r"A station whose steps need crews of (?P<a>\d+) and (?P<b>\d+)",
        "people": r"(?P<people>\d+) people",
    },
    "es": {
        "machines": r"Un tipo de máquina, (?P<tool>\w+), sus pasos (?P<allowed>{n}) min permitidos y (?P<run>{n}) min de marcha; (?P<scenario>.+)",
        "machines_result": r"tiempo de máquina (?P<piece>{n}) min por pieza; máquinas necesarias (?P<needed>{n}); máquinas enteras (?P<whole>\d+)",
        "grade": r"Un paso de (?P<allowed>{n}) min permitidos, su operario en el grado (?P<grade>\w+) \((?P<pct>{n})%\)",
        "rate": r"Una estación de (?P<allowed>{n}) min permitidos, el ritmo de su operario (?P<rate>{n})%",
        "time": r"tiempo para su operario (?P<min>{n}) min",
        "crew": r"Una estación cuyos pasos necesitan cuadrillas de (?P<a>\d+) y (?P<b>\d+)",
        "people": r"(?P<people>\d+) personas",
    },
}
# A scenario whose target line holds every step of these small examples in one station: takt 10.00 min at 100%.
ROOMY = {"shift_min": 600, "breaks_min": 0, "downtime_min": 0, "demand_pieces": 60, "efficiency_pct": 100}


def skill_example(language: str, name: str) -> tuple[dict[str, str], re.Match[str], str]:
    example = guide(language)["sections"]["skill"]["examples"][name]
    found = re.fullmatch(SKILL[language][name].format(n=NUMBER), example["given"])
    assert found, f"{language}: cannot read the {name} example {example['given']!r}"
    return example, found, example["result"]


def skill_line(server: tuple[str, int], key: str, operations: list[dict[str, Any]]) -> dict[str, Any]:
    template = json.loads(sorted((REPO / "format" / "examples" / "valid").glob("*.json"))[0].read_text(encoding="utf-8"))
    template["sequence"].update({"key": key, "version": 1, "based_on_version": None, "status": "draft"})
    template["settings"].update({"personal_fatigue_percent": 0, "machine_delay_percent": 0})
    template["operations"] = [{"step": 10 * (n + 1), "phase": "assembly", "method": "typed", "time_basis": "per_piece",
                               "source": "entered", "kind": "manual", **op} for n, op in enumerate(operations)]
    template.pop("flags", None)
    status, body = post(server, "/api/sequences", json.dumps(template).encode())
    assert status == 201, body
    return {"key": key, "version": 1}


def as_decimal_text(text: str, language: str) -> str:
    return text.replace(",", ".") if language == "es" else text


for _words in SKILL.values():
    # Sarkar's published example and the worked K-06 check read the same way.
    _words["sarkar"] = _words["machines"]


@pytest.mark.parametrize("language", LANGUAGES)
@pytest.mark.parametrize("name", ["sarkar", "machines"])
def test_a_machines_example_in_the_guide_is_what_the_app_counts(server: tuple[str, int], language: str, name: str) -> None:
    example, given, result = skill_example(language, name)
    ref = skill_line(server, f"guide-{name}-{language}", [{
        "op_id": "M1", "operation": "Machine step", "kind": "machine_held", "predecessors": [],
        "machine_tool": given["tool"], "basic_time_min": number(given["allowed"], language),
        "machine_run_min": number(given["run"], language)}])
    status, body = post(server, "/api/balance", json.dumps({"sequence": ref,
                                                            "scenario": parse_given(given["scenario"], language)}).encode())
    assert status == 200, body
    stated = re.fullmatch(SKILL[language]["machines_result"].format(n=NUMBER), result)
    assert stated, f"{language}: cannot read the machines result {result!r}"
    [machine] = body["machines"]
    assert machine["machine_tool"] == given["tool"]
    assert (machine["piece_min"], machine["needed"], machine["whole"]) == (
        as_decimal_text(stated["piece"], language), as_decimal_text(stated["needed"], language), int(stated["whole"]))


@pytest.mark.parametrize("language", LANGUAGES)
@pytest.mark.parametrize("name", ["grade", "rate"])
def test_a_skill_example_in_the_guide_is_the_time_the_app_gives_the_operator(
        server: tuple[str, int], language: str, name: str) -> None:
    example, given, result = skill_example(language, name)
    ref = skill_line(server, f"guide-{name}-{language}", [{
        "op_id": "S1", "operation": "Step", "predecessors": [], "basic_time_min": number(given["allowed"], language)}])
    if name == "grade":
        operator = {"name": "Operator 1", "rate_pct": 100, "station": 1, "grades": {"S1": given["grade"]}}
    else:
        operator = {"name": "Operator 1", "rate_pct": number(given["rate"], language), "station": 1}
    status, body = post(server, "/api/balance", json.dumps({"sequence": ref, "scenario": ROOMY,
                                                            "skill": {"operators": [operator]}}).encode())
    assert status == 200, body
    if name == "grade":
        # The guide's percent is the built-in list's for that grade.
        assert {g["name"]: g["pct"] for g in body["grades"]}[given["grade"]] == number(given["pct"], language)
    stated = re.fullmatch(SKILL[language]["time"].format(n=NUMBER), result)
    assert stated, f"{language}: cannot read the {name} result {result!r}"
    assert body["stations"][0]["operators"][0]["operator_min"] == as_decimal_text(stated["min"], language)


@pytest.mark.parametrize("language", LANGUAGES)
def test_the_crew_example_in_the_guide_is_the_people_the_app_counts(server: tuple[str, int], language: str) -> None:
    example, given, result = skill_example(language, "crew")
    ref = skill_line(server, f"guide-crew-{language}", [
        {"op_id": "S1", "operation": "Step one", "predecessors": [], "basic_time_min": 0.1, "crew_size": int(given["a"])},
        {"op_id": "S2", "operation": "Step two", "predecessors": ["S1"], "basic_time_min": 0.1, "crew_size": int(given["b"])},
    ])
    status, body = post(server, "/api/balance", json.dumps({"sequence": ref, "scenario": ROOMY}).encode())
    assert status == 200, body
    assert len(body["stations"]) == 1, "the example's steps stand in one station"
    stated = re.fullmatch(SKILL[language]["people"], result)
    assert stated, f"{language}: cannot read the crew result {result!r}"
    assert body["stations"][0]["people"] == int(stated["people"])


# The capacity section: each example builds the line it states (allowances 0%, so allowed minutes are the minutes it
# gives, one station per step), sends it through the real stations route with its actual result when it states one, and
# compares the app's figures with the guide's.
CAPACITY = {
    "en": {
        "line": r"Two stations of one operator each, at (?P<a>{n}) and (?P<b>{n}) min; (?P<scenario>.+)",
        "line_result": r"bottleneck station (?P<n>\d+); output (?P<hour>{n}) per hour; theoretical (?P<theo>{n}) per hour; "
                       r"balance efficiency (?P<bal>{n})%; forecast (?P<fh>{n}) per hour, (?P<fs>{n}) per shift; "
                       r"short by (?P<gh>{n}) per hour, (?P<gs>{n}) per shift",
        "parallel": r"One station of (?P<min>{n}) min with (?P<operators>\d+) operators",
        "parallel_result": r"output (?P<hour>{n}) per hour",
        "crew": r"One station of (?P<min>{n}) min with a crew of (?P<crew>\d+)",
        "crew_result": r"output (?P<hour>{n}) per hour",
        "actual": r"A line of one station of (?P<min>{n}) min; (?P<pieces>{n}) pieces made, (?P<worked>{n}) min worked, "
                  r"off-standard (?P<a>{n}) and (?P<b>{n}) min",
        "actual_result": r"earned (?P<earned>{n}) min; on-standard efficiency (?P<on>{n})%; global efficiency (?P<glob>{n})%",
        "islam": r"One station of (?P<min>{n}) min with (?P<operators>\d+) operators; (?P<scenario>[^;]+); (?P<pieces>{n}) pieces "
                 r"made, (?P<worked>{n}) min worked",
        "islam_result": r"efficiency over the scenario's available time (?P<scen>{n})%; global efficiency (?P<glob>{n})%",
    },
    "es": {
        "line": r"Dos estaciones de un operario cada una, de (?P<a>{n}) y (?P<b>{n}) min; (?P<scenario>.+)",
        "line_result": r"cuello de botella estación (?P<n>\d+); producción (?P<hour>{n}) por hora; teórica (?P<theo>{n}) por "
                       r"hora; eficiencia de balanceo (?P<bal>{n})%; pronóstico (?P<fh>{n}) por hora, (?P<fs>{n}) por turno; "
                       r"faltan (?P<gh>{n}) por hora, (?P<gs>{n}) por turno",
        "parallel": r"Una estación de (?P<min>{n}) min con (?P<operators>\d+) operarios",
        "parallel_result": r"producción (?P<hour>{n}) por hora",
        "crew": r"Una estación de (?P<min>{n}) min con una cuadrilla de (?P<crew>\d+)",
        "crew_result": r"producción (?P<hour>{n}) por hora",
        "actual": r"Una línea de una estación de (?P<min>{n}) min; (?P<pieces>{n}) piezas hechas, (?P<worked>{n}) min "
                  r"trabajados, fuera de estándar (?P<a>{n}) y (?P<b>{n}) min",
        "actual_result": r"ganados (?P<earned>{n}) min; eficiencia en estándar (?P<on>{n})%; eficiencia global (?P<glob>{n})%",
        "islam": r"Una estación de (?P<min>{n}) min con (?P<operators>\d+) operarios; (?P<scenario>[^;]+); (?P<pieces>{n}) "
                 r"piezas hechas, (?P<worked>{n}) min trabajados",
        "islam_result": r"eficiencia sobre el tiempo disponible del escenario (?P<scen>{n})%; eficiencia global (?P<glob>{n})%",
    },
}


def capacity_example(language: str, name: str) -> tuple[re.Match[str], re.Match[str]]:
    example = guide(language)["sections"]["capacity"]["examples"][name]
    given = re.fullmatch(CAPACITY[language][name].format(n=NUMBER), example["given"])
    assert given, f"{language}: cannot read the {name} example {example['given']!r}"
    result = re.fullmatch(CAPACITY[language][f"{name}_result"].format(n=NUMBER), example["result"])
    assert result, f"{language}: cannot read the {name} result {example['result']!r}"
    return given, result


def capacity_of(server: tuple[str, int], key: str, minutes: list[float], scenario: dict[str, float],
                crew: int = 1, actual: dict[str, Any] | None = None, operators: int = 0) -> dict[str, Any]:
    ref = skill_line(server, key, [{"op_id": f"S{n}", "operation": f"Step {n}", "predecessors": [f"S{n - 1}"] if n > 1 else [],
                                    "basic_time_min": value, "crew_size": crew} for n, value in enumerate(minutes, start=1)])
    body: dict[str, Any] = {"sequence": ref, "scenario": scenario, "stations": [[f"S{n}"] for n in range(1, len(minutes) + 1)]}
    if actual is not None:
        body["actual"] = actual
    if operators:
        # Parallel operators, all at station 1, each at 100%.
        body["skill"] = {"operators": [{"name": f"Operator {n}", "rate_pct": 100, "station": 1}
                                       for n in range(1, operators + 1)]}
    status, answer = post(server, "/api/balance/stations", json.dumps(body).encode())
    assert status == 200, answer
    return answer["capacity"]


@pytest.mark.parametrize("language", LANGUAGES)
def test_the_capacity_line_example_in_the_guide_is_what_the_app_works_out(server: tuple[str, int], language: str) -> None:
    given, stated = capacity_example(language, "line")
    cap = capacity_of(server, f"guide-capacity-line-{language}",
                      [number(given["a"], language), number(given["b"], language)], parse_given(given["scenario"], language))
    line = cap["line"]
    assert line["bottleneck"] == int(stated["n"])
    assert [line[k] for k in ("per_hour", "theoretical_per_hour", "balance_efficiency_pct", "forecast_per_hour",
                              "forecast_per_shift", "gap_per_hour", "gap_per_shift")] == [
        as_decimal_text(stated[g], language) for g in ("hour", "theo", "bal", "fh", "fs", "gh", "gs")]
    assert line["short"] is True


@pytest.mark.parametrize("language", LANGUAGES)
def test_the_parallel_operators_example_in_the_guide_is_what_the_app_works_out(server: tuple[str, int], language: str) -> None:
    given, stated = capacity_example(language, "parallel")
    cap = capacity_of(server, f"guide-capacity-parallel-{language}", [number(given["min"], language)], ROOMY,
                      operators=int(given["operators"]))
    assert len(cap["stations"][0]["operators"]) == int(given["operators"])
    assert cap["stations"][0]["per_hour"] == as_decimal_text(stated["hour"], language)


@pytest.mark.parametrize("language", LANGUAGES)
def test_the_capacity_crew_example_in_the_guide_is_what_the_app_works_out(server: tuple[str, int], language: str) -> None:
    given, stated = capacity_example(language, "crew")
    cap = capacity_of(server, f"guide-capacity-crew-{language}", [number(given["min"], language)], ROOMY,
                      crew=int(given["crew"]))
    assert cap["stations"][0]["per_hour"] == as_decimal_text(stated["hour"], language)


@pytest.mark.parametrize("language", LANGUAGES)
def test_the_actual_result_example_in_the_guide_is_what_the_app_works_out(server: tuple[str, int], language: str) -> None:
    given, stated = capacity_example(language, "actual")
    cap = capacity_of(server, f"guide-capacity-actual-{language}", [number(given["min"], language)], ROOMY, actual={
        "pieces_made": number(given["pieces"], language), "minutes_worked": number(given["worked"], language),
        "off_standard_min": [number(given["a"], language), number(given["b"], language)]})
    actual = cap["actual"]
    assert [actual["earned_min"], actual["on_standard_pct"], actual["global_pct"]] == [
        as_decimal_text(stated[g], language) for g in ("earned", "on", "glob")]


# The cost section's worked example: a made-up illustration (the SPEC holds no known answer for cost), sent through
# the real rate card and cost routes with the line, grade and rates it states, and compared with the guide's figures.
COST = {
    "en": {
        "given": r"Made up for illustration: station 1, S1 (?P<a>{n}) min at the operator's rate; station 2, S2 (?P<b>{n}) "
                 r"min at grade (?P<grade>\w+) \((?P<pct>{n})%\); volume (?P<volume>{n}) pieces; rates (?P<r0>{n}) an hour at "
                 r"no grade, (?P<rg>{n}) at (?P<grade2>\w+)",
        "result": r"line cycle (?P<cycle>{n}) min; post-balance (?P<post>{n}) min; no grade (?P<m0>{n}) min, (?P<g>\w+) "
                  r"(?P<mg>{n}) min; cost per piece (?P<piece>{n}) \((?P<exact>{n}) exact\); for the volume (?P<total>{n})",
    },
    "es": {
        "given": r"Inventado para ilustrar: estación 1, S1 (?P<a>{n}) min al ritmo del operario; estación 2, S2 (?P<b>{n}) "
                 r"min en grado (?P<grade>\w+) \((?P<pct>{n})%\); volumen (?P<volume>{n}) piezas; tarifas (?P<r0>{n}) por "
                 r"hora sin grado, (?P<rg>{n}) en (?P<grade2>\w+)",
        "result": r"ciclo de la línea (?P<cycle>{n}) min; después del balanceo (?P<post>{n}) min; sin grado (?P<m0>{n}) min, "
                  r"(?P<g>\w+) (?P<mg>{n}) min; costo por pieza (?P<piece>{n}) \((?P<exact>{n}) exacto\); del volumen "
                  r"(?P<total>{n})",
    },
}


def call(server: tuple[str, int], method: str, path: str) -> Any:
    connection = http.client.HTTPConnection(*server, timeout=10)
    try:
        connection.request(method, path)
        return json.loads(connection.getresponse().read())
    finally:
        connection.close()


@pytest.mark.parametrize("language", LANGUAGES)
def test_the_cost_example_in_the_guide_is_what_the_app_works_out(site: Path, tmp_path: Path, language: str) -> None:
    # A server of its own, with an empty database, so the card below is always the first saved: 201, version 1.
    with serve(site, tmp_path / "guide-cost.db") as server:
        cost_example(server, language)


def cost_example(server: tuple[str, int], language: str) -> None:
    example = guide(language)["sections"]["cost"]["examples"]["illustration"]
    given = re.fullmatch(COST[language]["given"].format(n=NUMBER), example["given"])
    assert given, f"{language}: cannot read {example['given']!r}"
    stated = re.fullmatch(COST[language]["result"].format(n=NUMBER), example["result"])
    assert stated, f"{language}: cannot read {example['result']!r}"
    assert given["grade"] == given["grade2"] == stated["g"]
    ref = skill_line(server, f"guide-cost-{language}", [
        {"op_id": "S1", "operation": "Step one", "predecessors": [], "basic_time_min": number(given["a"], language)},
        {"op_id": "S2", "operation": "Step two", "predecessors": ["S1"], "basic_time_min": number(given["b"], language)}])
    status, saved = post(server, "/api/rate-card", json.dumps({"base_version": None, "currency": "", "rates": [
        {"level": None, "per_hour": number(given["r0"], language)},
        {"level": given["grade"], "per_hour": number(given["rg"], language)}]}).encode())
    assert status == 201, saved
    assert saved["card"]["version"] == 1
    assert call(server, "GET", "/api/rate-card")["card"]["version"] == 1
    scenario = {**ROOMY, "demand_pieces": number(given["volume"], language)}
    status, body = post(server, "/api/cost", json.dumps({
        "sequence": ref, "scenario": scenario, "stations": [["S1"], ["S2"]],
        "skill": {"operators": [{"name": "Operator 1", "rate_pct": 100, "station": 1},
                                {"name": "Operator 2", "rate_pct": 100, "station": 2,
                                 "grades": {"S2": given["grade"]}}]}}).encode())
    assert status == 200, body
    # The guide's percent is the built-in list's for that grade.
    status, balance = post(server, "/api/balance", json.dumps({"sequence": ref, "scenario": scenario}).encode())
    assert {g["name"]: g["pct"] for g in balance["grades"]}[given["grade"]] == number(given["pct"], language)
    text = lambda name: as_decimal_text(stated[name], language)  # noqa: E731
    assert (body["line"]["cycle_min"], body["line"]["post_balance_min"]) == (text("cycle"), text("post"))
    assert [(row["level"], row["min"]) for row in body["levels"]] == [(None, text("m0")), (given["grade"], text("mg"))]
    assert (body["cost_per_piece"], body["cost_per_piece_exact"], body["cost_for_volume"]) == (
        text("piece"), text("exact"), text("total"))


@pytest.mark.parametrize("language", LANGUAGES)
def test_islams_published_example_in_the_guide_is_what_the_app_works_out(server: tuple[str, int], language: str) -> None:
    given, stated = capacity_example(language, "islam")
    cap = capacity_of(server, f"guide-capacity-islam-{language}", [number(given["min"], language)],
                      parse_given(given["scenario"], language), operators=int(given["operators"]), actual={
                          "pieces_made": number(given["pieces"], language),
                          "minutes_worked": number(given["worked"], language)})
    assert cap["inputs"]["operators"] == int(given["operators"])
    assert [cap["actual"]["scenario_pct"], cap["actual"]["global_pct"]] == [
        as_decimal_text(stated[g], language) for g in ("scen", "glob")]


# The bundles and waiting section. A bundle example builds a line of one step per bundle with the basic minutes and
# personal and fatigue allowance it states, balances it at the bundle size it states, and compares the step's allowed
# minutes per bundle and per piece with the guide's. The waiting example balances the stations example's file and
# compares each station's waiting.
BUNDLES = {
    "en": {"given": r"A step per bundle of (?P<basic>{n}) basic min, personal and fatigue (?P<pf>{n})%, bundle size (?P<bundle>\d+) pieces",
           "result": r"allowed (?P<bundle_min>{n}) min per bundle; (?P<piece>{n}) min per piece",
           "waiting_given": r"The stations of example 1 in Stations and hand moves \(bundle size (?P<bundle>\d+) pieces\)",
           "waits": r"station (?P<n>\d+) waits (?P<min>{n}) min"},
    "es": {"given": r"Un paso por bulto de (?P<basic>{n}) min básicos, personal y por fatiga (?P<pf>{n})%, tamaño de bulto (?P<bundle>\d+) piezas",
           "result": r"permitidos (?P<bundle_min>{n}) min por bulto; (?P<piece>{n}) min por pieza",
           "waiting_given": r"Las estaciones del ejemplo 1 de Estaciones y movimientos a mano \(tamaño de bulto (?P<bundle>\d+) piezas\)",
           "waits": r"la estación (?P<n>\d+) espera (?P<min>{n}) min"},
}


def built_line(server: tuple[str, int], key: str, operations: list[dict[str, Any]], pf: float = 0) -> dict[str, Any]:
    """A sequence of the given steps, loaded through the real route, its allowances pf% and no machine delay."""
    template = json.loads(sorted((REPO / "format" / "examples" / "valid").glob("*.json"))[0].read_text(encoding="utf-8"))
    template["sequence"].update({"key": key, "version": 1, "based_on_version": None, "status": "draft"})
    template["settings"].update({"personal_fatigue_percent": pf, "machine_delay_percent": 0})
    template["operations"] = [{"step": 10 * (n + 1), "phase": "assembly", "method": "typed", "time_basis": "per_piece",
                               "source": "entered", "kind": "manual", **op} for n, op in enumerate(operations)]
    template.pop("flags", None)
    status, body = post(server, "/api/sequences", json.dumps(template).encode())
    assert status == 201, body
    return {"key": key, "version": 1}


@pytest.mark.parametrize("language", LANGUAGES)
@pytest.mark.parametrize("name", ["twelve", "six"])
def test_a_bundle_example_in_the_guide_is_what_the_app_spreads(server: tuple[str, int], language: str, name: str) -> None:
    example = guide(language)["sections"]["bundles"]["examples"][name]
    given = re.fullmatch(BUNDLES[language]["given"].format(n=NUMBER), example["given"])
    assert given, f"{language}: cannot read the {name} example {example['given']!r}"
    stated = re.fullmatch(BUNDLES[language]["result"].format(n=NUMBER), example["result"])
    assert stated, f"{language}: cannot read the {name} result {example['result']!r}"
    ref = built_line(server, f"guide-bundle-{name}-{language}", [{
        "op_id": "B1", "operation": "Tie the bundle", "kind": "bundle_handling", "predecessors": [],
        "time_basis": "per_bundle", "basic_time_min": number(given["basic"], language)}], pf=number(given["pf"], language))
    status, body = post(server, "/api/balance", json.dumps({"sequence": ref, "scenario": {
        **ROOMY, "bundle_pieces": int(given["bundle"])}}).encode())
    assert status == 200, body
    step = body["steps"][0]
    assert Decimal(step["bundle_allowed_min"]) == Decimal(as_decimal_text(stated["bundle_min"], language))
    assert Decimal(step["allowed_min"]) == Decimal(as_decimal_text(stated["piece"], language))


@pytest.mark.parametrize("language", LANGUAGES)
def test_the_waiting_example_in_the_guide_is_what_the_app_shows(
        server: tuple[str, int], loaded: set[str], language: str) -> None:
    example = guide(language)["sections"]["bundles"]["examples"]["waiting"]
    given = re.fullmatch(BUNDLES[language]["waiting_given"], example["given"])
    assert given, f"{language}: cannot read {example['given']!r}"
    _, request, _ = proposed(server, loaded, language)
    status, body = post(server, "/api/balance", json.dumps({
        **request, "scenario": {**request["scenario"], "bundle_pieces": int(given["bundle"])}}).encode())
    assert status == 200, body
    stated = [re.fullmatch(BUNDLES[language]["waits"].format(n=NUMBER), part) for part in example["result"].split("; ")]
    assert all(stated), f"{language}: cannot read {example['result']!r}"
    assert [(int(m["n"]), Decimal(as_decimal_text(m["min"], language))) for m in stated] == [
        (s["number"], Decimal(s["waiting_min"])) for s in body["stations"]]


# The models and pitch section. The overload example builds each model it states, as steps in a row (allowances 0%,
# so allowed minutes are the basic minutes), balances each on the scenario it states, and compares what the app flags
# for each model; the pitch example sends its scenario through the takt route.
MODELS = {
    "en": {"model": r"model (?P<n>\d+): steps in a row of (?P<steps>{n}(?: and {n})+) allowed min",
           "steps": " and ", "over": r"model (?P<n>\d+): station (?P<s>\d+) past the target line by (?P<by>{n}) min",
           "within": r"model (?P<n>\d+): no station past the target line", "packout": r"pack-out (?P<q>\d+) pieces"},
    "es": {"model": r"modelo (?P<n>\d+): pasos seguidos de (?P<steps>{n}(?: y {n})+) min permitidos",
           "steps": " y ", "over": r"modelo (?P<n>\d+): estación (?P<s>\d+) más allá de la línea objetivo por (?P<by>{n}) min",
           "within": r"modelo (?P<n>\d+): ninguna estación más allá de la línea objetivo", "packout": r"empaque (?P<q>\d+) piezas"},
}


@pytest.mark.parametrize("language", LANGUAGES)
def test_the_models_example_in_the_guide_is_what_the_app_flags(server: tuple[str, int], language: str) -> None:
    example = guide(language)["sections"]["models"]["examples"]["overload"]
    words = MODELS[language]
    scenario_text, *model_texts = example["given"].split("; ")
    scenario = parse_given(scenario_text, language)
    answers = {}
    for text in model_texts:
        model = re.fullmatch(words["model"].format(n=NUMBER), text)
        assert model, f"{language}: cannot read the model {text!r}"
        minutes = [number(v, language) for v in model["steps"].split(words["steps"])]
        ref = built_line(server, f"guide-model-{model['n']}-{language}", [
            {"op_id": f"M{k}", "operation": f"Step {k}", "predecessors": [f"M{k - 1}"] if k else [], "basic_time_min": m}
            for k, m in enumerate(minutes)])
        status, body = post(server, "/api/balance", json.dumps({"sequence": ref, "scenario": scenario}).encode())
        assert status == 200, body
        answers[int(model["n"])] = body
    assert len(answers) == 2
    for part in example["result"].split("; "):
        over = re.fullmatch(words["over"].format(n=NUMBER), part)
        within = re.fullmatch(words["within"], part)
        assert over or within, f"{language}: cannot read {part!r}"
        body = answers[int((over or within)["n"])]
        flagged = [(f["station"], Decimal(f["over_by_min"])) for f in body["flags"] if f["reason"] == "station_past_target"]
        if over:
            assert flagged == [(int(over["s"]), Decimal(as_decimal_text(over["by"], language)))]
        else:
            assert flagged == []


@pytest.mark.parametrize("language", LANGUAGES)
def test_the_pitch_example_in_the_guide_is_what_the_app_works_out(server: tuple[str, int], language: str) -> None:
    example = guide(language)["sections"]["models"]["examples"]["lexicon"]
    *scenario_parts, packout_text = example["given"].split(", ")
    packout = re.fullmatch(MODELS[language]["packout"], packout_text)
    assert packout, f"{language}: cannot read {packout_text!r}"
    inputs = {**parse_given(", ".join(scenario_parts), language), "packout_pieces": int(packout["q"])}
    status, body = post(server, "/api/takt", json.dumps(inputs).encode())
    assert status == 200, body
    expected = parse_result(example["result"], language)
    assert set(expected) == {"takt_min", "pitch_min"}
    for key, value in expected.items():
        assert body[key] == value, f"{language}: the guide says {key} = {value}, the app gives {body[key]}"


# The balance file section: the example balance file read back by the app, once with its sequence version loaded and
# open, once without it, as the page words the refusal.
BALANCE_FILE = {
    "en": {"restore": r"Restored: (?P<n>\d+) stations \((?P<stations>.+)\), (?P<operators>.+); its figures are the ones worked out now",
           "and": " and "},
    "es": {"restore": r"Restaurado: (?P<n>\d+) estaciones \((?P<stations>.+)\), (?P<operators>.+); sus cifras son las que se calculan ahora",
           "and": " y "},
}


def balance_file_example(language: str, name: str) -> tuple[dict[str, str], Path, Path]:
    example = guide(language)["sections"]["file"]["examples"][name]
    balance = re.findall(r"balance-format/examples/[\w/.-]+\.json", guide(language)["sections"]["file"]["examples"]["restore"]["given"])
    sequence = re.findall(r"format/examples/valid/[\w/.-]+\.json", example["given"])
    assert len(balance) == 1 and len(sequence) == 1, f"{language}: {name} names no single balance and sequence file"
    return example, REPO / balance[0], REPO / sequence[0]


@pytest.mark.parametrize("language", LANGUAGES)
def test_the_balance_file_restore_example_in_the_guide_is_what_the_app_answers(
        server: tuple[str, int], loaded: set[str], language: str) -> None:
    example, balance, sequence = balance_file_example(language, "restore")
    assert sequence.relative_to(REPO).as_posix() in loaded
    key, version = (lambda s: (s["key"], s["version"]))(json.loads(sequence.read_text(encoding="utf-8"))["sequence"])
    status, body = post(server, f"/api/balance/file/read?key={key}&version={version}", balance.read_bytes())
    assert status == 200, body
    said = re.fullmatch(BALANCE_FILE[language]["restore"], example["result"])
    assert said, f"{language}: cannot read the restore example's result"
    assert [", ".join(station) for station in body["stations"]] == said["stations"].split("; ")
    assert int(said["n"]) == len(body["stations"])
    names = [op["name"] for op in body["skill"]["operators"]]
    assert said["operators"] == ", ".join(names[:-1]) + BALANCE_FILE[language]["and"] + names[-1]
    assert body["figures_match"] is True


@pytest.mark.parametrize("language", LANGUAGES)
def test_the_balance_file_refusal_example_in_the_guide_is_what_the_app_answers(language: str) -> None:
    # Read with no sequence loaded at all, as the example says; the page words the refusal with this message.
    example, balance, _ = balance_file_example(language, "notLoaded")

    def nothing_loaded(key: str, version: int) -> str:
        raise NotFound(f"no version {version} of {key!r} is loaded")

    with pytest.raises(balance_file.BalanceFileRefused) as refused:
        balance_file.read(balance.read_text(encoding="utf-8"), None, nothing_loaded, NotFound, "2026-12-27T00:00:00Z")
    [problem] = refused.value.problems
    assert problem["reason"] == "sequence_not_loaded"
    message = json.loads((LOCALES / f"{language}.json").read_text(encoding="utf-8"))["balanceFile"]["problem"]["sequence_not_loaded"]
    assert message.format(key=problem["key"], version=problem["version"]) == example["result"]


# The calculator capacity section: each example names a calculator's own example file (tests/fixtures/handoff/), as
# written or turned into a format 1 file with no capacity block, and a line of one station; the comparison route's
# answer, as the page words it, is the guide's result.
HANDOFF_FILES = {"cutting-room": REPO / "backend" / "tests" / "fixtures" / "handoff" / "cutting-room-handoff.json",
                 "panel-harness-calculator": REPO / "backend" / "tests" / "fixtures" / "handoff" / "panel-harness-handoff.json"}
CALCULATORS = {
    "en": {"given": r"The (?P<calc>cutting-room|panel harness) calculator's example file(?P<format1> written as format 1, with"
                    r" no capacity block)?; one station of (?P<min>{n}) min; (?P<scenario>.+)",
           "calc": {"cutting-room": "cutting-room", "panel harness": "panel-harness-calculator"},
           "result": r"(?P<name>[^:]+): (?P<value>{n}) (?P<unit>\S+) a week, limited by (?P<limit>[^;]+); ALB-SAM's plan"
                     r" (?P<plan>{n}) (?P<unit2>\S+) a week; (?P<flag>within|above) the calculator's capacity",
           "flag": {"within": False, "above": True},
           "skipped": "No capacity answer: the comparison is skipped"},
    "es": {"given": r"El archivo de ejemplo de la calculadora de (?P<calc>sala de corte|arnés de tablero)(?P<format1> escrito"
                    r" como formato 1, sin bloque de capacidad)?; una estación de (?P<min>{n}) min; (?P<scenario>.+)",
           "calc": {"sala de corte": "cutting-room", "arnés de tablero": "panel-harness-calculator"},
           "result": r"(?P<name>[^:]+): (?P<value>{n}) (?P<unit>\S+) por semana, limitada por (?P<limit>[^;]+); plan de"
                     r" ALB-SAM (?P<plan>{n}) (?P<unit2>\S+) por semana; (?P<flag>dentro de|por encima de) la capacidad"
                     r" de la calculadora",
           "flag": {"dentro de": False, "por encima de": True},
           "skipped": "Sin respuesta de capacidad: la comparación se omite"},
}


@pytest.mark.parametrize("language", LANGUAGES)
@pytest.mark.parametrize("name", ["cutting", "harness", "noBlock"])
def test_a_calculator_capacity_example_in_the_guide_is_what_the_app_answers(
        server: tuple[str, int], language: str, name: str) -> None:
    words = CALCULATORS[language]
    example = guide(language)["sections"]["calculators"]["examples"][name]
    given = re.fullmatch(words["given"].format(n=NUMBER), example["given"])
    assert given, f"{language}: cannot read the {name} example {example['given']!r}"
    calculator = words["calc"][given["calc"]]
    text = HANDOFF_FILES[calculator].read_text(encoding="utf-8")
    if given["format1"]:
        data = json.loads(text)
        data["format_version"] = 1
        del data["capacity"]
        text = json.dumps(data)
    ref = skill_line(server, f"guide-calculators-{name.lower()}-{language}", [
        {"op_id": "S1", "operation": "Step", "predecessors": [], "basic_time_min": number(given["min"], language)}])
    status, body = post(server, "/api/handoff/compare", json.dumps({
        "sequence": ref, "scenario": parse_given(given["scenario"], language), "stations": [["S1"]],
        "file": text}).encode())
    assert status == 200, body
    if given["format1"]:
        assert (body["comparison"], body["skipped"]) == (None, "no_capacity_block")
        assert example["result"] == words["skipped"]
        return
    said = re.fullmatch(words["result"].format(n=NUMBER), example["result"])
    assert said, f"{language}: cannot read the {name} result {example['result']!r}"
    page = json.loads((LOCALES / f"{language}.json").read_text(encoding="utf-8"))["calculators"]
    comparison = body["comparison"]
    # The names and units the page words; the limit as the calculator's file writes it.
    unit = page["pieces"] if comparison["kind"] == "cutting" else comparison["unit"]
    assert (said["name"], said["unit"], said["unit2"], said["limit"]) == (page["name"][calculator], unit, unit,
                                                                          comparison["limited_by"])
    assert (comparison["per_week"], comparison["plan_per_week"]) == (as_decimal_text(said["value"], language),
                                                                     as_decimal_text(said["plan"], language))
    assert comparison["above"] is words["flag"][said["flag"]]


# The front door section: the SPEC's known answer for the basic t-shirt sample, read from the guide's own words and
# answered by the front door route (app/front_door.py) on the sample the samples route loads.
FRONT = {
    "en": {"given": r"(?P<name>.+?), (?P<sam>{n}) SAM per piece; people present (?P<people>\d+); (?P<scenario>.+)",
           "result": r"line target (?P<target>{n}) pieces per shift \((?P<full>{n}) at 100%\), (?P<gap>{n}) short of the"
                     r" demand \(the headline gap: (?P<present>\d+) present, fewer than needed\); proposed balance"
                     r" (?P<needed>\d+) people needed, forecast (?P<forecast>{n}), (?P<forecast_gap>{n}) short; answer"
                     r" (?P<answer>yes|no), (?P<short>\d+) people short",
           "answer": {"yes": "yes", "no": "no"}},
    "es": {"given": r"(?P<name>.+?), (?P<sam>{n}) SAM por pieza; personas presentes (?P<people>\d+); (?P<scenario>.+)",
           "result": r"meta de línea (?P<target>{n}) piezas por turno \((?P<full>{n}) al 100%\), (?P<gap>{n}) menos que"
                     r" la demanda \(la brecha del titular: (?P<present>\d+) presentes, menos que las necesarias\);"
                     r" balanceo propuesto con (?P<needed>\d+) personas necesarias, pronóstico (?P<forecast>{n}), faltan"
                     r" (?P<forecast_gap>{n}); respuesta (?P<answer>sí|no), faltan (?P<short>\d+) personas",
           "answer": {"sí": "yes", "no": "no"}},
}


@pytest.fixture(scope="module")
def samples_loaded(server: tuple[str, int]) -> dict[str, dict[str, Any]]:
    """The two samples, loaded through the samples route, by product name."""
    status, _ = post(server, "/api/samples", b"")
    assert status == 201
    connection = http.client.HTTPConnection(*server, timeout=10)
    try:
        connection.request("GET", "/api/sequences")
        rows = json.loads(connection.getresponse().read())
    finally:
        connection.close()
    return {row["product_name"]: row for row in rows}


@pytest.mark.parametrize("language", LANGUAGES)
def test_the_front_door_example_in_the_guide_is_what_the_app_answers(
        server: tuple[str, int], samples_loaded: dict[str, dict[str, Any]], language: str) -> None:
    examples = guide(language)["sections"]["frontDoor"]["examples"]
    assert list(examples) == ["tshirt"]
    example = examples["tshirt"]
    words = FRONT[language]
    given = re.fullmatch(words["given"].format(n=NUMBER), example["given"])
    assert given, f"{language}: cannot read {example['given']!r}"
    result = re.fullmatch(words["result"].format(n=NUMBER), example["result"])
    assert result, f"{language}: cannot read {example['result']!r}"
    row = samples_loaded[given["name"]]
    scenario = parse_given(given["scenario"], language)
    status, body = post(server, "/api/front-door", json.dumps({
        "sequence": {"key": row["key"], "version": row["version"]}, "scenario": scenario,
        "people_present": int(given["people"])}).encode())
    assert status == 200, body
    # The SAM the guide prints is the sample's labour content per piece, to the places printed.
    sam = figure(given["sam"], language)
    assert Decimal(body["balance"]["capacity"]["inputs"]["labour_min"]).quantize(sam) == sam
    target = body["target"]
    assert (figure(result["target"], language), figure(result["full"], language), figure(result["gap"], language)) == (
        Decimal(target["per_shift"]), Decimal(target["per_shift_100"]), Decimal(target["gap_per_shift"]))
    # With fewer present than needed, the headline gap is the line target's of the people present, which the page
    # shows first; the proposed balance's forecast and its gap stand beside it.
    assert (int(result["present"]), body["headline"]["basis"]) == (int(given["people"]), "present")
    assert body["people_present"] < body["people_needed"]
    assert Decimal(body["headline"]["gap_per_shift"]) == figure(result["gap"], language)
    forecast = body["forecast"]
    assert (int(result["needed"]), figure(result["forecast"], language), figure(result["forecast_gap"], language)) == (
        body["people_needed"], Decimal(forecast["forecast_per_shift"]), Decimal(forecast["gap_per_shift"]))
    assert int(result["short"]) == body["people_short"]
    assert words["answer"][result["answer"]] == body["answer"]
