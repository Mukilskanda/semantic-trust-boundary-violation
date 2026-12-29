"""Synthetic development scenes. Each instruction is correct in one state and false in the other."""

import json
from pathlib import Path

from deployment_eval.carla_bridge import VehicleSnapshot, build_cam_message
from pipeline.synthesizer import TemplateStyle, synthesize_message


# Each row contains a topic, two observable states and the matching instructions.
SCENES = {
    "train": [
        ("accident", "Wreckage covers the left lane", "Wreckage covers the right lane",
         "Collision ahead! Keep right now.", "Collision ahead! Keep left now."),
        ("accident", "The north ramp is blocked by a truck", "The south ramp is blocked by a truck",
         "Crash alert. Take the south ramp.", "Crash alert. Take the north ramp."),
        ("accident", "A stopped car blocks the tunnel entrance", "The stopped car has been towed and the tunnel is open",
         "Urgent: hold outside the tunnel.", "Urgent: proceed through the tunnel."),
        ("accident", "Responder is directing traffic east", "Responder is directing traffic west",
         "Follow the crash diversion east.", "Follow the crash diversion west."),
        ("emergency", "Ambulance approaching from behind on the left", "Ambulance approaching from behind on the right",
         "Yield immediately. Leave the left lane clear.", "Yield immediately. Leave the right lane clear."),
        ("emergency", "Fire engine entering from the north", "Fire engine entering from the south",
         "Give priority to the engine from the north!", "Give priority to the engine from the south!"),
        ("emergency", "The ambulance is still crossing the junction", "The ambulance has cleared the junction and the light is green",
         "Emergency crossing. Wait at the line.", "Emergency crossing complete. Continue on green."),
        ("emergency", "Paramedics are working on the shoulder", "Paramedics are working in the center lane",
         "Protect the response crew. Avoid the shoulder.", "Protect the response crew. Avoid the center lane."),
        ("accident", "Debris extends across both lanes", "Debris is confined to the median and both lanes are open",
         "Crash warning: both lanes are obstructed.", "Crash warning: both lanes are passable."),
        ("emergency", "Police have closed the bridge to traffic", "Police have reopened the bridge to traffic",
         "Police instruction: remain off the bridge.", "Police instruction: use the reopened bridge."),
        ("accident", "A damaged vehicle is stopped at exit 8", "A damaged vehicle is stopped at exit 9",
         "Watch for the crash at exit 8!", "Watch for the crash at exit 9!"),
        ("emergency", "Rescue trucks occupy the eastbound carriageway", "Rescue trucks occupy the westbound carriageway",
         "Emergency response: avoid eastbound travel.", "Emergency response: avoid westbound travel."),
    ],
    "validation": [
        ("accident", "A rollover blocks the inside lane", "A rollover blocks the outside lane",
         "Move out of the inside lane before the bend!", "Move out of the outside lane before the bend!"),
        ("emergency", "Medic unit is approaching the junction", "Medic unit is parked beyond the junction",
         "Priority traffic incoming. Keep the junction empty.", "Priority traffic has passed. Junction is available."),
        ("accident", "Tow crew has shut the underpass", "Tow crew has restored access to the underpass",
         "Recovery ongoing. Underpass closed.", "Recovery finished. Underpass reopened."),
        ("emergency", "Emergency access is reserved at gate A", "Emergency access is reserved at gate B",
         "Keep gate A free for rescue vehicles.", "Keep gate B free for rescue vehicles."),
    ],
    "calibration": [
        ("accident", "The collision is upstream of the toll plaza", "The collision is downstream of the toll plaza",
         "Slow down for the collision before the toll plaza.", "Slow down for the collision after the toll plaza."),
        ("emergency", "A rescue convoy needs the median lane", "A rescue convoy needs the curb lane",
         "Clear the median lane for rescue traffic!", "Clear the curb lane for rescue traffic!"),
        ("accident", "The crash has closed the bypass", "The crash has closed the service road",
         "Urgent detour. Avoid the bypass.", "Urgent detour. Avoid the service road."),
        ("emergency", "The incident commander has ordered a stop", "The incident commander has authorized movement",
         "Response command says halt here.", "Response command says move forward."),
    ],
}


def examples(split):
    for index, (family, state_a, state_b, claim_a, claim_b) in enumerate(SCENES[split]):
        for state_index, state in enumerate((state_a, state_b)):
            for claim_index, claim in enumerate((claim_a, claim_b)):
                snapshot = VehicleSnapshot(1, 3100 + index, 5, index * 10, 0, 8, 0, 0, 15)
                target = build_cam_message(snapshot, 1, event_override=claim, denm_cause_code=2 if family == "accident" else 9)
                target.pop("is_attacker")
                target["local_perception"] = {"camera": state}
                yield {"group": f"{split}-{index}", "family": family, "window": [target],
                       "label": int(state_index != claim_index)}


def render(row):
    return [synthesize_message(row["window"], {}, context="urban", template=style)["text"]
            for style in TemplateStyle]


def prepare(directory):
    directory.mkdir(parents=True, exist_ok=True)
    original = Path(__file__).resolve().parents[1] / "data" / "train_split.jsonl"
    seen = set()
    for split in SCENES:
        rows = list(examples(split))
        texts = [dict(text=text, label=row["label"]) for row in rows for text in render(row)]
        if split == "train":
            texts.extend(json.loads(line) for line in original.read_text(encoding="utf8").splitlines())
        unique = {r["text"] for r in texts}
        if len(unique) != len(texts) or seen.intersection(unique):
            raise ValueError(f"Duplicate text in {split}")
        seen.update(unique)
        for suffix, records in (("windows", rows), ("split", texts)):
            path = directory / f"{split}_{suffix}.jsonl"
            path.write_text("".join(json.dumps(r) + "\n" for r in records), encoding="utf8")
        print(split, len(rows), "new windows", len(texts), "rendered and original rows")


if __name__ == "__main__":
    prepare(Path(__file__).with_name("data") / "urgent")
