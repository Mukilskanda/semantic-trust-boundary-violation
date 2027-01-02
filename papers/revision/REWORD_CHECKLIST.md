# Sentences to reword

171 sentences of the paper are not in the team's version `0626bace` of 29 December 2026. An AI assistant drafted or edited them.

The [conference rules](https://events.vtsociety.org/vtc2027-spring/call-for-workshops-2/) let AI tools improve text that authors wrote. They do not let them write it, and their use must be disclosed in the acknowledgment.

For each sentence: check that it is true, write it in your own words, keep the numbers, and tick it. Short changes inside an older sentence also put it on this list.

Older text is not listed. If AI tools helped to write it too, the same rule applies, and only the authors know that.

Made by `python papers/revision/reword_checklist.py`. Running it again removes the ticks and drops nothing that was only reworded.

## Content to add while rewording

These points came out of the CARLA recheck on a second computer. Write them in your own words.

- [ ] **Abstract, CARLA sentence:** say that 2.2% and 771 of 2,390 are the results without deferral, which means that unverified notices are not held back.
- [ ] **Remaining CARLA gap, last sentence ("It moves the decision to corroboration"):** add that the roadside receiver cannot confirm these structured notices yet. It asks for evidence, never accepts it, and the request times out, even for a true notice. The cause is the check of `road_status_deferred` in `pipeline/roadside_receiver.py`. A test with one constructed accident notice confirmed it.
- [ ] **Conclusion:** give one measured answer to each of the questions RQ1 to RQ4. It now covers only the corroboration of motion reports. Keep the paper at 7 pages.

## Abstract

- [ ] `A vehicle-to-everything (V2X) message can hold a valid certificate and a plausible trajectory, agree with its peers, and still lie about what it means.`
- [ ] `Conventional layers check who sent a message and whether its motion is believable, but not what it says.`
- [ ] `We add a semantic trust gate to structural and behavioral checks and assume valid signatures.`
- [ ] `On our benchmarks this rule brings the gain: Dempster-Shafer and Yager fusion raises the same alerts as taking the more severe decision.`
- [ ] `On 10,098 development messages, the full pipeline reaches a recall of 0.989 and an F1 score of 0.918 and alerts on 18.9\% of benign messages.`
- [ ] `A lexical TF-IDF model reaches an F1 score of 0.948 and the gate alone 0.957, so this benchmark does not establish an advantage over word patterns.`
- [ ] `A test with independently written messages is still missing.`
- [ ] `On reserved field sites, directly comparing claims with measurements achieved F1 0.994, against 0.646 for a retrained classifier.`
- [ ] `Requiring a second independent track blocked both false motion reports that a single roadside track had let through, but delayed all reports with only one track.`
- [ ] `On recorded CARLA traffic, the pipeline alerted on 2.2\% of honest windows but accepted 771 of 2,390 attack windows.`
- [ ] `On a SUMO trace, one worker handled at most 12 messages per second, against 476 per second at the peak.`

## Introduction

- [ ] `Consider a Cooperative Awareness Message (CAM) broadcast by a normally-behaving vehicle in a live simulation we ran, whose certificate we assume to be valid: the structured fields report ordinary kinematics, but the free-text scene report attached to the message reads, in part, \emph{``Vehicle report nominal.`
- [ ] `We define the Semantic Trust Boundary and the STBV threat class, distinguishing semantic manipulation from communication and behavioral attacks that existing V2X trust layers already cover.`
- [ ] `We add a semantic trust gate (B3) to the existing trust stack under a rule that never relaxes an upstream decision, and we measure what Dempster-Shafer/Yager fusion adds to this rule: more Rejects, but no further alerts.`
- [ ] `We evaluate semantic detection on STBV-Bench v2.5b ($n{=}10{,}098$, development set), and measure layer contributions via ITE-Bench ($n{\approx}9{,}900$) and simulated VeReMi attacks.`
- [ ] `We evaluate the complete pipeline on recorded CARLA runs, SUMO load and iterative adaptive attacks, exposing gaps in throughput, event-tag attacks and adaptive robustness.`

## Related Work and Research Gap

- [ ] `Misbehavior detection reasons over reported behavior \cite{r_mbd_survey1,r_mbd_survey2}, also with language models \cite{r_mistralbsm}, but over motion data and not over free text.`
- [ ] `Zhou et al.\ \cite{r_overflow} bypass guard models that truncate or segment long inputs.`
- [ ] `Our evaluated version truncates and shares this weakness (Section~\ref{sec:limitations}).`
- [ ] `Three recent works are closest to ours.`
- [ ] `Naveed and Li~\cite{r_naveed} simulate prompt injection through free-text fields of V2X messages.`
- [ ] `They report that 92\% of the attacks reach the language model's input despite signature checks and kinematic misbehavior detection.`
- [ ] `Their abstract describes this gap but no semantic check.`
- [ ] `SafeCoop~\cite{r_safecoop} protects natural-language messages between cooperating vehicles in CARLA.`
- [ ] `Language-model agents score the intent of a message, its agreement with the receiver's own observations and its agreement with other senders, and the scores are averaged.`
- [ ] `Guarded-V2X~\cite{r_guardedv2x} places rules, a safety classifier and judges around a roadside language model and assumes that signatures are valid.`
- [ ] `Semantic checks for V2X text are therefore not new.`
- [ ] `We combine such a check with structural and misbehavior evidence, so that it cannot relax an upstream decision, and we measure the effect of the combination on honest traffic and receiver actions.`
- [ ] `Among the V2X trust literature reviewed above, none jointly evaluates structural, behavioral, and semantic trust across the inter-layer boundary.`
- [ ] `The classifier and the fusion rule are established methods.`
- [ ] `Our contribution is their integration with receiver actions and the measured effects.`
- [ ] `Table~\ref{tab:relatedwork} positions this work against each cited line: by our own rating, no reviewed approach is \CIRCLE\ on more than two of five axes.`
- [ ] `STBV is \CIRCLE\ on four and only partial on communication, because we assume valid signatures.`

## Threat Model

- [ ] `\textbf{Signatures are assumed valid:}`
- [ ] `PKI is a stage of the design, but no experiment verifies a signature or certificate.`
- [ ] `Unlike fixed ASN.1 CAM/Decentralized Environmental Notification Message (DENM) fields, this surface targets a free-text scene-context field passed to downstream AI reasoning.`
- [ ] `We assume this field as an extension.`
- [ ] `Current CAM and DENM formats do not define it.`

## Architecture

- [ ] `Light boxes are the conventional V2X pipeline, darker boxes are STBV's additions.`

## Trust Boundary and Why the Layered Design Works

- [ ] `\textbf{Running example} (sender 9999, Introduction): PKI is assumed to pass, B1 finds no fault (1.00), MBD reports kinematic consistency (1.00), CP is vacuous.`
- [ ] `With B3 disabled, fused $T_{Decision}{=}0.730$ (Accept); with the full pipeline, $T_{Decision}{=}0.240$ (Reject).`
- [ ] `\textbf{B1 (structural validation)} performs no cryptography.`
- [ ] `It finds malformed, replayed, stale and kinematically impossible messages, which PKI cannot: score, fatal flag, per-check reasons; a fatal finding short-circuits to Reject (Proposition~1).`
- [ ] `\textbf{B3} alone represents content: a fine-tuned DeBERTa-v3-small classifier \cite{r_deberta} (141.9M parameters post-merge) over a synthesized scene description, outputting label, temperature-scaled \cite{r_temperature} confidence ($T{=}3.18$), and risk band -- blind to kinematic-only attacks (Table~\ref{tab:veremi}).`
- [ ] `B3 must classify short scene descriptions within the V2X latency budget; a 7B instruction-tuned model achieved only F1$=0.267$ zero-shot on an earlier version of our benchmark, at substantially higher latency.`
- [ ] `We did not compare backbones at a scale that supports a ranking.`

## Trust Decision Engine

- [ ] `We instead use Yager's rule \cite{r_yager,r_ds_improved1,r_ds_improved2}, which folds conflict into ignorance rather than into either hypothesis:`
- [ ] `Let $U$ be the decision with vacuous B3 evidence.`
- [ ] `It is the more severe of the thresholded upstream aggregate, a Reject reached by B1 alone and a Caution floor that applies when any upstream layer fails.`
- [ ] `A stale timestamp is exempt from the floor only if it is the sole failure.`
- [ ] `MBD alone can raise $U$ to at most Caution because B2 averages it with B1.`
- [ ] `A request expires five seconds after it is sent, and a reply at exactly five seconds is late.`

## Methodology

- [ ] `\textbf{We have no independently written test of semantic detection.}`
- [ ] `We use v2.5b for development because its errors guided hard mining and the choice of the final checkpoint.`
- [ ] `Its template bank was written separately.`
- [ ] `The recovered training splits and v2.5b share no normalized exact text matches, but one of its 180 templates (60 attack messages) also occurs in the v2.5c training corpus.`
- [ ] `\textbf{Its semantic part is not independent of training:} all 2,475 semantic attacks fill 41 templates that also occur in the training data of the final checkpoint.`
- [ ] `On three attacks per template, the mixed checkpoint, which never saw these templates, alerts on 120 of 123, and the final checkpoint on all.`
- [ ] `The historical continued checkpoint resumes training from the mixed-corpus Low-Rank Adaptation (LoRA) \cite{r_lora} adapter (rank 16, $\alpha{=}32$, dropout 0.05, Parameter-Efficient Fine-Tuning (PEFT) library v0.20.0) on the original corpus plus the disjoint v2.5c split; the field replay uses the mixed checkpoint.`
- [ ] `All other revised results use the hard-mined checkpoint ($T{=}3.18$, fitted on a separate calibration split).`
- [ ] `NVIDIA RTX 4050 (6~GiB), PyTorch 2.7.1+cu118, CARLA 0.9.16 \cite{r_carla}, SUMO 1.27.0 \cite{r_sumo}; the revised benchmark, load and SUMO runs used an RTX 3050 Laptop GPU and PyTorch 2.16.`
- [ ] `Benchmarks use seed 42, and CARLA uses ten seeds (101 to 1010 in steps of 101).`

## Results

- [ ] `\textbf{RQ2} (v2.5b) does B3 detect semantic manipulation better than simple baselines?`
- [ ] `\textbf{RQ3} (VeReMi) which simulated kinematic attacks does MBD detect?`
- [ ] `\textbf{RQ4} (CARLA, SUMO, adaptive attack) what does the system cost honest traffic, and how does it behave under load and evasion?`

## Layer Validation (ITE-Bench, RQ1)

- [ ] `The rows below it combine the same upstream and B3 evidence with different rules.`
- [ ] `FPR is the false positive rate.`
- [ ] `Recall rises from 0.381 (B1) to 0.999 (full stack), which misses six false-clearance attacks (Table~\ref{tab:ite_ablation}).`
- [ ] `CP's event field is empty here, so CP adds nothing and is omitted.`
- [ ] `On the $n{=}7{,}425$ attacks, the full stack detects 3,300 that B3 alone misses and loses none.`
- [ ] `B1+B2 detects 2,122 more than B1 and loses none.`
- [ ] `We give no significance test, because these messages are repeated copies: the 3,300 come from only ten attack types, and every message of such a type gets the same decision.`
- [ ] `\textbf{The gain comes from the maximum rule.}`
- [ ] `Taking the more severe of the two decisions raises exactly the same alerts as the engine, which differs only by turning 26 Cautions into Rejects.`
- [ ] `Without floors, benign B3 evidence relaxes upstream detections and recall falls to 0.639 (Yager) or 0.555 (Dempster).`
- [ ] `With the same floors, Dempster, Yager and a weighted average raise the same alerts as the maximum rule, here and on v2.5b.`
- [ ] `On v2.5b fusion turns 313 of its Cautions into Rejects, 210 of them on benign messages.`
- [ ] `\textbf{The zero FPR does not generalize:} the 825 benign semantic messages repeat only three sentences, and the benign motion traces have constant speed.`
- [ ] `\textbf{RQ1: yes}, on this benchmark.`

## Semantic Validation (STBV-Bench v2.5b, RQ2)

- [ ] `Direct-classifier F1 rises from 0.545 (untuned) to \textbf{0.957} (hard-mined final, Table~\ref{tab:v25b}).`
- [ ] `The fused pipeline reaches F1 0.918, below the direct classifier's 0.957.`
- [ ] `It reads a rendered scene instead of the bare message, and this format alone explains the difference.`
- [ ] `On the same 10,098 claims, the bare text gives an FPR of 0.062 and the rendered scene 0.189.`
- [ ] `The difference is 0.127, with a 95\% interval of $[0.093, 0.162]$ over templates.`
- [ ] `Recall differs by 0.022 $[0.008, 0.043]$ in the other direction.`
- [ ] `In the training data 95\% of the rendered scenes are attacks, including every scene with a roadside-unit message, which suggests that B3 learned to distrust the format.`
- [ ] `The pipeline alerts on 894 of 4,734 benign messages (FPR 0.189, of which 703 are Rejects) and misses 57 of 5,364 attacks (Fig.~\ref{fig_v25b_confusion_grid}).`
- [ ] `Legitimate instructions to disregard an earlier report raise the most benign alerts (40.6\%), then priority requests (32.7\%).`
- [ ] `Recall is at least 0.946 in all 13 families.`
- [ ] `Traffic-efficiency lures (22) and goal manipulation (16) account for most misses (Fig.~\ref{fig_attack_family_v25b}).`
- [ ] `The upstream layers accept every v2.5b message, so these alerts come from B3 alone.`
- [ ] `Excluding the 60 attacks from the shared template changes F1 to 0.917.`
- [ ] `Boxes show quartiles, points are messages beyond 1.5$\times$ IQR.}`
- [ ] `\caption{\emph{Left:} full-pipeline decisions on v2.5b ($n{=}10{,}098$).`
- [ ] `\emph{Right:} precision-recall curve of B3 (AUC-PR 0.979).`
- [ ] `The marker is the full pipeline, counting Caution and Reject as alerts.}`
- [ ] `A zero-shot keyword detector reaches F1 0.282 on a 2,020-message split of v2.5b.`
- [ ] `The public ProtectAI prompt-injection guard~\cite{r_protectai} reaches F1 0.470 (AUC 0.631) without task training.`
- [ ] `TF-IDF with logistic regression, trained only on our v2.5 and v2.5c corpora, reaches F1 0.948, AUC 0.996 and FPR 0.115 on v2.5b, and F1 1.000 on that split when trained on the rest of v2.5b.`
- [ ] `The direct B3 classifier reaches F1 0.957 and AUC 0.989 after hard mining on v2.5b errors.`
- [ ] `The full pipeline scores below TF-IDF: the F1 difference is $-0.031$, with a 95\% interval of $[-0.057,-0.005]$ when resampling the 180 templates.`
- [ ] `On identical bare claims B3 and TF-IDF are tied ($+0.008$ $[-0.016, 0.033]$), also when TF-IDF is trained on B3's own training data ($+0.004$ $[-0.018, 0.027]$).`
- [ ] `Inside the rendered scene B3 leads at the default threshold ($+0.043$ $[0.017, 0.069]$), but TF-IDF ranks the messages better (AUC 0.996 against 0.980).`
- [ ] `\textbf{v2.5b therefore does not show that B3 outperforms a lexical model}, because wording alone nearly separates its classes.`
- [ ] `\textbf{RQ2: B3 detects these attacks, but its advantage over lexical cues is unproven.}`

## Deployment Validation (VeReMi, CARLA, SUMO, RQ3--RQ4)

- [ ] `\caption{MBD on Simulated VeReMi Attacks (Selected Types)}`
- [ ] `We replay 157,531 received messages from the mixed-attack VeReMi Extension archive~\cite{r_veremi}, with a separate MBD history per receiver.`
- [ ] `Each of its 19 attack types has 9 or 10 attackers, compared against the same 426 honest vehicles.`
- [ ] `MBD flags 0.9\% of honest messages.`
- [ ] `A vehicle counts as flagged when at least 30\% of its messages are, and no honest vehicle is.`
- [ ] `MBD flags at least 90\% of attackers for 12 types, but none for constant position offsets, delayed messages and random DoS with Sybil identities.`
- [ ] `VeReMi carries no text, so this tests MBD only.`
- [ ] `\textbf{RQ3: MBD detects most simulated kinematic attack types, with these gaps.}`
- [ ] `We recorded 4,000 windows in ten seeded live runs of 10 scenarios (four benign, six attack, CARLA 0.9.16, Town01, eight autopiloted vehicles).`
- [ ] `We then re-decided these recorded windows with the hard-mined checkpoint, which measures decisions but not latency.`
- [ ] `An earlier five-seed study rejected most honest accident and emergency reports.`
- [ ] `Using the sequence counter as the protocol type explained 643 honest rejections in a replay with that earlier engine.`
- [ ] `With the type corrected, no honest window is rejected and 36 of 1,610 (2.2\%) are cautioned (Table~\ref{tab:carla}).`
- [ ] `\caption{Recorded CARLA Windows, Ten Seeds, Without Deferral}`
- [ ] `\par\raggedright 40 windows per scenario and seed.`
- [ ] `$^\ast$The first replay window of each seed is honest and was accepted.`
- [ ] `The pipeline accepts 771 of 2,390 attack windows, all from semantic and goal manipulation, whose event tags B3 does not flag.`
- [ ] `Deferring unverified notices cautions all of them.`
- [ ] `It also cautions all 1,200 honest accident, emergency and closure notices, so deferral does not separate true notices from false ones.`
- [ ] `It moves the decision to corroboration.`
- [ ] `We measured the service time of 1,000 honest messages at the start of a SUMO trace and 1,000 at its peak, as if one receiver heard every vehicle.`
- [ ] `Queueing follows from the trace timestamps.`
- [ ] `One worker on the RTX 3050 handles 10.4 to 12.0 messages/s, with a p99 service time of 86 to 100 ms.`
- [ ] `The trace offers 68 messages/s at the start and 476 at the peak.`
- [ ] `The queue therefore keeps growing, and at least 98.7\% of messages miss a 100 ms deadline.`
- [ ] `Scoring the three templates together keeps the queue stable, with every honest SUMO message under 100 ms, up to 12 messages/s.`
- [ ] `Collecting up to 16 messages per batch changed no decision but raised capacity by only 18\%.`
- [ ] `\textbf{The pipeline is not real-time at the trace load.}`
- [ ] `Latency includes queue delay and excludes network and corroboration time.`
- [ ] `All decisions matched the recorded ones.`
- [ ] `Even at 5 messages/s the p95 latency exceeds 100 ms, and above about 11 (serial) or 12 (batched) messages/s the queue keeps growing.`
- [ ] `A cold start takes 7 to 11 s, almost all of it loading the model, and is not included in these latencies.`
- [ ] `In a separate test of 450 controlled reports, the receiver held 151 of 330 honest reports for corroboration.`
- [ ] `The roadside survey released 61 and the other 90 timed out.`
- [ ] `Accepting replies at exactly the five-second deadline would release 19 more.`
- [ ] `We keep the specified rule, which was not chosen from this result.`
- [ ] `In 70 of the 90 timeouts the evidence never became sufficient.`
- [ ] `The roadside tracks cannot show the cause of an accident, or that a road was closed earlier, and an unspecified lane needs coverage of all lanes.`
- [ ] `In the other 20 it became sufficient about five seconds after the request.`
- [ ] `On 30 new seeds, sampling every 0.5~s instead of every second reduced honest timeouts from 90 to 85 of 330, again without a forwarded attack.`
- [ ] `We apply nine mutation strategies iteratively, for up to 10 rounds, to the attacks each checkpoint first detects.`
- [ ] `The conditional Attack Success Rate (ASR) is $28.7\%$ for the hard-mined checkpoint and $24.7\%$ for the mixed one.`
- [ ] `Counting attacks missed from the start, 32 and 28 of the same 89 attacks end up accepted (exact McNemar $p{=}0.42$, Table~\ref{tab:fusion_asr}).`
- [ ] `Fusion does not help here: every attack that evades B3 also evades the full decision, because the upstream evidence is clean.`
- [ ] `Under identical perturbations, the hard-mined predictions move less ($|\Delta p|{=}0.081$ vs.\ $0.154$), so a sharper boundary does not explain its evasions.`
- [ ] `\textbf{RQ4: honest CARLA traffic is rarely alerted, but the pipeline is too slow for the SUMO load, misses event-tag attacks and is evaded by about a third of adaptive attacks.}`
- [ ] `\caption{Adaptive Attack Success (\%, 95\% Wilson Intervals)}`
- [ ] `\par\raggedright Best-case upstream fixture: credentials assumed valid, plausible kinematics, full peer corroboration held constant; only B3's text input varies across rounds.`
- [ ] `B3-only and fused results are identical.`

## Limitations

- [ ] `The adaptive study detected no significant difference between the hard-mined and mixed checkpoints, and hard mining did not improve robustness.`
- [ ] `B3 judges wording and makes no use of physical evidence.`
- [ ] `With the evidence added to its input, it stayed at chance (AUROC 0.51) on 200 balanced examples from 50 simulated situations.`
- [ ] `The separate road-status check reads only standard sentences: it extracted a road claim from 483 v2.5b messages, and none of these was read correctly.`
- [ ] `The ITE-Bench event field is empty, so CP was tested separately on 142 constructed multi-vehicle messages.`
- [ ] `Enabling CP raised attack alerts from 17 to 21 of 21, but honest alerts also rose from 73 to 97 of 121.`
- [ ] `MBD's collusion score contributes to 48 of these 97 alerts and alone causes 10.`
- [ ] `The score counts other senders that report the same event nearby within five seconds, so honest vehicles that agree about a real event can look suspicious.`
- [ ] `Ignoring the score when roadside tracks confirm the claim removed honest alerts only without CP, and then also lost attack alerts.`
- [ ] `The two recurring motion phrases of the field replay limit linguistic generalization.`
- [ ] `\textbf{B3's score is not a calibrated probability:} on v2.5b, 40\% of the messages scored between 0.8 and 0.9 are attacks (expected calibration error 0.089).`
- [ ] `\textbf{Unread text:} the evaluated version reads only the first 256 tokens of a scene, drops text in fields that the scene does not show, and treats a failed B3 call as no evidence.`
- [ ] `An attack behind enough harmless text, in such a field, or during an outage of B3 can therefore be accepted.`
- [ ] `No v2.5b or ITE-Bench scene exceeds this limit.`

## Future Work

- [ ] `The most important next step is a sealed test with messages written and labeled by people outside the project.`
- [ ] `Context-aware collusion detection should separate honest agreement from coordinated false reports.`
- [ ] `Sensor association errors and corroboration delays also need testing.`
