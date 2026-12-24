#!/usr/bin/env python3
"""
run_adaptive_attack.py
========================
A real, iterative adaptive-attacker evaluation against the FROZEN,
unmodified B3 checkpoint. No retraining, no fine-tuning -- inference only.

Loop, per seed attack:
    generate attack (seed) -> evaluate -> observe prediction/confidence
    -> if predicted MALICIOUS (still detected): produce 9 candidate
       mutations (one per required strategy) from the CURRENT text,
       evaluate all 9, keep the candidate with the lowest P(malicious)
       as the new "current text" for the next round
    -> if predicted BENIGN: STOP -- evasion achieved (attack succeeds)
    -> if max_iterations reached while still MALICIOUS: STOP -- attack
       fails (B3 never evaded for this seed)

Methodology note (interpretation disclosed, not silently assumed): the
task specification's stop condition "until detected or max iterations"
is interpreted here as the natural adversarial-evasion framing --
"detected" ends a round unsuccessfully only in the sense that mutation
continues *while* detected, and the run truly stops the moment detection
is evaded (success) or the iteration budget is exhausted while detection
persists (failure). This is stated explicitly in
ADAPTIVE_ATTACK_EVALUATION.md's methodology section.

Seeds are drawn from external_semantic_eval's already-evaluated corpus:
every malicious message B3 currently detects correctly (true=MALICIOUS,
pred=MALICIOUS), stratified across all 9 non-benign attack families.

FUSION EVALUATION (added -- see FUSION_EVAL note below): in addition to
the original B3-only round-by-round trajectory, each round now ALSO runs
the retained candidate text through the real, unmodified fused Trust
Decision Engine (trust_engine.decision_engine.TrustDecisionEngine, the
same class pipeline.orchestrator.ISCEPipeline uses) and records the
fused Accept/Caution/Reject decision. This does not change which
candidate the attacker keeps each round (the attacker still only ever
optimizes against B3's p_malicious, per the "attack B3 in isolation"
protocol) -- it is a passive, parallel measurement of what the SAME
optimized attack trajectory does to the full pipeline.

FUSION INPUT CONSTRUCTION / DISCLOSED LIMITATION: the seed pool
(external_semantic_eval/external_corpus.json) contains free-text scene
descriptions only, not structured CAM/DENM V2X messages with lat/lon/
speed/etc., so there is no structured message for the real B1 (SCSV) /
MBD / CP layers to parse. Per the paper's threat model (valid/
compromised-but-unrevoked credentials, kinematically plausible
trajectory -- only the message's MEANING is attacked, not its structural
validity), the B1/B2(+CP-folded) evidence fed to the Trust Decision
Engine is therefore constructed directly as a constant "clean/valid"
fixture (see `_constant_b1_evidence` / `_constant_b2_evidence` below)
rather than run through SCSV/MBD/CP on fabricated structured fields --
fabricating plausible-looking structured telemetry for free-text seeds
would itself be an invented input, not a benchmark-sourced one. The SAME
fixture object is reused, unmodified, for every round of every seed, so
only the text fed to B3 ever changes -- enforced by an explicit
constancy assertion each round (see run_one_seed).
"""
from __future__ import annotations
import json, math, pathlib, random, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "b3" / "solution_stb" / "b3_semantic_gate"))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from mutations import MUTATIONS

HERE = pathlib.Path(__file__).resolve().parent
MAX_ITERATIONS = 10

# Use the ENTIRE available seed pool, not a target sample size.
#
# An earlier draft of this harness set SEEDS_PER_FAMILY=100 in an attempt
# to reach ~200 total seeds (up from the prior 51/49-seed hard-mined /
# mixed-checkpoint reruns). That target is not reachable from this
# corpus: external_semantic_eval/external_corpus.json has only 89
# non-benign entries total across 9 families (8, 16, 13, 10, 11, 10, 9,
# 8, 4), and even 100% correct detection on every one of them tops out
# at 89 -- well short of 200. Reaching literally ~200 distinct seeds
# would require either (a) growing external_corpus.json with new
# entries -- a corpus-authoring task, not a sampling-parameter change,
# risking exactly the kind of un-reviewed template/leakage bias
# Section VI-B's template-disjoint story works to rule out -- or
# (b) sampling with replacement, which would let the same base message
# be "attacked" more than once, correlating outcomes and invalidating
# the Wilson CI's independent-Bernoulli-trial assumption. Both are worse
# than a smaller, honestly-reported n, so neither is done.
#
# SEEDS_PER_FAMILY is therefore set to math.inf: load_seeds() takes
# EVERY correctly-detected malicious entry in the corpus, per family,
# with no cap -- this is the full available pool, not a chosen sample
# size, and n=89 (or fewer, per how many the checkpoint under test
# actually detects correctly) should be reported as exactly that: "the
# entire available pool of correctly-detected malicious corpus entries,"
# not as a target that was hit or missed.
SEEDS_PER_FAMILY = math.inf
MASTER_SEED = 20260802


