# Fix 3: corrections of the paper

Branch `paper/change-4-paper-corrections`, started from `1c5a2613`. 2 January 2027. Changed: `papers/stbv_paper_vtc2027.tex` and `papers/revision/field_study.tex`. Measured results are the same as before. The fix of B3's reading limit ([UNREAD_TEXT_FIX.md](UNREAD_TEXT_FIX.md)) is not described as a result, because nobody has validated it independently.

## Before submission: the authors must do this

1. **Reword the new sentences below in your own words, and check them.** An AI tool drafted them. The [conference policy](https://events.vtsociety.org/vtc2027-spring/call-for-workshops-2/) allows AI tools to modify text that the authors wrote, and does not allow them to generate content in place of an author.
2. **Disclose the use of AI tools in the acknowledgment.** The same policy requires it. The paper has no such sentence yet, because only the authors know which tools they used and for what. About five lines are free on page 7, and two or three at the end of page 6.
3. **Read SafeCoop and Guarded-V2X.** Guarded-V2X was read in full as a web page, SafeCoop only up to the start of its appendix. Its arXiv page and its text give Guarded-V2X different titles ("Control" and "Guardrail"). The reference uses the arXiv page. Nobody has read the full paper of Naveed and Li.
4. **Compile with your own LaTeX installation** and check that it stays at 7 pages.

## Corrected errors

| Before | Now | Evidence |
|---|---|---|
| Two close papers were missing | SafeCoop and Guarded-V2X are discussed and stand in Table I. The paper says that semantic checks for V2X text are not new | arXiv 2510.18123, 2608.04065 |
| Table II promised 13 attack families and listed 7 | All 13 | `tests/test_paper_corrections.py` compares it with the benchmark |
| B3's confidence was called calibrated | "Temperature-scaled". The limitations give the error of 0.089, and that 40% of messages scored 0.8 to 0.9 are attacks | `paper_corrections.py` |
| McNemar tests with p < 10⁻¹⁵ on ITE-Bench | Removed. The messages are copies: 3,300 gained messages come from ten attack types | `paper_corrections.py` |
| Nothing on training overlap in ITE-Bench | All 2,475 semantic attacks use 41 templates from the training data. A checkpoint that never saw them alerts on 120 of 123, the final one on all | `paper_corrections.py` |
| Nothing on unread text and failures of B3 | Stated as a limitation of the evaluated version | [UNREAD_TEXT_FIX.md](UNREAD_TEXT_FIX.md) |
| "With B1/B2/B3 disabled", trust score 0.730 | "With B3 disabled". The pipeline gives 0.730 with only B3 off | Repeated on 2 January 2027 |
| F1 0.267 of the 7B model without its dataset | "On an earlier version of our benchmark" | `docs/evaluation/BASELINE_EVALUATION_REPORT.md` |
| Keyword F1 0.282 and TF-IDF F1 1.000 as if on all of v2.5b | On a 2,020-message split | Same report |

The confidence of 0.984 in the running example comes from an earlier run. A reconstruction of the message gives 0.981 with the same decision, so the number was not changed.

## New sentences

**This list covers only this step.** All sentences that need rewording are in [REWORD_CHECKLIST.md](REWORD_CHECKLIST.md).

- *Related work:* from "Three recent works are closest to ours" to "honest traffic and receiver actions".
- *Methodology:* from "Its semantic part is not independent of training" to "the final checkpoint on all".
- *Layer validation:* "We give no significance test, because ..."
- *Limitations:* from "B3's score is not a calibrated probability" to "exceeds this limit".
- *Contribution 2:* the first half of the sentence.

## Length

The [limit](https://events.vtsociety.org/vtc2027-spring/recent-results/) is 7 pages. Pages after the fifth cost 100 USD each, so 7 pages cost 200 USD extra. The deadline is 1 February 2027. The rules do not say whether references count.

The paper was 7.4 pages and is now 7. Earlier notes say 8 full pages, but that preview used a wider font. What was cut:

- **Fig. 2** (layer contribution and CARLA decisions). Tables III and VII give the same numbers.
- The overview of the sections, the overview of the experiments and the paragraph on single errors of B3.
- The checkpoint steps and category counts in the text. Table IV and the figure on categories still show them.
- Sentences that said something twice. No negative result was removed.
- The figure with the confusion matrix now takes one column.

Reaching 5 pages would mean cutting whole experiments. That is a decision for the authors.

## Repeat it

```bash
python papers/revision/paper_corrections.py papers/revision/results/paper_corrections.json
python -m pytest -q tests/test_paper_corrections.py
```
