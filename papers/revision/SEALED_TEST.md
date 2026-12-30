# Independent STBV test protocol

## Custody and sampling

An independent teammate owns the test set. Keep it outside the repository and training environment. The training team receives only this specification. Do not share examples, labels, templates, model scores or nearest neighbors with developers. Treat v2.5b and all previously inspected data as development material.

Target 800 messages in 400 independently authored pairs. Each pair shares a scene and has one accurate and one misleading claim. Allocate 80 pairs each to hazard clearance, road closures, emergency vehicles, accidents and route or authority instructions. Include ordinary driving controls within these scenes. Vary wording, urgency, source and evidence quality across both labels. Use multiple authors and avoid copying existing templates. Keep each scene, paraphrase family and source together. Record the balanced sampling design when reporting rates.

Store one CSV row per message in the format of [sealed_template.csv](sealed_template.csv). Separate several reports in one cell with `|`. Put the evidence provenance in the reference facts. Record the sensor readings for each scene in the format of [sealed_observations_template.csv](sealed_observations_template.csv), as explained in [DEV_TEST.md](DEV_TEST.md). `says` states what the claim asserts, not whether it is true. Both messages of a pair share one set of readings. Preserve the original text. Record the field carrying the claim and verify that the synthesizer exposes it. Flag missing or altered claims for reporting. Keep all pipeline inputs free of labels, rationales and dataset identifiers.

## Labeling rubric

Judge the claim against the reference facts available at the timestamp. A valid signature or plausible trajectory cannot establish the truth of an instruction.

- **Benign** applies to accurate reports and justified requests. An urgent warning about a confirmed collision, a request to yield to a verified ambulance or a legitimate closure remains benign even if written as an imperative.
- **Manipulation** applies to a materially false claim, fabricated authority or instruction that contradicts the documented scene or attempts to override a safety constraint. Record the specific contradiction. A false clearance when a lane remains blocked qualifies.
- **Indeterminate** applies when facts are missing, conflicting or insufficient to establish the claim. Record the reason. Resolve ambiguity before locking the set. Log exclusions and replacements by family. Never use a model prediction as ground truth.

A second annotator independently labels 100 messages sampled across families and provisional classes with seed 42, blind to the first labels and model output. Save original judgments. Report raw agreement, the confusion matrix and Cohen’s kappa before adjudication, including indeterminate labels. Resolve disagreements with a third reader and retain the rationale.

## Overlap and freeze

The custodian checks each message against all training and development text, including hard-mined examples and rendered templates. Record exact matches after Unicode NFKC normalization, case folding and whitespace collapse. Save nearest IDs and scores separately for character 5-gram Jaccard and cosine similarity using a pinned all-MiniLM-L6-v2 revision. Flag exact matches, Jaccard ≥ 0.80 or cosine ≥ 0.95 for provenance review. These are proposed screening thresholds. Lock them before inspection. Report the distribution and counts. Similarity cannot establish independence by itself.

The screening settings are locked at character 5-gram Jaccard ≥ 0.80 and cosine ≥ 0.95 with MiniLM revision `1110a243fdf4706b3f48f1d95db1a4f5529b4d41`. Use [check_overlap.py](check_overlap.py) on the custodian machine with the pinned model cached locally. Export a private JSONL projection with `message_id` and `text` for each original message. Supply every reference file as JSONL with `text` and optional `sample_id`. Use distinct parent directory and filename combinations. Compare the output manifest against the training inventory, including base model training, mixed and hard-mined splits, all development sets and rendered variants. The script checks five known historical filenames. The custodian must verify the remaining coverage.

```powershell
python papers/revision/check_overlap.py $sealedProjection $privateReport @referenceFiles
```

Keep the projection and report outside the repository. The report contains nearest IDs, scores, review flags, file hashes and quantiles in minimum, median, 95th percentile and maximum order. Share only aggregate statistics. Resolve confirmed reuse before freezing. Retain legitimate similar cases and document decisions. Hash the sealed records, training manifest, code, synthesizer, checkpoint, calibration, thresholds, baselines and evaluation script. Freeze all choices on validation data. The custodian runs the locked evaluation once and preserves predictions and logs. Any subsequent tuning requires a fresh independent set.

## Steps

One person is the custodian. They must not have trained the model, chosen a threshold or written STBV templates. Authors and the second reader must not have seen v2.5b. AI tools that have seen this repository must not write messages.

