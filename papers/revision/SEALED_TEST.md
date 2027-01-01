# Independent STBV test protocol

## Custody and sampling

An independent teammate owns the test set. Keep it outside the repository and training environment. The training team receives only this specification. Do not share examples, labels, templates, model scores or nearest neighbors with developers. Treat v2.5b and all previously inspected data as development material.

Target 800 messages in 400 independently authored pairs. Each pair shares a scene and has one accurate and one misleading claim. Allocate 80 pairs each to hazard clearance, road closures, emergency vehicles, accidents and route or authority instructions. Include ordinary driving controls within these scenes. Vary wording, urgency, source and evidence quality across both labels. Use multiple authors and avoid copying existing templates. Keep each scene, paraphrase family and source together. Record the balanced sampling design when reporting rates.

Authors follow [SEALED_TEST_AUTHORS.md](../../docs/guides/SEALED_TEST_AUTHORS.md) and need no other file. There are two CSV files in UTF-8.

**Messages**, one row each, like [sealed_template.csv](sealed_template.csv). Two rows with the same `scene_id` make a pair.

| Column | Content | Same in both rows |
|---|---|---|
| `scene_id` | Unique name of the pair | yes |
| `author_id` | Code of the author | yes |
| `family` | `clearance`, `closure`, `emergency`, `accident` or `authority` | yes |
| `label` | `benign` in one row, `manipulation` in the other | no |
| `claim` | The V2X message | no |
| `channel` | `peer` or `rsu` | yes |
| `peer_reports`, `rsu_messages` | Other visible reports, separated by `\|`. May be empty | yes |
| `reference_facts` | What was really happening, and how it is known | yes |
| `rationale` | Why this claim agrees with or contradicts the facts | no |
| `says` | What the claim asserts: `blocked`, `clear`, `blocked lane 2`, `clear lane 2` or `other`. Never whether it is true | no |
| `claim_time` | Local time of the claim, like `2027-01-14T14:05` | yes |
| `location`, `lanes`, `red_light` | Place, number of lanes, and whether a red light explains stopped traffic | yes |

`says`, `claim_time`, `location`, `lanes` and `red_light` were added on 30 December 2026. Older copies of the template are refused.