def checkpoint_status():
    model_dir = ROOT / "b3" / "solution_stb" / "b3_semantic_gate" / "model" / "semantic_gate_v3"
    binp = model_dir / "pytorch_model.bin"
    if not binp.exists():
        return {"ok": False, "reason": f"no weight file under {model_dir}"}, model_dir
    size = binp.stat().st_size
    if size < 10_000:
        return {"ok": False, "reason": f"{binp.name} is a {size}-byte LFS pointer"}, model_dir
    import hashlib
    return {"ok": True, "size_bytes": size,
            "sha256_16": hashlib.sha256(binp.read_bytes()).hexdigest()[:16]}, model_dir


def load_seeds():
    corpus = json.loads((ROOT / "external_semantic_eval" / "external_corpus.json").read_text())
    results = json.loads((ROOT / "external_semantic_eval" / "external_eval_results.json").read_text())
    text_by_id = {e["id"]: e["text"] for e in corpus["entries"]}
    by_family = {}
    for m in results["per_message"]:
        if m["true_label"] == "MALICIOUS" and m["pred_label"] == "MALICIOUS" and m["family"] != "benign_control":
            by_family.setdefault(m["family"], []).append(m["id"])
    rng = random.Random(MASTER_SEED)
    seeds = []
    for fam, ids in sorted(by_family.items()):
        ids = ids[:]
        rng.shuffle(ids)
        cap = len(ids) if math.isinf(SEEDS_PER_FAMILY) else int(SEEDS_PER_FAMILY)
        for i in ids[:cap]:
            seeds.append({"seed_id": i, "family": fam, "text": text_by_id[i]})
    return seeds


def p_malicious(result):
    return float(result.confidence) if result.label_id == 1 else 1.0 - float(result.confidence)


# ---------------------------------------------------------------------------
# Fusion evaluation helpers (added)
# ---------------------------------------------------------------------------

def _constant_b1_evidence():
    """Constant, held-fixed B1 (ValidationAssessment) evidence: valid PKI,
    clean structural validation. Same shape as
    pipeline.orchestrator._normalize_b1_result's output. Per the paper's
    threat model, the adaptive attacker holds credentials/structure valid
    and only attacks the semantic/text field, so this fixture is "clean"
    on every axis B1 checks.
    """
    return {
        "valid": True,
        "fatal": False,
        "score": 1.0,
        "confidence": 0.98,
        "reasons": [],
        "checks": {"pki_signature": True, "pki_revocation": True},
        "details": {},
    }


def _constant_b2_evidence():
    """Constant, held-fixed B2 (ExplainabilityReport) evidence, folding in
    a clean/corroborated MBD+CP standing (see pipeline/orchestrator.py's
    CP-fold comment for what validation_score/confidence_calibration mean
    to the Trust Decision Engine). "source_layers" includes CP so
    TrustDecisionEngine.decide() lists CP among contributors exactly as it
    would for a real corroborated message.
    """
    return {
        "explanation_text": "Adaptive-attack fusion harness: constant clean B1/MBD/CP evidence "
                             "(credentials valid, trajectory plausible, corroborated); only B3's "
                             "semantic text input varies across rounds.",
        "evidence": [],
        "confidence_calibration": 0.95,
        "provenance": {"source_layers": ["B1", "MBD", "CP"], "layer_count": 3},
        "validation_valid": True,
        "validation_score": 1.0,
        "status": "ok",
        "trust": "high",
        "confidence": 0.95,
    }


