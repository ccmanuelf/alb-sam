"""The balance file over HTTP: written from the page's balance, read back to restore it, and refused by name.

The sequence is the shared example file format/examples/valid/product-1-v3.json. balance-format/ holds the format's schema and one example file, made by this
app from the inputs test_the_example_file_is_what_the_app_writes_for_its_own_inputs uses.
"""

import hashlib
import http.client
import json
from pathlib import Path
from typing import Any

import pytest
from jsonschema import Draft202012Validator

REPO = Path(__file__).resolve().parents[2]
FORMAT = REPO / "balance-format"
SEQUENCE = REPO / "format" / "examples" / "valid" / "product-1-v3.json"


def call(server: tuple[str, int], method: str, path: str, body: bytes | None = None) -> tuple[int, Any]:
    connection = http.client.HTTPConnection(*server, timeout=10)
    try:
        connection.request(method, path, body=body, headers={"Content-Type": "application/json"})
        response = connection.getresponse()
        return response.status, json.loads(response.read())
    finally:
        connection.close()


@pytest.fixture(scope="module")
def loaded(server: tuple[str, int]) -> None:
    assert call(server, "POST", "/api/sequences", SEQUENCE.read_bytes())[0] == 201


def request() -> dict[str, Any]:
    """The example file's inputs, as the page sends them."""
    return {
        "sequence": {"key": "product-1", "version": 3},
        "scenario": {"shift_min": 480, "breaks_min": 40, "downtime_min": 0, "demand_pieces": 85, "efficiency_pct": 85,
                     "bundle_pieces": 12, "packout_pieces": None},
        "stations": [["S10"], ["S20", "S30"]],
        "skill": {"grades": [{"name": "A", "pct": 100}, {"name": "B", "pct": 60}, {"name": "C", "pct": 40}],
                  "operators": [{"name": "Operator 1", "rate_pct": 100, "station": 1, "grades": {}},
                                {"name": "Operator 2", "rate_pct": 100, "station": 2, "grades": {"S20": "B"}}]},
    }


def written(server: tuple[str, int]) -> dict[str, Any]:
    status, data = call(server, "POST", "/api/balance/file", json.dumps(request()).encode())
    assert status == 200, data
    return data


def read_back(server: tuple[str, int], data: dict[str, Any] | bytes, key: str = "product-1", version: int = 3) -> tuple[int, Any]:
    body = data if isinstance(data, bytes) else json.dumps(data).encode()
    return call(server, "POST", f"/api/balance/file/read?key={key}&version={version}", body)


def all_keys(value: Any) -> list[str]:
    if isinstance(value, dict):
        return [str(k) for k in value] + [k for item in value.values() for k in all_keys(item)]
    if isinstance(value, list):
        return [k for item in value for k in all_keys(item)]
    return []


def test_the_balance_file_holds_the_balance_on_the_page(server: tuple[str, int], loaded: None) -> None:
    data = written(server)
    assert (data["format"], data["format_version"]) == ("alb-sam-balance", 1)
    assert list(data) == ["format", "format_version", "created_at", "sequence", "scenario", "grades", "operators",
                          "stations", "figures"]
    assert data["sequence"] == {"key": "product-1", "version": 3, "product_name": "Product 1"}
    assert [[step["op_id"] for step in station["steps"]] for station in data["stations"]] == [["S10"], ["S20", "S30"]]
    # Station 2 for Operator 2: S20 0.6 at grade B 60% = 1.0, S30 1.38 per bundle ÷ 12 = 0.115; cycle 1.115.
    assert (data["stations"][1]["cycle_min"], data["stations"][1]["operators"]) == ("1.115", ["Operator 2"])
    assert data["operators"][1] == {"name": "Operator 2", "performance_pct": 100, "station": 2, "grades": {"S20": "B"}}
    figures = data["figures"]
    assert (figures["takt_min"], figures["target_cycle_min"], figures["bottleneck_station"], figures["people_total"]) == (
        "5.18", "4.4", 2, 2)
    assert [(m["machine_tool"], m["whole"]) for m in figures["machines"]] == [("Lockstitch", 1)]


def test_the_balance_file_carries_no_rate_or_cost_key(server: tuple[str, int], loaded: None) -> None:
    keys = all_keys(written(server))
    assert keys, "the file holds keys"
    assert [key for key in keys if "rate" in key.lower() or "cost" in key.lower()] == []