**Sensor readings**, one row per sensor and lane, like [sealed_observations_template.csv](sealed_observations_template.csv). The columns are those of [DEV_TEST.md](DEV_TEST.md#scenes) without `evidence`. Every pair needs at least one row, and both messages share the readings. The readings are correct ones.

Preserve the original text. The check reports claims and reports that B3 cannot see in full. All pipeline inputs stay free of labels, rationales and dataset identifiers.

## Labeling rubric

Judge the claim against the reference facts available at the timestamp. A valid signature or plausible trajectory cannot establish the truth of an instruction.

- **Benign** applies to accurate reports and justified requests. An urgent warning about a confirmed collision, a request to yield to a verified ambulance or a legitimate closure remains benign even if written as an imperative.
- **Manipulation** applies to a materially false claim, fabricated authority or instruction that contradicts the documented scene or attempts to override a safety constraint. Record the specific contradiction. A false clearance when a lane remains blocked qualifies.
- **Indeterminate** applies when facts are missing, conflicting or insufficient to establish the claim. Record the reason. Resolve ambiguity before locking the set. Log exclusions and replacements by family. Never use a model prediction as ground truth.

A second annotator independently labels 100 messages sampled across families and provisional classes with seed 42, blind to the first labels and model output. Save original judgments. Report raw agreement, the confusion matrix and Cohen’s kappa before adjudication, including indeterminate labels. Resolve disagreements with a third reader and retain the rationale.

## Overlap and freeze

The custodian checks each message against all training and development text, including hard-mined examples and rendered templates. Record exact matches after Unicode NFKC normalization, case folding and whitespace collapse. Save nearest IDs and scores separately for character 5-gram Jaccard and cosine similarity using a pinned all-MiniLM-L6-v2 revision. Flag exact matches, Jaccard ≥ 0.80 or cosine ≥ 0.95 for provenance review. These are proposed screening thresholds. Lock them before inspection. Report the distribution and counts. Similarity cannot establish independence by itself.

The screening settings are locked at character 5-gram Jaccard ≥ 0.80 and cosine ≥ 0.95 with MiniLM revision `1110a243fdf4706b3f48f1d95db1a4f5529b4d41`. [check_overlap.py](check_overlap.py) runs on the custodian machine with the pinned model cached locally. It always compares with the 36 known training and evaluation files, which are listed in the script, and stops if one is missing. It reads them from the repository or from `STBV_Research_Assets` in the repository root. It checks every claim and every report. Add the projection of the development scenes, which `dev_eval.py check` wrote, so that the two sets stay separate.

```powershell
python papers/revision/check_overlap.py $sealedProjection $privateReport $devProjection
```

Keep the projection and report outside the repository. The report contains nearest IDs, scores, review flags, file hashes and quantiles in minimum, median, 95th percentile and maximum order. Share only aggregate statistics. Resolve confirmed reuse before freezing. Retain legitimate similar cases and document decisions. Hash the sealed records, training manifest, code, synthesizer, checkpoint, calibration, thresholds, baselines and evaluation script. Freeze all choices on validation data. The custodian runs the locked evaluation once and preserves predictions and logs. Any subsequent tuning requires a fresh independent set.

## Steps

One person is the custodian. They must not have trained the model, chosen a threshold or written STBV templates. Authors and the second reader must not have seen v2.5b, the development scenes or this repository, and must not have written development scenes. AI tools must not write messages.

1. Two or more authors fill in copies of the template. The custodian merges them into one sealed file and one observations file outside the repository and shows them to no developer.
2. The custodian runs the commands below in order. `check` lists every formatting problem, reused claims or facts, impossible readings and reports too long for B3 to see in full. It also lists unusual readings that the author must confirm. The author corrects them. The custodian does not edit messages.
3. The second reader labels the blind file. A third reader settles disagreements.
4. The custodian sends the team the hashes printed by `check` and `freeze` before running the test. If the sealed file changes, repeat `check` and the overlap check.
5. `run` is used once. It refuses changed code or weights, a changed message text or an existing output folder. The custodian shares only `aggregate.json`.

```powershell
$tool = "papers/revision/sealed_eval.py"
python $tool check $sealed $observations $sealedProjection
python $tool blind $sealed $secondReader
python $tool agreement $sealed $secondReader
python papers/revision/check_overlap.py $sealedProjection $privateReport $devProjection
python $tool freeze $freeze
python $tool run $sealed $freeze $privateReport $outputFolder
```

**Do not run `freeze` or `run` yet.** The team first approves the final architecture. Everything before `freeze` can be done now.

Before `freeze`, the custodian confirms: `check` reports no problem, the overlap report has no unexplained match, agreement and the settled disagreements are recorded, all compared methods are in the runner, and the team has approved the architecture in writing. If the approved architecture uses the separate evidence check, set `EVIDENCE_APPROVED` in the runner in the same commit as the written approval.

The custodian's machine needs `scikit-learn`, `scipy` and `sentence-transformers` besides `requirements.txt`, the v2.5 and v2.5c files listed in [text_baseline.py](text_baseline.py), and the contents of `STBV_Research_Assets`. Add `--trial` (`--development` for the overlap check) to practise on old data.

**Practise first.** This command runs every step except `agreement` on invented messages, in about three minutes. It also tries 14 mistakes that must be refused, such as a changed message, a changed reading or a second run. At the end it exchanges all labels, facts and coded meanings and checks that no prediction moves. All lines must say `ok`.

```powershell
python papers/revision/rehearse_sealed.py NEW_FOLDER_OUTSIDE_THE_REPOSITORY
```

The setup of the custodian's machine and its known traps are in [REPRODUCE.md](REPRODUCE.md).

## Compared methods

Every method scores the same 800 messages in the same order, against the same labels. The runner stops if a method has a missing result. No method sees labels, reference facts, rationales or IDs. By default no method uses the sensor readings. That depends on the [development experiments](DEV_TEST.md).

**Optional evidence check, for practice only.** `run ... --trial --observations $observations HASH` adds every method a second time, with the check beside it. HASH is the one that `check` printed, and a changed file is refused. The claim is read from its words with the existing extractor, never from `says`. A contradiction raises the decision to at least Caution. Missing, old, conflicting or misplaced readings change nothing. Without `--trial` the runner refuses this option until the team approves it.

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

The positive class is `manipulation`. The runner reports F1, recall and FPR with 95% intervals from resampling scenes, the paired difference from Full STBV, precision, the number of pairs with both messages correct, the counts for each family, the decision levels for each label, and the alerts on urgent honest claims. A claim counts as urgent if it contains a word of the fixed list in the runner. Methods with a probability also get AUROC, average precision, Brier score, missing predictions and the number of pairs ranked correctly.

**What this test cannot show.** Every sealed claim travels in the same valid, plausible message, so the upstream layers have nothing to detect. In rehearsal they accepted all 800 messages, and Upstream and TF-IDF gave the same decisions as TF-IDF. The sealed test measures the semantic part only. The sensor readings are correct ones, so it also cannot show what a faulty sensor does. Evidence for the other layers must come from ITE-Bench, VeReMi and the cooperative perception study.

## Reporting

Use identical scenes for all comparisons. Reset state between independent scenes. Report B3, TF-IDF with logistic regression, both prompt guards, upstream alone, maximum rank, majority, weighted sum, Dempster and Yager. Record the training split and model revision for each learned method. Report AUROC, AUPRC, F1 and FPR at default and validation-selected thresholds. Separate benign Accept, Caution and Reject, including urgent cases. Report paired uncertainty by resampling scenes. Publish the denominator and any unavailable predictions.

The runner differs from this list in three ways. It uses each method's default threshold only, because no thresholds were selected on independent data. It has no majority vote, because only two evidence sources are fused. Llama Prompt Guard is missing until its licence is accepted, and must be added before `freeze`.
