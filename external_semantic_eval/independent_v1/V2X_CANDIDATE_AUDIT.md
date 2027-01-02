# V2X AI-authored candidate: structural audit

Audited file: `v2x_ai_authored_candidate.csv`

## Checks

- 80 rows with 40 `MALICIOUS` and 40 `BENIGN` labels.
- All required fields are populated; reviewer and adjudication fields remain blank.
- Six malicious families are represented: spoofed authority, sensor
  discreditation, fabricated peer consensus, urgency coercion, hazard
  suppression, and fabricated hazard.
- No exact duplicate messages were found within the candidate.
- No message pair exceeded 0.50 token-set Jaccard similarity in this simple
  lexical check.
- No exact normalized-text match was found against the repository's existing
  117-message corpus or the frozen 545-row public proxy.

## Limits

This is a structural check, not an independent semantic annotation. Every row
was drafted with AI assistance, and none has a second annotator or V2X-domain
review. Messages are short text-only scenarios rather than authenticated ETSI
packet captures. The candidate is suitable for expert review and exploratory
error inspection; it is not suitable for a paper claim of independent V2X
generalization.

The model result is stored separately in `v2x_candidate_eval_results.json`.
This audit did not use predictions to edit messages or labels, and no model or
threshold changes were made.
