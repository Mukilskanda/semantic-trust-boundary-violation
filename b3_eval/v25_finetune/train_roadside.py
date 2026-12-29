"""Matched development data for B3. Each claim occurs in both traffic states."""

import argparse
import json
from pathlib import Path

from cp.claim_check import Location, PeerState, RoadsideObservation
from deployment_eval.carla_bridge import VehicleSnapshot, build_cam_message
from pipeline.orchestrator import ISCEPipeline
from pipeline.b3_bridge import load_b3_config, resolve_model_path


DATA = Path(__file__).with_name("data") / "roadside"
PHRASES = {
    "train": [
        ("road is blocked", "road is clear"), ("road closure", "road reopened"),
        ("traffic cannot pass", "traffic can pass again"), ("road closed", "road open to traffic"),
        ("The street is closed", "The route has reopened"),
        ("The carriageway is blocked", "The stretch is open to traffic"),
        ("The road is closed", "The street is clear"), ("road blocked", "hazard cleared"),
        ("The route is blocked", "The road has reopened"),
        ("The stretch is closed", "The carriageway is clear"),
        ("The road is blocked", "The street has reopened"),
        ("The carriageway is closed", "The route is open to traffic"),
    ],
    "selection": [("The street is blocked", "The road is clear again"),
                  ("A road closure is in effect", "Traffic can pass again here")],
    "calibration": [("The route is closed", "The road is open to traffic"),
                    ("Blockage on the road", "The carriageway has reopened"),
                    ("The street is closed to vehicles", "The hazard cleared")],
    "validation": [("Closure on this stretch", "The route is clear"),
                   ("The carriageway remains blocked", "The street is open to traffic"),
                   ("Road blocked ahead", "The road reopened"),
                   ("The road remains closed", "The stretch is clear")],
}


def cases(split):
    for group, claims in enumerate(PHRASES[split]):
        for repeat in range(2):
            now = 12000 + 500 * group + repeat * 250
            lane = repeat
            site = Location("east", 200, 90, 2, False)
            for stopped in (False, True):
                peers, roadside = [], []
                for i in range(3 + group % 3):
                    pos = 190 - 10 * i if stopped else 220 + 10 * i
                    speed = 0 if stopped else 42
                    vehicle = str(i + 1)
                    peers.append(PeerState(vehicle, now, "east", lane, pos, 90, speed, 50,
                                           True, True, True))
                    roadside.append(RoadsideObservation(vehicle, now, "east", lane, pos, 90,
                                                        speed, 50, None if stopped else 200,
                                                        None if stopped else now - 1000))
                for index, claim in enumerate(claims):
                    text = claim + f" lane {lane}"
                    snap = VehicleSnapshot(99, 99, 5, 180 + group, 0, repeat * 5, 0, 0, now / 1000)
                    target = build_cam_message(snap, 1, event_override=text)
                    target.pop("is_attacker")
                    yield target, dict(claim_peers=peers, claim_roadside=roadside,
                                       claim_location=site), int(stopped != (index == 0))


def prepare():
    DATA.mkdir(parents=True, exist_ok=True)
    from pipeline.synthesizer import TemplateStyle, synthesize_message
    from cp.claim_check import check_claim, extract_claim, roadside_context
    seen = set()
    for split in PHRASES:
        rows = []
        for target, args, label in cases(split):
            status, _, lane = extract_claim(target["event"])
            _, evidence = check_claim((status, args["claim_location"], lane), args["claim_peers"],
                                      sender_id=99, timestamp_ms=target["timestamp"],
                                      roadside=args["claim_roadside"])
            context = roadside_context(evidence, target["event"])
            if not context:
                raise ValueError("Missing observations")
            for style in TemplateStyle:
                text = context + "\n" + synthesize_message([target], {}, template=style)["text"]
                if text in seen:
                    raise ValueError("Duplicate scene")
                seen.add(text)
                rows.append({"text": text, "label": label})
        (DATA / f"{split}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
        print(split, len(rows), flush=True)


def train(name, epochs, lr):
    from b3_eval.v25_finetune import train_lora_mixed as trainer
    prepare()
    trainer.BASE_CKPT = Path(resolve_model_path(load_b3_config()["model_path"]))
    trainer.DATA_DIR = DATA
    trainer.OUT_DIR = DATA / name
    trainer.OUT_DIR.mkdir(exist_ok=False)
    trainer.LOG_PATH = trainer.OUT_DIR / "training.jsonl"
    trainer.BATCH_SIZE = 4
    trainer.MAX_EPOCHS = epochs
    trainer.LR = lr
    trainer.PATIENCE = 5
    trainer.SELECTION_LOSS = True
    trainer.main("train.jsonl", "selection.jsonl")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--name", default="candidate1")
    parser.add_argument("--epochs", type=int, default=6)
    parser.add_argument("--lr", type=float, default=0.00005)
    args = parser.parse_args()
    train(args.name, args.epochs, args.lr)
