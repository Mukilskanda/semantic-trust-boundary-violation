import csv
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "papers/revision"))

import merge_scenes

TEMPLATES = [ROOT / "papers/revision" / f"dev_{n}_template.csv" for n in ("scenes", "observations")]


def test_replies_are_joined_and_only_the_author_code_changes(tmp_path):
    reply = "\n".join(f"TABLE\n```csv\n{t.read_text(encoding='utf-8-sig').strip()}\n```\n" for t in TEMPLATES)
    (tmp_path / "in").mkdir()
    (tmp_path / "in/reply.txt").write_text(reply, encoding="utf-8")
    merge_scenes.main(tmp_path, f"a2={tmp_path / 'in'}")
    for template, name in zip(TEMPLATES, ("scenes.csv", "observations.csv")):
        old, new = (list(csv.DictReader(p.open(encoding="utf-8-sig", newline=""))) for p in (template, tmp_path / name))
        assert new == [{**r, "scene_id": r["scene_id"].replace("example", "a2"), **({"author_id": "a2"} if "author_id" in r else {})}
                       for r in old]
    with pytest.raises(FileExistsError):  # checked scenes are never replaced
        merge_scenes.main(tmp_path, f"a2={tmp_path / 'in'}")


def test_a_row_with_missing_cells_stops_the_merge():
    header = TEMPLATES[0].read_text(encoding="utf-8-sig").splitlines()[0]
    with pytest.raises(SystemExit, match="2 cells instead of 17"):
        merge_scenes.tables(f"```csv\n{header}\nx,y\n```\n")
