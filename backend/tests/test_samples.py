"""The two sample sequences (app/samples.py, app/sample-files/): each is a sequence file the format v1 reader takes,
released, and its allowed minutes per piece, worked out here by the allowance rule the Sequence builder owns, come to
the study's printed SMV (SPEC D1, AC9); the samples route loads them once, byte for byte, through the real wiring."""

import http.client
import json
from decimal import Decimal
from fractions import Fraction

import pytest

from app import samples
from app.allowances import allowed_minutes
from app.sequence_file import read_sequence

# Each study's printed SMV per piece and the places it is printed to: the total must round to it at those places.
PRINTED = {"sample-basic-t-shirt": ("6.840", 19), "sample-placket-t-shirt": ("16.08", 31)}


def send(server: tuple[str, int], method: str, path: str) -> tuple[int, bytes]:
    connection = http.client.HTTPConnection(*server, timeout=10)
    try:
        connection.request(method, path)
        response = connection.getresponse()
        return response.status, response.read()
    finally:
        connection.close()


@pytest.mark.parametrize(("key", "path"), samples.SAMPLES)
def test_each_sample_reads_through_the_format_reader_released_with_its_studys_smv(key: str, path: object) -> None:
    data = read_sequence(samples.FOLDER.joinpath(f"{key}-v1.json").read_bytes().decode("utf-8"))
    assert (data["sequence"]["key"], data["sequence"]["version"], data["sequence"]["status"]) == (key, 1, "released")
    smv, steps = PRINTED[key]
    assert len(data["operations"]) == steps
    total = sum((Fraction(allowed_minutes(op, data["settings"])) for op in data["operations"]), Fraction(0))
    places = Decimal(smv).as_tuple().exponent
    # Half the last printed place either way: 6.840 ± 0.0005, 16.08 ± 0.005.
    assert abs(total - Fraction(Decimal(smv))) <= Fraction(Decimal(5).scaleb(places - 1))


def test_the_sources_note_names_the_sequence_builder_commit_and_both_studies() -> None:
    text = (samples.FOLDER / "SOURCES.md").read_text(encoding="utf-8")
    for words in ("7825686", "build order", "Rahman, Baten, Hoque and Mahmud (2023)", "Aziz and Parvin (2019)"):
        assert words in text


def test_the_samples_route_loads_both_once_and_keeps_each_file_byte_for_byte(server: tuple[str, int]) -> None:
    status, body = send(server, "POST", "/api/samples")
    assert status == 201
    assert json.loads(body) == {"loaded": list(samples.KEYS), "present": []}
    status, body = send(server, "POST", "/api/samples")
    assert status == 200
    assert json.loads(body) == {"loaded": [], "present": list(samples.KEYS)}
    for key, path in samples.SAMPLES:
        status, body = send(server, "GET", f"/api/sequences/{key}/1")
        assert status == 200
        assert body == path.read_bytes()
    status, body = send(server, "GET", "/api/sequences")
    rows = {row["key"]: row for row in json.loads(body)}
    assert [(rows[key]["status"], rows[key]["version"]) for key in samples.KEYS] == [("released", 1), ("released", 1)]
