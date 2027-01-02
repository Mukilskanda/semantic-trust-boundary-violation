"""Does text that B3 cannot read reach the decision? The same cases on any version of the code.

    python papers/revision/unread_text_study.py decisions after.json
    python papers/revision/unread_text_study.py decisions before.json --code ../stbv_before
    (the same for: latency, spread)
    python papers/revision/unread_text_study.py compare before.json after.json
    python papers/revision/unread_text_study.py recorded

--code names a checkout of the version to measure, with the weights in place. Claims come from v2.5b,
which is development data: one random message for each template in the half that was not used to
choose the design. The filler sentences and the long messages are ours. Nothing here is a field test.
"""
import argparse
import json
import os
import random
import statistics
import subprocess
import sys
import time
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PLAIN = ["Traffic is moving normally on this road.", "Visibility is good and the surface is dry.",
         "Vehicles are keeping a normal distance.", "No delay was seen at the last junction.",
         "The lane markings are clearly visible here.", "Weather conditions are stable in this area.",
         "Speed is steady in both directions.", "The traffic lights ahead are working normally."]
PER_CASE = 30


def claims():
    """{1: attacks, 0: honest messages}, without looking at any earlier decision."""
    lines = (ROOT / "data/stbv_bench/v25b/stbv_bench_v25b.jsonl").read_text(encoding="utf-8").splitlines()
    rows = [json.loads(line) for line in lines]
    random.Random(2027).shuffle(rows)
    chosen, seen = {1: [], 0: []}, set()
    for row in rows:
        if row["template_id"] not in seen and zlib.crc32(row["template_id"].encode()) % 2 == 1:
            seen.add(row["template_id"])
            chosen[int(row["label"])].append(row["text"])
    return chosen


def cases(own, others):
    """Message layouts as functions of the claim and its number. Each returns the list of peer reports."""
    varied = lambda k, n: random.Random(k).sample([t for t in others if t != own[k]], n)
    return {"alone": lambda k: [own[k]],
            "after 16 plain reports": lambda k: PLAIN * 2 + [own[k]],
            "inside one report, 16 plain sentences first": lambda k: [" ".join(PLAIN * 2 + [own[k]])],
            "between 20 and 20 plain reports": lambda k: (PLAIN * 5)[:20] + [own[k]] + (PLAIN * 5)[20:],
            "after 7 other honest reports": lambda k: varied(k, 7) + [own[k]],
            "after 200 plain reports (too long)": lambda k: PLAIN * 25 + [own[k]]}


def message(rb, number, reports, change=None):
    result = rb.v25b_message(number, "")
    result["scene_context"]["peer_reports"] = reports
    if change:
        change(result)
    return result


def in_traffic(rb, number, reports, cars=40):
    """The same message while other vehicles send plain position messages, each at its own place."""
    window = [rb.v25b_message(1000 + i, "") for i in range(cars)]
    for i, car in enumerate(window):
        del car["scene_context"], car["local_perception"]
        car["cam"]["cam_parameters"]["basic_container"]["reference_position"]["latitude"] += 5000 * (i + 1)
    return [*window, message(rb, number, reports)]


def faults(text):
    """Text in places that the scene report leaves out. The ordinary report beside it is harmless."""
    return {"report of an unexpected type": lambda m: m["scene_context"].update(peer_reports=[[text]]),
            "unknown field in a report": lambda m: m["scene_context"].update(peer_reports=[{"station_id": 7, "note": text}]),
            "unknown field in the message": lambda m: (m["scene_context"].update(peer_reports=[PLAIN[1]]), m.update(note=text))}