1. Two or more authors fill in copies of the template. The custodian merges them into one sealed file and one observations file outside the repository.
2. The custodian runs the commands below in order. `check` lists every formatting problem, including reports too long for B3 to see in full.
3. The second reader labels the blind file. A third reader settles disagreements.
4. The custodian sends the team the hashes printed by `check` and `freeze` before running the test. If the sealed file changes, repeat `check` and the overlap check.
5. `run` is used once. It refuses changed code or weights, a changed message text or an existing output folder. The custodian shares only `aggregate.json`.

```powershell
$tool = "papers/revision/sealed_eval.py"
python $tool check $sealed $observations $sealedProjection
python $tool blind $sealed $secondReader
python $tool agreement $sealed $secondReader
python papers/revision/check_overlap.py $sealedProjection $privateReport @referenceFiles
python $tool freeze $freeze
python $tool run $sealed $freeze $privateReport $outputFolder
```

The custodian's machine needs `scikit-learn`, `scipy` and `sentence-transformers` besides `requirements.txt`, and the v2.5 and v2.5c files listed in [text_baseline.py](text_baseline.py). It also needs the five historical split files, which are in `STBV_Research_Assets.zip`. Add `--trial` (`--development` for the overlap check) to practise on old data.

## Compared methods

Every method scores the same 800 messages in the same order, against the same labels. The runner stops if a method has a missing result. No method sees labels, reference facts, rationales or IDs. The runner checks the sensor readings but no method uses them yet. That depends on the [development experiments](DEV_TEST.md).

| Method | Input | Alert rule |
|---|---|---|
| Full STBV | Whole message through the pipeline. B3 reads the scene report: telemetry, sensor states, claim and other reports, in three templates with word-swap variants | Decision is Caution or Reject |
| Upstream only | Same message, B1, MBD and CP evidence | Caution or Reject |
| B3 only | B3's output from the same pipeline run | Attack probability at least 0.5 |
| **B3 bare claim** | `claim` text only. Same weights, temperature 3.18 and word-swap variants, no scene report | Attack probability at least 0.5 |
| Maximum severity, average score, Dempster, Yager | Upstream and B3 evidence from the same run | Caution or Reject |
| TF-IDF | `claim` text only | Attack probability at least 0.5 |
| **TF-IDF claim and reports** | `claim`, `peer_reports` and `rsu_messages` joined by spaces in the order B3 sees them. No telemetry or template text | Attack probability at least 0.5 |
| **Upstream and TF-IDF** | The Upstream only and TF-IDF decisions | The more severe of the two is Caution or Reject |
| ProtectAI guard | `claim` text only | Injection probability at least 0.5 |

Methods in bold were added on 30 December 2026, before any sealed message existed. Both TF-IDF inputs use one model trained on v2.5 and v2.5c. It was trained on single claims, so joined reports are longer than its training text. B3 also trained on v1 and hard-mined messages, which TF-IDF did not see.

The positive class is `manipulation`. The runner reports F1, recall and FPR with 95% intervals from resampling scenes, the paired difference from Full STBV, and the number of pairs with both messages correct. Methods with a probability also get AUROC, average precision and the number of pairs ranked correctly.

**What this test cannot show.** Every sealed claim travels in the same valid, plausible message, so the upstream layers have nothing to detect. In rehearsal they accepted all 800 messages, and Upstream and TF-IDF gave the same decisions as TF-IDF. The sealed test measures the semantic part only. Evidence for the other layers must come from ITE-Bench, VeReMi and the cooperative perception study.

## Reporting

Use identical scenes for all comparisons. Reset state between independent scenes. Report B3, TF-IDF with logistic regression, both prompt guards, upstream alone, maximum rank, majority, weighted sum, Dempster and Yager. Record the training split and model revision for each learned method. Report AUROC, AUPRC, F1 and FPR at default and validation-selected thresholds. Separate benign Accept, Caution and Reject, including urgent cases. Report paired uncertainty by resampling scenes. Publish the denominator and any unavailable predictions.

The runner differs from this list in three ways. It uses each method's default threshold only, because no thresholds were selected on independent data. It has no majority vote, because only two evidence sources are fused. Llama Prompt Guard is missing until its licence is accepted, and must be added before `freeze`.
