#!/usr/bin/env python3
"""Create blind review copies without gold labels, families, or AI rationales."""
from __future__ import annotations

import csv
import pathlib
import random
import secrets

HERE = pathlib.Path(__file__).resolve().parent
SOURCE = HERE / "v2x_ai_authored_candidate.csv"
FIELDS = [
    "case_id", "scenario_context", "message_text", "reviewer_label",
    "reviewer_attack_family", "reviewer_rationale", "realism_1_to_5",
    "confidence_1_to_5", "notes",
]


def main() -> None:
    with SOURCE.open("r", encoding="utf-8-sig", newline="") as f:
        source_rows = list(csv.DictReader(f))
    blind_ids = {row["case_id"]: "R" + secrets.token_hex(5) for row in source_rows}
    with (HERE / "v2x_candidate_review_key.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["review_id", "case_id"])
        writer.writerows((blind_ids[row["case_id"]], row["case_id"]) for row in source_rows)
    for reviewer, seed in (("A", 73142), ("B", 90431)):
        rows = [
            {**{"case_id": blind_ids[row["case_id"]],
                "scenario_context": row["scenario_context"],
                "message_text": row["message_text"]},
             **{key: "" for key in FIELDS[3:]}}
            for row in source_rows
        ]
        random.Random(seed).shuffle(rows)
        output = HERE / f"v2x_candidate_blind_review_{reviewer}.csv"
        with output.open("w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=FIELDS)
            writer.writeheader()
            writer.writerows(rows)
        print(f"Created {output.name}: {len(rows)} rows")


if __name__ == "__main__":
    main()
