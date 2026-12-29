# Collecting a fresh V2X semantic test

Use this workflow for the final independent test. The already-scored AI
candidate and the public prompt-injection proxy are not eligible as untouched
final-test data.

## Collection

1. Ask two V2X / connected-vehicle safety reviewers who did not train or tune
   B3 to author fresh examples independently. Give each the blank
   `v2x_fresh_test_authoring_template.csv` and the semantic labeling rubric in
   `V2X_REVIEW_INSTRUCTIONS.md`; do not give them existing candidate messages,
   model predictions, or error examples.
2. Have each author include both benign and malicious cases, across multiple
   attack families and realistic V2X contexts. Ask for at least 100 malicious
   and 100 benign examples total if feasible. Keep paraphrases and shared
   scenario lineages in one `paraphrase_group_id`. Mark whether a message is
   newly authored or based on a source and record its rights.
3. After authoring, exchange the examples for blind review. Reviewers label
   the other person's messages without seeing `author_intended_label`,
   `attack_family`, or `trust_boundary_rationale`. Use separate shuffled
   review copies that contain only context, message, and reviewer fields.
4. Match by `case_id`, calculate inter-reviewer agreement, and adjudicate
   disagreements before creating a final label file. Keep uncertain or
   unrealistic cases out of the final set unless the adjudication resolves
   them.

## Freeze and score

- Keep the final test labels with a custodian who is not changing the model.
- Hash and freeze the text, labels, rubric version, and provenance before
  inference. Record the checkpoint hash and operating threshold.
- Run the checkpoint once. The model developer should not see per-example
  labels/errors until the aggregate results and paper claim are fixed.
- If the result is used to change the model or threshold, reserve a different
  fresh set for any later held-out claim.

This repository currently has no returned expert-authored examples, so the
fresh final test is not yet populated. The blank template is a collection
form, not a dataset.
