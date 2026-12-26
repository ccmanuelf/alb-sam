"""ALB-SAM's copy of the sequence file format must match the Sequence builder's.

The Sequence builder owns the format. This repository keeps an exact copy of its
files, and format/CHECKSUMS.sha256 lists them. CI sets OWNER_CHECKSUMS_URL to the
owner's list on its main branch, and this test fails when the two lists differ.
"""

import os
import urllib.request

import pytest

from app.sequence_file import FORMAT_DIR

OWNER_URL = os.environ.get("OWNER_CHECKSUMS_URL")


@pytest.mark.skipif(not OWNER_URL, reason="OWNER_CHECKSUMS_URL is set in CI only")
def test_format_copy_matches_the_sequence_builder():
    with urllib.request.urlopen(OWNER_URL, timeout=30) as response:
        owner = response.read().decode("utf-8")
    ours = (FORMAT_DIR / "CHECKSUMS.sha256").read_text(encoding="utf-8")
    assert ours == owner, "copy the format files and CHECKSUMS.sha256 from sequence-builder"