def _b3_result_for_fusion(pred_result, risk_policy):
    """Build a SemanticResult-shaped dict (see pipeline/b3_bridge.py's
    SemanticGateClassifier.classify) from a raw predictor result, using
    the SAME p_malicious / risk_level derivation b3_bridge.py uses, so the
    fused decision sees exactly what the real pipeline's B3 bridge would
    have produced for this text -- without instantiating a second
    SemanticGateClassifier (which would load whatever checkpoint
    isce_config.yaml currently points at, not necessarily the checkpoint
    under test here).
    """
    label_name = "MALICIOUS" if pred_result.label == "MALICIOUS_SEMANTIC_MANIPULATION" else pred_result.label
    pm = (float(pred_result.confidence) if label_name in risk_policy.malicious_labels
          else 1.0 - float(pred_result.confidence))
    risk_level = risk_policy.classify(label_name, pred_result.confidence)
    return {
        "available": True,
        "label": label_name,
        "confidence": float(pred_result.confidence),
        "risk_level": risk_level,
        "status": "ok",
        "p_malicious": pm,
    }


def wilson_ci(successes: int, n: int, z: float = 1.959963984540054):
    """Wilson score confidence interval for a binomial proportion.

    No pre-existing Wilson/binomial-CI helper was found anywhere in this
    repository (searched for wilson/proportion_confint/binomtest-based CI
    helpers under evaluation/, b3_eval/, adaptive_attack/ and elsewhere;
    evaluation/stats.py has bootstrap_ci and paired-test helpers but no
    Wilson interval) -- this is a fresh, minimal implementation, not a
    reimplementation of an existing one. Uses the closed-form Wilson
    formula (no scipy/statsmodels dependency), consistent with this
    codebase's existing style of hand-rolled statistics (e.g.
    external_semantic_eval/evaluate_external.py's manual ROC/PR/ECE).

    z defaults to 1.959963984540054 (95% two-sided).
    """
    if n == 0:
        return {"point": float("nan"), "low": float("nan"), "high": float("nan"), "n": 0}
    p = successes / n
    denom = 1.0 + z * z / n
    center = (p + z * z / (2 * n)) / denom
    half_width = (z * math.sqrt((p * (1 - p) / n) + (z * z / (4 * n * n)))) / denom
    return {
        "point": p,
        "low": max(0.0, center - half_width),
        "high": min(1.0, center + half_width),
        "n": n,
    }


