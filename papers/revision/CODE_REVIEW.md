# Review of the code

2 January 2027, branch `paper/change-6-combine-main`, commits `d3a70376` and `ccb10a8c`.

**This was not an independent review.** The AI assistant that wrote much of this code also reviewed it. A person should still read the decision code.

## Errors found and fixed

Each has a test that failed before the fix.

| Part | Error | Now |
|---|---|---|
| All layers | Some damaged messages stopped the pipeline with an error | Target: Reject. Neighbour: dropped |
| Trust engine | A score that is not a number counted as full trust | It counts as unknown |
| B3 | Word variants of a long text could need hundreds of windows and keep B3 busy for all senders | A text longer than one window is read once |
| B3 input | Text hidden in names, certificates and keys was not noticed | At least Caution |
| Claim reader | Any word after in, on or at counted as a place, as in "the road is closed in theory" | Only kinds of places and capitalised names |
| MBD | A car below about 40 km/h could report a frozen position at 10 Hz | Flagged from 18 km/h, or if it repeats itself above 5 km/h |
| CP | Headings of 359 and 1 degree counted as opposite | They differ by 2 degrees |
| CP | Few different witnesses could turn a Reject for a contradiction into Caution | The distrust stays |
| PKI (simulated, off by default) | Any self-made certificate passed. Revocation and expiry were read from the sender's copy | The authority's own record decides |
| Roadside receiver | An answer that arrived while the request was being sent caused an error | It is handled |
| Evaluation runs | The answer label stood in the message as text, so every honest message got Caution | Labels are removed first |
| Ablations without B3 | B3 was reported as failed, which forces Caution | B3 is switched off |
| ROC and PR curves of two helpers | With equal scores the result depended on the order of the rows | Equal scores form one point |

## Effect on saved data

| Data | Result |
|---|---|
| 23,195 messages of ITE-Bench, STBV-Bench v2 and SUMO, with a stand-in for B3 | No decision changed. 1,070 trust scores did |
| 5,965 other saved messages, same method | No decision changed. 7 trust scores did |
| VeReMi, 157,531 messages | More attacks found, 811 honest messages flagged before and after |
| 742 cases of the [unread-text study](UNREAD_TEXT_FIX.md), real B3 | One honest message moved from Accept to Caution, no attack changed |
| Longest message of that study | 310 ms instead of 1,969 ms |
| Saved readings of the claim reader | Unchanged |

CARLA was not checked, because it does not run on this computer.

**The VeReMi table of the paper describes the evaluated version.** With the new code three of its rows would change. The paper was left as it is.

| Attack | Message F1, recall | Now | Vehicle F1, recall | Now |
|---|---|---|---|---|
| ConstPos | 0.783, 0.866 | 0.784, 0.869 | 1.000, 1.000 | same |
| DataReplay | 0.746, 0.834 | 0.757, 0.854 | 1.000, 1.000 | same |
| DoS | 0.675, 0.566 | 0.791, 0.728 | 0.947, 0.900 | 1.000, 1.000 |

The new results are in `results/veremi_mbd_after_review.json`, `results/unread_text_after_review.json` and `results/unread_text_latency_after_review.json`. The old files are unchanged. The AUC-PR of 0.979 in the paper was recomputed with scikit-learn and is right.

## Known and not fixed

1. **A neighbour with a wrong clock.** The pipeline takes the latest time in its window as the present. One message dated 6 s ahead makes an honest message look old and gives it Caution. The receiver's own clock would solve this.
2. **Unsigned messages.** With the simulated PKI switched on, a message without a signature is still processed, only without the PKI check.
3. **Slow frozen cars.** Between 5 and 18 km/h a frozen position with a changing speed is not seen at 10 Hz, because the history holds five messages.
4. **The claim reader** still reads "The road is blocked by law" as a blocked road.
5. `validation/run_ablation_table.py` always overwrites `validation/ablation_table_results.json`. The saved file comes from older code.
