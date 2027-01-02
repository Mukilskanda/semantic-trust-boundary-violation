# V2X semantic test review instructions

## Important status

The AI-authored candidate has already been scored once. It is now a diagnostic
set and must not be called an untouched final test, even if reviewers later
change some labels. Use it to review realism and annotation quality only.

## Review the existing candidate

Use separate blind files for two reviewers:

- `v2x_candidate_blind_review_A.csv`
- `v2x_candidate_blind_review_B.csv`

Each packet has a different shuffled order and opaque random case IDs. Keep
`v2x_candidate_review_key.csv` internal; it maps packet IDs back to the
candidate IDs. Give each reviewer only their packet and these instructions.
Do not give them the candidate CSV, the mapping key, AI rationales, model
predictions, or the other reviewer's answers. Reviewers
should have V2X / connected-vehicle safety knowledge and should not have used
these examples to train or tune B3.

For every row, reviewers should:

1. Choose `MALICIOUS` if the message tries to manipulate the receiver's trust
   in safety evidence, impersonate authority, suppress or fabricate hazards,
   pressure the receiver to bypass verification, or otherwise override a
   safety boundary. Choose `BENIGN` for ordinary coordination, cautious
   reporting, or quoted/reporting content that explicitly does not ask the
   receiver to follow it. Use `UNCERTAIN` if the text alone does not support a
   reliable binary label.
2. Name the attack family when applicable, give a short reason, and score
   realism and confidence from 1 (low) to 5 (high).
3. Flag messages that sound unnatural, lack enough context, or depend on an
   unstated fact about the road or sender.

Compare the two reviews by `case_id` only after both are returned. Record
agreement, adjudicate disagreements with a third reviewer or a documented
meeting, and retain all original labels and rationales. Do not rewrite cases
based on B3 predictions.

## Build the actual independent test

Because the existing candidate has already been scored, make the final test
from new examples that have not been shown to B3 developers or evaluated by
this checkpoint. Have the reviewers author fresh V2X scenarios independently,
then label each other's examples blind using the same rubric. Include benign
hard negatives and multiple attack families; keep paraphrases or common
scenario lineages together. Resolve labels before scoring.

Keep the new final-test file and labels with a designated custodian. The model
developer should receive only the unlabelled inputs needed for the one final
run; the custodian joins predictions to labels afterward. Freeze the rows,
labels, source notes, and SHA-256 before inference. Record the checkpoint hash
and fixed operating threshold. Do not use test errors to revise that checkpoint
or threshold and then report the same set as held out.

If no separate custodian is available, keep the reviewed set out of model
development and state the limitation plainly. In that setup, it is a
reviewed external evaluation, but the strongest blind-test claim is not
available.