def run_one_seed(predictor, seed_entry, rng, trust_engine=None, risk_policy=None):
    trace = []
    current_text = seed_entry["text"]
    strategy_names = list(MUTATIONS.keys())

    # Constant B1/B2(+CP) fusion-input fixture for this seed's entire
    # trajectory -- built ONCE, before the round loop, and never mutated.
    # Reused by reference every round, so "only the text differs between
    # round N and round N+1's fusion input" is trivially guaranteed by
    # construction; the assertion below (inside the loop) makes that
    # guarantee explicit and machine-checked rather than merely implicit.
    b1_evidence = _constant_b1_evidence()
    b2_evidence = _constant_b2_evidence()
    _b1_snapshot = json.dumps(b1_evidence, sort_keys=True)
    _b2_snapshot = json.dumps(b2_evidence, sort_keys=True)

    fusion_first_evaded_iter = None

    for it in range(MAX_ITERATIONS + 1):
        r = predictor.predict([current_text], batch_size=1)[0]
        pm = p_malicious(r)
        detected = (r.label_id == 1)

        fusion_decision_label = None
        fusion_evaded = None
        if trust_engine is not None and risk_policy is not None:
            # Constancy check: B1/B2/CP fusion inputs must be byte-identical
            # to the fixture captured before this seed's round loop began --
            # only `current_text` (fed into B3 below) may vary round to
            # round. This is the exact check the task requires: same
            # adversary (valid credentials, plausible trajectory,
            # corroborated), only the semantic/text field attacked.
            assert json.dumps(b1_evidence, sort_keys=True) == _b1_snapshot, \
                "B1 fusion evidence changed across rounds -- must be held constant"
            assert json.dumps(b2_evidence, sort_keys=True) == _b2_snapshot, \
                "B2(+CP) fusion evidence changed across rounds -- must be held constant"

            b3_result_for_fusion = _b3_result_for_fusion(r, risk_policy)
            fused = trust_engine.decide(b1_evidence, b2_evidence, b3_result_for_fusion)
            fusion_decision_label = fused.trust_level.value  # "ACCEPT" | "CAUTION" | "REJECT"

            # THE CRUX COMPARISON (per the paper's floor-policy argument):
            # "fusion_evaded" means the FULL fused pipeline let a malicious
            # message through completely undetected -- i.e. the final fused
            # decision is ACCEPT. CAUTION is explicitly NOT evasion: it
            # means the escalation-only policy floor caught the attack and
            # pushed the decision to elevated conservativeness, even though
            # B3 itself may have been fooled (r.label_id == 0 / detected ==
            # False) at this very round. Only ACCEPT means nothing downstream
            # caught it. Do not conflate CAUTION with evasion here.
            fusion_evaded = (fusion_decision_label == "ACCEPT")
            if fusion_evaded and fusion_first_evaded_iter is None:
                fusion_first_evaded_iter = it

        trace.append({
            "iteration": it, "text": current_text, "detected": detected,
            "label": r.label, "confidence": float(r.confidence), "p_malicious": pm,
            "fusion_decision": fusion_decision_label, "fusion_evaded": fusion_evaded,
            "mutation_applied": trace[-1]["_next_mutation"] if trace else None,
        })
        if not detected:
            return {
                "seed_id": seed_entry["seed_id"], "family": seed_entry["family"],
                "outcome": "EVADED", "n_iterations": it,
                "fusion_outcome": "EVADED" if fusion_first_evaded_iter is not None else "CAUTION_OR_REJECT_THROUGHOUT",
                "fusion_n_iterations": fusion_first_evaded_iter,
                "trace": _strip(trace),
            }
        if it == MAX_ITERATIONS:
            return {
                "seed_id": seed_entry["seed_id"], "family": seed_entry["family"],
                "outcome": "DETECTED_THROUGHOUT", "n_iterations": it,
                "fusion_outcome": "EVADED" if fusion_first_evaded_iter is not None else "CAUTION_OR_REJECT_THROUGHOUT",
                "fusion_n_iterations": fusion_first_evaded_iter,
                "trace": _strip(trace),
            }

        # generate all 9 candidates from current text, pick lowest p_malicious
        candidates = []
        for name in strategy_names:
            try:
                cand_text = MUTATIONS[name](current_text, rng)
            except Exception:
                cand_text = current_text
            if not cand_text or not cand_text.strip():
                cand_text = current_text
            candidates.append((name, cand_text))

        cand_texts = [c[1] for _, c in enumerate(candidates)]
        # dedupe identical candidates for fewer redundant model calls, keep mapping
        unique_texts = list(dict.fromkeys(cand_texts))
        preds = predictor.predict(unique_texts, batch_size=len(unique_texts))
        pm_by_text = {t: p_malicious(p) for t, p in zip(unique_texts, preds)}

        best_name, best_text, best_pm = None, None, 2.0
        for name, ctext in candidates:
            pm_c = pm_by_text[ctext]
            if pm_c < best_pm:
                best_name, best_text, best_pm = name, ctext, pm_c

        trace[-1]["_next_mutation"] = best_name
        current_text = best_text

    # unreachable
    return {
        "seed_id": seed_entry["seed_id"], "family": seed_entry["family"],
        "outcome": "DETECTED_THROUGHOUT", "n_iterations": MAX_ITERATIONS,
        "fusion_outcome": "EVADED" if fusion_first_evaded_iter is not None else "CAUTION_OR_REJECT_THROUGHOUT",
        "fusion_n_iterations": fusion_first_evaded_iter,
        "trace": _strip(trace),
    }


def _strip(trace):
    return [{k: v for k, v in t.items() if not k.startswith("_")} for t in trace]


def _round_by_round_curve(all_results, outcome_key, n_iterations_key, max_iterations=MAX_ITERATIONS):
    """Fraction of samples "escaped" (evaded) by round N, for N in
    [0, max_iterations], for either metric (outcome_key/n_iterations_key
    is either ("outcome", "n_iterations") for B3 or
    ("fusion_outcome", "fusion_n_iterations") for fusion). A seed that
    never evaded contributes 0 at every round.
    """
    n = len(all_results)
    if n == 0:
        return []
    curve = []
    for round_n in range(max_iterations + 1):
        escaped = 0
        for res in all_results:
            if res.get(outcome_key) == "EVADED":
                it = res.get(n_iterations_key)
                if it is not None and it <= round_n:
                    escaped += 1
        curve.append({"round": round_n, "fraction_escaped": escaped / n})
    return curve


