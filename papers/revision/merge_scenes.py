"""Join the unchanged replies of the AI models into the two files that dev_eval.py reads. See DEV_SCENE_PROMPT.md.

    python papers/revision/merge_scenes.py OUTPUT_FOLDER a1=REPLIES_FOLDER a2=REPLIES_FOLDER

Only the author code is replaced, in scene_id and author_id. No text is corrected.
"""
import csv
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(Path(__file__).resolve().parent)]

from dev_eval import COLUMNS, OBSERVATION_COLUMNS
from sealed_eval import outside


def tables(text):
    """Rows of every CSV block, as scenes and observations."""
    found = {tuple(COLUMNS): [], tuple(OBSERVATION_COLUMNS): []}
    for block in re.findall(r"^```\w*\n(.*?)^```", text, re.S | re.M):
        header, *rows = csv.reader(block.splitlines(), strict=True)
        if tuple(header) not in found:
            raise SystemExit(f"Unknown columns: {', '.join(header)}")
        for row in rows:
            if len(row) != len(header):
                raise SystemExit(f"{len(row)} cells instead of {len(header)}: {','.join(row)[:120]}")
            found[tuple(header)].append(dict(zip(header, row)))
    return found.values()


def recode(rows, code):
    for row in rows:
        row["scene_id"] = re.sub(r"^[^-]+", code, row["scene_id"])
        if "author_id" in row:
            row["author_id"] = code
    return rows


def main(output, *sources):
    output, scenes, observations = Path(output), [], []
    outside(output)
    for source in sources:
        code, folder = source.split("=", 1)
        files = sorted(Path(folder).glob("*.txt"))
        if not files:
            raise SystemExit(f"{folder}: no .txt files")
        for path in files:
            new = tables(path.read_text(encoding="utf-8-sig"))
            for target, rows in zip((scenes, observations), new):
                target += recode(rows, code)
                print(f"{code} {path.name}: {len(rows)} {'scenes' if target is scenes else 'readings'}")
    for name, columns, rows in (("scenes.csv", COLUMNS, scenes), ("observations.csv", OBSERVATION_COLUMNS, observations)):
        with (output / name).open("x", encoding="utf-8", newline="") as handle:  # never replaces checked scenes
            writer = csv.DictWriter(handle, columns)
            writer.writeheader()
            writer.writerows(rows)


if __name__ == "__main__":
    main(*sys.argv[1:])
