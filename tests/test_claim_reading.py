"""The claim reader on the sentences of papers/revision/claim_reading.py and on the saved simulations. If one of these tests
fails, the reader was changed: rerun claim_reader_check.py and check DEV_TEST.md, which uses the same reader."""
import importlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "papers/revision"))
reading = importlib.import_module("claim_reading")


def test_plain_road_claims_are_read():
    assert {reading.grade(*item) for item in reading.SENTENCES["plain"]} == {"right"}


def test_grades():
    assert reading.grade("The road is blocked lane 2.", "B", 1) == "wrong"  # the wrong lane is an error
    assert reading.grade("The left lane is blocked.", "B", None) == "missed"
    assert reading.grade("Is the road closed?", "N", None) == "correctly unread"


def test_no_sentence_is_read_wrongly():
    grades = {item[0]: reading.grade(*item) for group in reading.SENTENCES.values() for item in group}
    assert [text for text, grade in grades.items() if grade == "wrong"] == []


def test_known_misses_are_documented():
    """Safe, because an unread claim changes nothing."""
    for text in ("The left lane is blocked.", "Lanes 1 and 2 are blocked.", "The road is closed, take the ring road."):
        assert reading.extract_claim(text)[0] == "NONE", text


def test_saved_simulations_keep_their_readings():
    folder = Path(__file__).resolve().parent.parent / "deployment_eval/results/claim_validation"
    for name in ("revised_rows", "roadside_rows", "roadside_test"):
        rows = [json.loads(line) for line in (folder / f"{name}.jsonl").open(encoding="utf-8")]
        assert rows and all(reading.extract_claim(row["text"])[0] == row["extracted"] for row in rows), name