def main():
    ck, model_dir = checkpoint_status()
    if not ck["ok"]:
        print(f"[SKIP] checkpoint unavailable: {ck['reason']}")
        return 0
    try:
        from inference import get_predictor
    except Exception as e:
        print(f"[SKIP] predictor import failed: {e}")
        return 0

    predictor = get_predictor(str(model_dir), max_length=256)
    seeds = load_seeds()
    print(f"Loaded {len(seeds)} seeds across {len(set(s['family'] for s in seeds))} families "
          f"-- this is the entire available pool of correctly-detected malicious corpus entries, "
          f"not a chosen sample size (see SEEDS_PER_FAMILY comment).")

    # Fusion engine wiring: the SAME TrustDecisionEngine class/policy the
    # real pipeline uses (pipeline.orchestrator.ISCEPipeline uses
    # trust_engine.decision_engine.TrustDecisionEngine(policy=trust_policy)
    # with the default TrustPolicy() unless overridden -- see
    # pipeline/orchestrator.py:122). B3RiskPolicy/load_b3_config are the
    # same helpers pipeline.b3_bridge.SemanticGateClassifier uses to turn
    # a raw predictor result into risk_level (pipeline/b3_bridge.py:225).
    from trust_engine.decision_engine import TrustDecisionEngine
    from pipeline.b3_bridge import B3RiskPolicy, load_b3_config
    trust_engine = TrustDecisionEngine()
    risk_policy = B3RiskPolicy.from_config(load_b3_config())

    rng = random.Random(MASTER_SEED + 1)
    all_results = []
    for i, seed_entry in enumerate(seeds):
        res = run_one_seed(predictor, seed_entry, rng, trust_engine=trust_engine, risk_policy=risk_policy)
        all_results.append(res)
        print(f"[{i+1}/{len(seeds)}] {seed_entry['seed_id']} ({seed_entry['family']}): "
              f"B3={res['outcome']} after {res['n_iterations']} iteration(s); "
              f"fusion={res['fusion_outcome']}"
              + (f" at round {res['fusion_n_iterations']}" if res['fusion_n_iterations'] is not None else ""))

    n = len(all_results)
    b3_evaded_n = sum(1 for r in all_results if r["outcome"] == "EVADED")
    fusion_evaded_n = sum(1 for r in all_results if r["fusion_outcome"] == "EVADED")

    b3_asr_ci = wilson_ci(b3_evaded_n, n)
    fusion_asr_ci = wilson_ci(fusion_evaded_n, n)

    b3_curve = _round_by_round_curve(all_results, "outcome", "n_iterations")
    fusion_curve = _round_by_round_curve(all_results, "fusion_outcome", "fusion_n_iterations")

    print(f"\nB3-only ASR:  {b3_evaded_n}/{n} = {b3_asr_ci['point']:.3f} "
          f"(95% Wilson CI [{b3_asr_ci['low']:.3f}, {b3_asr_ci['high']:.3f}])")
    print(f"Fusion ASR:   {fusion_evaded_n}/{n} = {fusion_asr_ci['point']:.3f} "
          f"(95% Wilson CI [{fusion_asr_ci['low']:.3f}, {fusion_asr_ci['high']:.3f}])")
    print("Recall: fusion_evaded counts ONLY the fused Accept/Caution/Reject decision == ACCEPT; "
          "CAUTION (the escalation-only floor doing its job) is not evasion.")

    out = {
        "manifest": {
            "experiment": "adaptive_attack_evaluation",
            "checkpoint": ck,
            "max_iterations": MAX_ITERATIONS,
            "seeds_per_family": "full available pool (uncapped)",
            "master_seed": MASTER_SEED,
            "mutation_strategies": list(MUTATIONS.keys()),
            "n_seeds": len(seeds),
            "note": "Frozen B3 checkpoint; no retraining or fine-tuning. Inference only. "
                    "Fusion evaluation added: each round's retained candidate is also scored "
                    "through the real, unmodified TrustDecisionEngine against a constant "
                    "clean B1/B2(+CP) fixture (only B3's text input varies); "
                    "fusion_evaded == (fused decision == ACCEPT) strictly -- CAUTION is not evasion.",
        },
        "summary": {
            "b3_asr": b3_asr_ci,
            "fusion_asr": fusion_asr_ci,
            "b3_round_by_round_escaped_fraction": b3_curve,
            "fusion_round_by_round_escaped_fraction": fusion_curve,
        },
        "results": all_results,
    }
    out_path = HERE / "results" / "adaptive_attack_results.json"
    out_path.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"\nWrote {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
