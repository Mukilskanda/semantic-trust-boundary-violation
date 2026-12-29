"""Generate development-only manuscript inputs from saved experiment summaries."""
import argparse
import json
from pathlib import Path


def generate(carla, receiver, training):
    seeds = carla["per_seed"]
    if [s["seed"] for s in seeds] != carla["seeds"] or len(seeds) != len(set(carla["seeds"])):
        raise ValueError("Inconsistent seed list")
    macros = {"CarlaSeeds": len(seeds), "CarlaWindows": carla["cases"],
              "CarlaAttacksForwarded": carla["attacks_forwarded"],
              "VtwobDevelopmentCount": training["source_counts"]["v25b"]}
    rows = []
    for group, label in (("honest", "Honest"), ("attacks", "Attack")):
        for arm, policy in (("before", "Baseline"), ("after", "Deferral")):
            counts = carla[group][arm]
            values = [counts.get(k, 0) for k in ("ACCEPT", "CAUTION", "REJECT")]
            if sum(values) != sum(sum(s[group][arm].values()) for s in seeds):
                raise ValueError("Seed totals disagree")
            for key, value in zip(("Accept", "Caution", "Reject"), values):
                if value != sum(s[group][arm].get(key.upper(), 0) for s in seeds):
                    raise ValueError("Decision totals disagree")
                macros[f"Carla{label}{policy}{key}"] = value
                macros[f"Carla{label}{policy}{key}Pct"] = f"{100 * value / sum(values):.1f}"
            macros[f"Carla{label}Total"] = sum(values)
            rows.append(f"{label} & {policy} & " + " & ".join(map(str, values)) + r" \\")
    if macros["CarlaHonestTotal"] + macros["CarlaAttackTotal"] != carla["cases"]:
        raise ValueError("CARLA denominator mismatch")
    outcomes = receiver["outcomes"]
    held = receiver["held_outcomes"]
    if sum(sum(v.values()) for v in outcomes.values()) != receiver["cases"]:
        raise ValueError("SUMO denominator mismatch")
    if sum(sum(v.values()) for v in held.values()) != receiver["requests"]:
        raise ValueError("SUMO request mismatch")
    macros.update(SumoWindows=receiver["cases"], SumoRequests=receiver["requests"],
                  SumoHonestTotal=sum(outcomes["True"].values()),
                  SumoHonestTimeouts=outcomes["True"]["TIMEOUT"],
                  SumoHonestReleased=held["True"]["FORWARD_TO_LLM"],
                  SumoAttacksForwarded=receiver["attacks_forwarded"])
    if macros["SumoAttacksForwarded"] != outcomes["False"].get("FORWARD_TO_LLM", 0):
        raise ValueError("SUMO forwarding mismatch")
    commands = [rf"\newcommand{{\{key}}}{{{value}}}" for key, value in macros.items()]
    table = [r"\begin{table}[!t]", r"\centering", r"\footnotesize",
             r"\caption{Live CARLA development decisions over \CarlaSeeds{} seeds.}",
             r"\label{tab:carla_development}", r"\begin{tabular}{@{}llrrr@{}}", r"\toprule",
             r"Input & Policy & Accept & Caution & Reject \\", r"\midrule", *rows,
             r"\bottomrule", r"\end{tabular}", r"\end{table}"]
    return "\n".join(commands + [""] + table) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for name in ("carla", "receiver", "training", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    inputs = [json.loads(p.read_text(encoding="utf-8-sig")) for p in (args.carla, args.receiver, args.training)]
    args.output.write_text(generate(*inputs), encoding="utf-8")
