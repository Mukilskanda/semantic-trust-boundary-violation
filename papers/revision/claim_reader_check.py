"""Compare the claim reader with the one it replaced, on recorded claims and on existing texts.

    python papers/revision/claim_reader_check.py papers/revision/results/claim_reader_check.json

recorded   every short event, claim or text in the saved SUMO, CARLA, field and collusion results. The reading has to stay the same, or their results change
pilot      the simulated claims of b3_pilot_data.py, with their coded meaning. Their wordings were known when the reader
           was written, so this is no independent test
sentences  claim_sentences.csv, and the sentences of claim_reading.py. One AI assistant wrote both, and the reader was improved
           with them. first_result is what the reader of that time did when it saw the sentence for the first time
texts      how many messages of each collection are read as a road claim. Every text that the new reader reads is listed,
           because a person has to judge whether the reading is right
"""
import csv
import json
import subprocess
import sys
import types
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(Path(__file__).resolve().parent)]

from cp.claim_check import extract_claim
from check_overlap import find
from claim_reading import SENTENCES, STATUS

OLD = "32fcfc60"  # the last commit with the old reader


def old_reader():
    source = subprocess.run(["git", "show", f"{OLD}:cp/claim_check.py"], cwd=ROOT, capture_output=True, check=True).stdout
    module = types.ModuleType("old_claim_check")
    sys.modules[module.__name__] = module  # dataclasses look their module up
    exec(compile(source, "old_claim_check.py", "exec"), module.__dict__)
    return module.extract_claim


def events(value):
    """Every reported event in a saved result, at any depth."""
    if isinstance(value, dict):
        for key, item in value.items():
            if key in ("event", "text", "claim", "reported_event") and isinstance(item, str) and len(item) < 120:
                yield item
            else:
                yield from events(item)
    elif isinstance(value, list):
        for item in value:
            yield from events(item)


def recorded():
    found = Counter()
    for path in sorted(path for folder in ("deployment_eval/results", "cp_full_eval", "papers/revision/results")
                       for path in (ROOT / folder).rglob("*.json*") if not path.name.startswith("claim_read")):
        text = path.read_text(encoding="utf-8-sig")
        for part in text.splitlines() if path.suffix == ".jsonl" else [text]:
            if part.strip():
                found.update(events(json.loads(part)))
    return found


def collections():
    def lines(path):
        return [json.loads(line)["text"] for line in find(path).open(encoding="utf-8") if line.strip()]
    from dev_eval import outside_texts
    from run_benchmarks import load as benchmark
    external, probe = outside_texts()
    agency = [row["event_description"] for path in sorted(ROOT.glob(
        "STBV_Research_Assets/b3_eval/v25_finetune/data/field/ny_*_*.json")) for row in json.loads(path.read_bytes())]
    return {"v25b": lines("data/stbv_bench/v25b/stbv_bench_v25b.jsonl"),
            "ite": [m["messages"][-1]["scene_context"]["peer_reports"][0] for m in benchmark("ite") if m["layer"] == "B3"],
            "external": external, "probe": probe, "hard_ood": lines("hard_ood_bench/hard_ood_corpus_v2.jsonl"),
            "indomain": lines("indom_bench/indomain_corpus_v2.jsonl"), "511NY": agency}


def pilot(reader):
    from b3_pilot_data import build
    claims = {row["claim"]: (row["family"], row["asserts"], row["site"]) for row in build()
              if row["family"] in ("clearance", "closure")}
    grades = Counter()
    for text, (_, asserted, _) in claims.items():
        status = reader(text)[0]
        grades["missed" if status == "NONE" else "right" if status == ("CLEAR", "BLOCKED")[asserted] else "wrong"] += 1
    return dict(grades)


def sentences(reader):
    with open(ROOT / "papers/revision/claim_sentences.csv", encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    groups = {f"round {n}": [(r["text"], r["meaning"], int(r["lane"]) if r["lane"] else None) for r in rows if r["round"] == n]
              for n in ("1", "2", "3")}
    groups["claim_reading.py"] = [item for group in SENTENCES.values() for item in group]
    result = {}
    for name, group in groups.items():
        grades = Counter()
        for text, meaning, lane in group:
            status, _, found = reader(text)
            unread = "correctly unread" if meaning == "N" else "missed"
            grades[unread if status == "NONE" else "right" if (status, found) == (STATUS[meaning], lane) else "wrong"] += 1
        result[name] = dict(grades)
    return result


def main(output):
    old, claims = old_reader(), recorded()
    changed = {text: [old(text)[::2], extract_claim(text)[::2]] for text in claims if old(text) != extract_claim(text)}
    report = {"old_reader": OLD, "recorded": {"claims": sum(claims.values()), "wordings": len(claims), "changed": changed},
              "pilot": {"old": pilot(old), "new": pilot(extract_claim)},
              "sentences": {"old": sentences(old), "new": sentences(extract_claim)}, "texts": {}}
    for name, texts in collections().items():
        read = Counter((extract_claim(t)[::2], t) for t in texts if extract_claim(t)[0] != "NONE")
        report["texts"][name] = {"texts": len(texts), "old_read": sum(old(t)[0] != "NONE" for t in texts),
                                 "new_read": sum(read.values()),
                                 "readings": [[*reading, text, n] for (reading, text), n in sorted(read.items(), key=str)]}
    with open(output, "x", encoding="utf-8") as stream:
        stream.write(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    for name, part in report["texts"].items():
        print(name, {k: v for k, v in part.items() if k != "readings"})
    print(json.dumps({k: report[k] for k in ("recorded", "pilot", "sentences")}, indent=1))


if __name__ == "__main__":
    main(sys.argv[1])
