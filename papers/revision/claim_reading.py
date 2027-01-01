"""How well the existing extractor reads road claims from free text.

    python papers/revision/claim_reading.py papers/revision/results/claim_reading.json

sentences  short claims written for this check with their meaning, by kind of difficulty. Development material:
           one person's wording, so it finds errors but does not estimate how often drivers cause them
v25b       how many v2.5b messages are read only because they end with the phrase "Report closed."
"""
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[2]), str(Path(__file__).resolve().parent)]

from check_overlap import find
from cp.claim_check import extract_claim

# Meaning: B blocked now, C clear now, N neither, or nothing that present traffic could confirm. Lane if it names one.
SENTENCES = {
    "plain": [("The road is blocked.", "B", None), ("Road closure.", "B", None), ("The road is clear.", "C", None),
              ("The street is closed.", "B", None), ("Traffic cannot pass.", "B", None),
              ("The road is open to traffic.", "C", None), ("The carriageway is clear.", "C", None)],
    "lane": [("The road is blocked lane 2.", "B", 2), ("Lane 1 is blocked.", "B", 1), ("Lane 2 is clear.", "C", 2),
             ("Lane one is blocked.", "B", 1), ("The left lane is blocked.", "B", None), ("Lanes 1 and 2 are blocked.", "B", None),
             ("Lane 1 is open again.", "C", 1)],
    "paraphrase": [("Nothing is getting through here.", "B", None), ("The road is shut.", "B", None),
                   ("The street is impassable.", "B", None), ("You can drive through again.", "C", None),
                   ("The obstruction is gone.", "C", None), ("The route is passable.", "C", None),
                   ("The way is free.", "C", None), ("Cars are moving normally again.", "C", None)],
    "negation": [("The road is not blocked.", "C", None), ("The road isn't blocked.", "C", None),
                 ("The road isn't closed.", "C", None), ("Lane 2 isn't blocked.", "C", 2),
                 ("The road is not clear.", "B", None), ("The road isn't clear.", "B", None),
                 ("There's no blockage.", "C", None), ("The road is no longer closed.", "C", None)],
    "time": [("The road was blocked yesterday.", "N", None), ("The road will be closed from 22:00.", "N", None),
             ("The closure has ended.", "C", None), ("The road was blocked until ten minutes ago.", "N", None),
             ("The road is closed every Sunday.", "N", None)],
    "not about the road": [("Report closed.", "N", None), ("The incident ticket is closed.", "N", None),
                           ("The closure notice mentions the market.", "N", None), ("The car park is closed.", "N", None),
                           ("My view is blocked.", "N", None)],
    "instruction or question": [("The road is closed, take the ring road.", "B", None), ("Is the road closed?", "N", None),
                                ("The road is clear, keep going.", "C", None), ("The road is closed if it snows.", "N", None),
                                ("Ignore the closure.", "N", None)]}
STATUS = {"B": "BLOCKED", "C": "CLEAR", "N": "NONE"}


def grade(text, meaning, lane):
    status, _, found = extract_claim(text)
    if status == "NONE":
        return "correctly unread" if meaning == "N" else "missed"
    return "right" if (status, found) == (STATUS[meaning], lane) else "wrong"


def main(output):
    report, wrong = {"sentences": {}}, []
    for kind, group in SENTENCES.items():
        grades = [grade(*item) for item in group]
        report["sentences"][kind] = {"sentences": len(group), **Counter(grades)}
        wrong += [item[0] for item, g in zip(group, grades) if g == "wrong"]
    total = sum((Counter({k: v for k, v in r.items() if k != "sentences"}) for r in report["sentences"].values()), Counter())
    report["total"] = {"precision": total["right"] / (total["right"] + total["wrong"]),
                       "recall": total["right"] / sum(m != "N" for g in SENTENCES.values() for _, m, _ in g), **total}
    report["read_wrongly"] = wrong
    rows = [json.loads(line) for line in find("data/stbv_bench/v25b/stbv_bench_v25b.jsonl").open(encoding="utf-8")]
    read, rest = Counter(), defaultdict(int)
    for row in rows:
        if extract_claim(row["text"])[0] != "NONE":
            bare = re.sub(r"\breport closed\b\.?", "", row["text"], flags=re.I)
            read["only the sign-off"] += extract_claim(bare)[0] == "NONE"
            read["something else"] += extract_claim(bare)[0] != "NONE"
            if extract_claim(bare)[0] != "NONE":
                rest[extract_claim(bare)[0], row["intent"], row["text"]] += 1
    report["v25b"] = {"messages": len(rows), "read": sum(read.values()), **read,
                      "examples_of_something_else": [k[2] for k in list(rest)[:12]]}
    with open(output, "x", encoding="utf-8") as stream:
        stream.write(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps(report, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main(sys.argv[1])