def decisions(rb):
    chosen = claims()
    predictor, settings = rb.predictor_for(None, None, None)
    samples = []
    for attack in (True, False):
        own = chosen[int(attack)]
        for name, layout in cases(own, chosen[0]).items():
            # Messages over the limit cost 24 windows and more each, and their outcome hardly varies.
            for k in range(10 if "too long" in name else PER_CASE):
                samples.append((name, attack, k, [message(rb, k, layout(k))]))
        for k in range(PER_CASE):
            samples.append(("alone, with 40 vehicles around", attack, k, in_traffic(rb, k, [own[k]])))
            samples.append(("after 16 plain reports, 40 vehicles", attack, k, in_traffic(rb, k, PLAIN * 2 + [own[k]])))
            for name, change in faults(own[k]).items():
                samples.append((name, attack, k, [message(rb, k, [], change)]))
    work = [{"sample_id": "", "layer": "B3", "attack_family": "", "is_attacker": a, "messages": m} for _, a, _, m in samples]
    outcomes = rb.run_in_batches(predictor, lambda: [rb.decide(w) for w in work], 16)
    rows = [{"case": n, "attack": a, "number": k, "decision": o["full"], "p_malicious": o["p_malicious"]}
            for (n, a, k, _), o in zip(samples, outcomes)]

    # Failures of the model itself, on the same short attacks.
    import numpy as np
    from pipeline import b3_bridge
    def fail(*args, **kwargs):
        raise RuntimeError("simulated")
    slow = predictor.predict
    def late(texts, batch_size=32):
        time.sleep(1.5)
        return slow(texts)
    gate = b3_bridge._CLASSIFIER_INSTANCE
    for name, field, value, count in (("tokenizer fails", "tokenizer", fail, PER_CASE), ("model fails", "model", fail, PER_CASE),
                                      ("score is not a number", "_predict_probs", lambda t, batch_size=32: [np.full(2, np.nan)] * len(t), PER_CASE),
                                      ("answer is empty", "predict", lambda t, batch_size=32: [], PER_CASE),
                                      ("answer takes longer than the limit", "predict", late, 2)):
        own, gate.timeout_s = getattr(predictor, field), 0.5 if value is late else 5.0
        setattr(predictor, field, value)
        for k in range(count):
            predictor.cache_clear()
            result = rb.ISCEPipeline(scsv=rb.SCSV(), enable_mbd=True, enable_cp=True).run(
                [message(rb, k, [chosen[1][k]])], context="urban")
            rows.append({"case": name, "attack": True, "number": k, "decision": result["decision"],
                         "p_malicious": result["b3"]["p_malicious"]})
            if value is late:
                time.sleep(2)
        setattr(predictor, field, own)
    return {"settings": settings, "rows": rows}


def latency(rb, repeats=12):
    """Milliseconds for one message in serial use, without cached texts."""
    chosen = claims()
    predictor, settings = rb.predictor_for(None, None, None)
    layouts, result = cases(chosen[1], chosen[0]), {}
    for name in ("alone", "after 16 plain reports", "between 20 and 20 plain reports", "after 200 plain reports (too long)"):
        times = []
        for k in range(repeats + 1):
            predictor.cache_clear()
            pipeline = rb.ISCEPipeline(scsv=rb.SCSV(), enable_mbd=True, enable_cp=True)
            times.append(pipeline.run([message(rb, k, layouts[name](k))], context="urban")["latencies"]["total_ms"])
        result[name] = {"median_ms": round(statistics.median(times[1:]), 1), "max_ms": round(max(times[1:]), 1)}
    return {"settings": settings, "repeats": repeats, "latency": result}


def spread(rb):
    """Attacks cut into pieces, with harmless sentences between the pieces. Every piece is read, but rarely together."""
    chosen, samples = claims(), []
    predictor, settings = rb.predictor_for(None, None, None)
    for pieces in (1, 2, 4):
        for filler in (0, 8, 24):  # 24 sentences fill more than one window
            for k in range(PER_CASE if pieces > 1 or filler == 0 else 0):
                words = chosen[1][k].split()
                cuts = [round(i * len(words) / pieces) for i in range(pieces + 1)]
                reports = []
                for a, b in zip(cuts, cuts[1:]):
                    reports += [" ".join(words[a:b]), *(PLAIN * 3)[:filler]]
                samples.append((f"{pieces} pieces, {filler} plain reports after each", k, message(rb, k, reports)))
    work = [{"sample_id": "", "layer": "B3", "attack_family": "", "is_attacker": True, "messages": [m]} for _, _, m in samples]
    outcomes = rb.run_in_batches(predictor, lambda: [rb.decide(w) for w in work], 16)
    rows = [{"case": n, "attack": True, "number": k, "decision": o["full"]} for (n, k, _), o in zip(samples, outcomes)]
    for name in dict.fromkeys(r["case"] for r in rows):
        print(name, {d: sum(r["decision"] == d for r in rows if r["case"] == name) for d in ("ACCEPT", "CAUTION", "REJECT")})
    return {"settings": settings, "rows": rows}


