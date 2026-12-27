"""The two sample sequences, for the front door, the guide and the public demo (SPEC S1, D1): the Sequence builder's
two t-shirt samples, each a sequence file exported from that app's samples, kept here byte for byte in
app/sample-files/ (its SOURCES.md names the commit and the two studies). They are loaded like any other file, through the
format v1 reader and the store (app/storage.py), so a sample is a loaded sequence like the rest, released, and a
loaded sequence is never edited or replaced.
"""

from pathlib import Path

from app.storage import Conflict, Storage

FOLDER = Path(__file__).resolve().parent / "sample-files"
SAMPLES = (
    ("sample-basic-t-shirt", FOLDER / "sample-basic-t-shirt-v1.json"),
    ("sample-placket-t-shirt", FOLDER / "sample-placket-t-shirt-v1.json"),
)
KEYS = tuple(key for key, _ in SAMPLES)


def load_samples(storage: Storage) -> tuple[list[str], list[str]]:
    """Each sample not yet loaded, kept as it is. Returns the keys loaded now and the keys already present: the same
    file loaded before, or another file for the same version, which stays as first loaded."""
    loaded, present = [], []
    for key, path in SAMPLES:
        try:
            _, new = storage.load(path.read_bytes().decode("utf-8"))
        except Conflict:
            new = False
        (loaded if new else present).append(key)
    return loaded, present
