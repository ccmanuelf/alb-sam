"""The User Guide's worked examples, read from the guide's own text in both languages and run through the app.

The guide lives in frontend/src/locales/{en,es}.json under "guide". Each worked example states its inputs ("given")
and its result in words; this test reads both from that text, sends the inputs through the same route the page uses,
and compares what the app answers with what the guide says. Changing the guide's figures or the code alone fails it
(CLAUDE.md › User Guide).
"""

import http.client
import json
import re
from pathlib import Path
from typing import Any

import pytest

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
    "en": {"available time": "available_min", "takt": "takt_min", "target cycle": "target_cycle_min"},
    "es": {"tiempo disponible": "available_min", "takt": "takt_min", "ciclo objetivo": "target_cycle_min"},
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


def test_each_language_has_worked_examples_for_each_feature() -> None:
    for language in LANGUAGES:
        sections = guide(language)["sections"]
        assert list(sections) == ["load", "takt"]
        for key, section in sections.items():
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