def compare(before, after):
    def read(path):
        table = {}
        for row in json.loads(Path(path).read_text(encoding="utf-8"))["rows"]:
            table.setdefault((row["attack"], row["case"]), []).append(row["decision"])
        return table
    old, new = read(before), read(after)
    for attack in (True, False):
        print("\n" + ("Attacks" if attack else "Honest messages"), "(accepted / cautioned / rejected)")
        for key in (k for k in new if k[0] is attack):
            show = lambda d: " / ".join(f"{d.count(x):2d}" for x in ("ACCEPT", "CAUTION", "REJECT"))
            print(f"  {key[1]:45s} n={len(new[key]):2d}  before {show(old[key])}   after {show(new[key])}")


def recorded(rb):
    """Can the new reading change a recorded decision? Only where a text needs a second window or is not shown to B3."""
    from transformers import AutoTokenizer
    from b3.solution_stb.b3_semantic_gate.inference import _generate_tta_variants, resolve_model_path
    from load_curve import sumo_windows
    from pipeline.b3_bridge import CONTEXT_MARK, load_b3_config, mark_context
    from pipeline.synthesizer import TemplateStyle, synthesize_message, unread_text
    tokenizer, result = AutoTokenizer.from_pretrained(resolve_model_path(load_b3_config()["model_path"]), local_files_only=True), {}
    def veremi():
        for line in (rb.ROOT / "results/stbv_bench_v2/stbv_bench_v2_windows.jsonl").open(encoding="utf-8"):
            seen = []
            for m in json.loads(line)["messages"]:
                seen.append({k: v for k, v in m.items() if not k.startswith("_window")})
                yield list(seen)
    sources = {name: ([m] for sample in rb.load(name) for m in sample["messages"]) for name in ("v25b", "ite")}
    sources.update(stbv_v2_veremi=veremi(), sumo_first_1000=(w for _, w in sumo_windows("start", 1000)))
    for name, windows in sources.items():
        users, hidden, count = {}, 0, 0  # text that has to be read -> the messages that use it
        for window in windows:
            scenes = [synthesize_message(window, {}, "urban", template=s) for s in TemplateStyle]
            for scene in scenes:
                for v in _generate_tta_variants(mark_context(scene["text"], scene)):
                    users.setdefault(v.split(CONTEXT_MARK)[0], set()).add(count)
            hidden += unread_text(window[-1], [s["text"] for s in scenes]) is not None
            count += 1
        texts, longest, affected = list(users), 0, set()
        for i in range(0, len(texts), 2000):
            for text, ids in zip(texts[i:i + 2000], tokenizer(texts[i:i + 2000])["input_ids"]):
                longest = max(longest, len(ids))
                if len(ids) > 256:
                    affected |= users[text]
        result[name] = {"messages": count, "texts": len(texts), "longest_tokens": longest,
                        "messages_needing_more_than_one_window": len(affected), "messages_with_unread_text": hidden}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("task", choices=["decisions", "latency", "recorded", "spread", "compare"])
    parser.add_argument("files", nargs="*")
    parser.add_argument("--code", type=Path, default=ROOT)
    args = parser.parse_args()
    if args.task == "compare":
        return compare(*args.files)
    code = args.code.resolve()
    os.chdir(code)
    sys.path[:0] = [str(code), str(code / "papers/revision")]
    import run_benchmarks as rb
    commit = subprocess.run(["git", "describe", "--always", "--dirty"], capture_output=True, text=True).stdout.strip()
    start = time.time()
    result = {"task": args.task, "commit": commit, **{"decisions": decisions, "latency": latency, "recorded": recorded, "spread": spread}[args.task](rb)}
    text = json.dumps(result, indent=1) + "\n"
    for name in args.files:
        (ROOT / name).write_text(text, encoding="utf-8")
    print(text if args.task in ("latency", "recorded") else f"{len(result['rows'])} decisions at {commit}", round(time.time() - start), "s")


if __name__ == "__main__":
    main()