def test_the_balance_file_is_valid_against_its_schema(server: tuple[str, int], loaded: None) -> None:
    schema = json.loads((FORMAT / "balance-v1.schema.json").read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    assert list(Draft202012Validator(schema).iter_errors(written(server))) == []


def test_a_balance_file_read_back_restores_the_same_balance(server: tuple[str, int], loaded: None) -> None:
    data = written(server)
    status, restore = read_back(server, data)
    assert status == 200
    assert (restore["figures_match"], restore["differences"]) == (True, [])
    assert restore["stations"] == [["S10"], ["S20", "S30"]]
    assert restore["skill"]["operators"][1] == {"name": "Operator 2", "rate_pct": 100, "station": 2, "grades": {"S20": "B"}}
    # The page restores with what came back: the same stations route gives the same figures, and written again from
    # the restored inputs the file is the same but for when it was written.
    status, balance = call(server, "POST", "/api/balance/stations", json.dumps(
        {"sequence": restore["sequence"], "scenario": restore["scenario"], "stations": restore["stations"],
         "skill": restore["skill"]}).encode())
    assert status == 200
    assert [station["cycle_min"] for station in balance["stations"]] == [s["cycle_min"] for s in data["stations"]]
    assert balance["capacity"]["line"]["per_shift"] == data["figures"]["output_per_shift"]
    status, again = call(server, "POST", "/api/balance/file", json.dumps(restore).encode())
    assert status == 200
    assert {**again, "created_at": None} == {**data, "created_at": None}


def test_a_file_whose_figures_were_changed_restores_from_its_inputs_and_says_so(server: tuple[str, int], loaded: None) -> None:
    data = written(server)
    data["figures"]["takt_min"] = "9.99"
    status, restore = read_back(server, data)
    assert status == 200
    assert (restore["figures_match"], restore["differences"]) == (False, ["figures"])


def test_the_example_file_is_what_the_app_writes_for_its_own_inputs(server: tuple[str, int], loaded: None) -> None:
    example = json.loads((FORMAT / "examples" / "example-balance.json").read_text(encoding="utf-8"))
    assert {**written(server), "created_at": example["created_at"]} == example


def test_the_checksum_list_names_the_format_files_as_they_are() -> None:
    listed = {}
    for line in (FORMAT / "CHECKSUMS.sha256").read_text(encoding="utf-8").splitlines():
        digest, name = line.split("  ", 1)
        listed[name] = digest
    on_disk = sorted(str(path.relative_to(REPO)) for path in FORMAT.rglob("*.json"))
    assert sorted(listed) == on_disk
    for name, digest in listed.items():
        assert hashlib.sha256((REPO / name).read_bytes()).hexdigest() == digest, f"{name} changed: update CHECKSUMS.sha256"


def test_a_file_of_another_format_is_refused_by_name(server: tuple[str, int], loaded: None) -> None:
    status, body = read_back(server, SEQUENCE.read_bytes())
    assert status == 422
    assert body["balance_file_refused"] == [{"field": "format", "reason": "not_a_balance_file", "value": "sequence"}]


def test_a_newer_balance_file_version_is_refused_by_name(server: tuple[str, int], loaded: None) -> None:
    data = written(server)
    data["format_version"] = 2
    status, body = read_back(server, data)
    assert status == 422
    assert body["balance_file_refused"] == [{"field": "format_version", "reason": "newer", "value": 2}]


@pytest.mark.parametrize("kind", ["lists", "objects"])
def test_a_balance_file_nested_too_deep_is_refused_by_name(server: tuple[str, int], loaded: None, kind: str) -> None:
    # 5000 levels: past Python's recursion limit, yet within what the JSON parser takes.
    opening, closing = ("[", "]") if kind == "lists" else ('{"a": ', "}")
    status, body = read_back(server, ('{"deep": ' + opening * 5000 + "1" + closing * 5000 + "}").encode())
    assert status == 422
    assert body["balance_file_refused"] == [{"field": "file", "reason": "too_deep", "limit": 64}]


def test_a_balance_file_with_a_rate_is_refused_naming_the_key(server: tuple[str, int], loaded: None) -> None:
    data = written(server)
    data["operators"][0]["hourly_rate"] = 12
    status, body = read_back(server, data)
    assert status == 422
    assert body["balance_file_refused"] == [{"field": "operators[0].hourly_rate", "reason": "rate_or_cost"}]


def test_a_balance_file_for_a_sequence_version_not_loaded_is_refused_by_name(server: tuple[str, int], loaded: None) -> None:
    data = written(server)
    data["sequence"]["version"] = 9
    status, body = read_back(server, data, version=9)
    assert status == 422
    assert body["balance_file_refused"] == [{"field": "sequence", "reason": "sequence_not_loaded", "key": "product-1",
                                             "version": 9}]


def test_a_balance_file_for_another_sequence_than_the_open_one_is_refused_by_name(server: tuple[str, int], loaded: None) -> None:
    status, body = read_back(server, written(server), key="product-2", version=1)
    assert status == 422
    assert body["balance_file_refused"] == [{"field": "sequence", "reason": "other_sequence", "key": "product-1",
                                             "version": 3, "open_key": "product-2", "open_version": 1}]


def test_a_balance_file_not_as_its_schema_sets_it_is_refused_naming_the_field(server: tuple[str, int], loaded: None) -> None:
    data = written(server)
    del data["stations"][0]["cycle_min"]
    data["figures"]["takt_min"] = 5.18
    status, body = read_back(server, data)
    assert status == 422
    assert body["balance_file_refused"] == [
        {"field": "figures.takt_min", "reason": "schema", "check": "type"},
        {"field": "stations[0]", "reason": "schema", "check": "required"},
    ]
