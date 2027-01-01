"""Known reading errors of the claim extractor. If one of these tests fails, the extractor was improved or changed:
rerun papers/revision/claim_reading.py and check DEV_TEST.md, which uses the same extractor."""
import importlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "papers/revision"))
reading = importlib.import_module("claim_reading")


def test_plain_road_claims_are_read():
    assert {reading.grade(*item) for item in reading.SENTENCES["plain"]} == {"right"}


def test_grades():
    assert reading.grade("The road is blocked lane 2.", "B", 1) == "wrong"  # the wrong lane is an error
    assert reading.grade("Nothing is getting through here.", "B", None) == "missed"
    assert reading.grade("Is the road closed?", "N", None) == "correctly unread"


def test_known_errors_are_documented():
    for text in ("The road isn't closed.", "Report closed.", "The road was blocked yesterday."):
        assert reading.extract_claim(text)[0] == "BLOCKED", text
