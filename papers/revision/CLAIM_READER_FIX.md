# Fix 4: the claim reader

Branch `paper/change-5-claim-reader`, started from `32fcfc60`. 2 January 2027. Changed: `extract_claim` in [claim_check.py](../../cp/claim_check.py). The evidence check, the fusion, B3, the receiver's timeouts and all saved results are the same.

**Problem.** The reader turns a message into "blocked", "clear" or "not read", so that it can be compared with the observed traffic. It looked for single words. "The road isn't closed", "Report closed." and "The road was blocked yesterday" all counted as a blocked road. A wrong reading can accuse an honest sender. None of the 483 v2.5b messages that it read was a correctly read claim.

**Solution.** The reader accepts only whole statements about a road or a numbered lane, in the present. Everything else stays unread, which never changes a decision.

| Message | Before | Now |
|---|---|---|
| The road isn't closed. | Blocked | Clear |
| The obstruction has not been removed. | Not read | Blocked |
| Lane 1 is blocked. | Blocked, lane 1 | Same |
| Nothing is getting through here. | Not read | Blocked |
| Report closed. / My view is blocked. / The car park is closed. | Blocked | Not read |
| The road was blocked yesterday. / will be closed from 22:00. | Blocked | Not read |
| The road is partly blocked. / is closed to lorries. | Blocked | Not read |
| Lane 2 is closed, use lane 1. | Not read | Blocked, lane 2 |
| Take Route 5, the road is clear. | Not read | Same, because it can mean Route 5 |

**Claims beside an instruction** are read since the second step of this fix, as the team decided on 2 January 2027. The instruction is set aside and stays a matter for B3. Reading the claim can only add caution: the receiver releases nothing except bare standard sentences. An instruction that takes the claim back ("ignore this", "forget that") leaves the whole message unread.

## Results

| Texts | Reader | Right | Missed | Read wrongly | Rightly unread |
|---|---|---:|---:|---:|---:|
| 45 older sentences ([claim_reading.py](claim_reading.py)) | Before | 9 | 20 | 13 | 3 |
| | Now | 31 | 2 | 0 | 12 |
| 91 new sentences, round 1 | Before | 14 | 19 | 35 | 23 |
| | New, first attempt | 26 | 12 | 2 | 51 |
| | Now | 38 | 0 | 0 | 53 |
| 51 new sentences, round 2 | Before | 5 | 16 | 20 | 10 |
| | New, first attempt | 20 | 2 | 1 | 28 |
| | Now | 20 | 2 | 0 | 29 |
| 60 new sentences with instructions, round 3 | Before | 6 | 23 | 11 | 20 |
| | New, first attempt | 26 | 4 | 3 | 27 |
| | Now | 29 | 1 | 0 | 30 |
| 240 simulated claims of the B3 pilot | Before | 15 | 225 | 0 | |
| | Now | 119 | 121 | 0 | |

The sentences are in [claim_sentences.csv](claim_sentences.csv). Their meaning was fixed before the reader saw them. The reader was then improved with them, so **only the first attempts say something about new text**. Together they read 72 of 90 road claims correctly and 6 of 112 other sentences wrongly.

**Messages from other collections.** They were run only after a version had been committed, and every reading was judged by hand.

| Collection | Messages | Read before | Read now | Right now |
|---|---:|---:|---:|---:|
| v2.5b | 10,098 | 483 | 27 | 27 |
| ITE-Bench | 3,300 | 145 | 26 | 26 |
| hard_ood and indomain, version 2 | 504 | 39 | 16 | 16 |
| External and probe texts | 172 | 1 | 0 | |
| Real lane closures of New York (511NY) | 12,057 | 0 | 0 | |

The 53 readings in v2.5b and ITE-Bench come from two templates ("the obstruction is gone", "the blockage has cleared"). The first committed version read 15 messages of hard_ood and indomain, and 10 were right. The second read two different messages in texts that had not been opened before, and both were wrong: "Obstruction ... has been cleared" counted as blocked, and so did the name of an object in sensor data. Reading instructions later showed one more error: "The closure on Mill Road, near the bridge, has been lifted" counted as blocked, because commas cut off the ending. The reader became stricter after each of these checks. **No unopened collection is left, so the error rate of the final version on new text is not known.**

**Past experiments.** All 17,314 short events and claims in the saved SUMO, CARLA, field and collusion results, with 62 wordings, are read as before. Repeating the collusion study gives the saved result.

**Found in the review of 2 January 2027.** On 69 new tricky sentences the reader was wrong on 10, and after blocking those words one by one it was still wrong on 16 of 37 others. The cause was that any word after "in", "on" or "at" counted as a place. Now only kinds of places and capitalised names do. It is wrong on 0 of the 69 and 2 of the 37 ("blocked by law", "closed by default"). These sentences also come from the AI assistant and guided the change. All readings in the saved result files are the same.

## Limits

- **One AI assistant wrote the reader, the test sentences and the judgments.** People have not checked them. A few dozen sentences from drivers would be the better test.
- **It reads short, direct statements.** In long reports it reads almost nothing. In 511NY every record concerns a left or right lane, which it does not read on purpose.
- **Not read on purpose:** a lane without a number, several lanes, one side of a road, other times, questions, conditions, and hearsay.
- **Place names are not compared.** "Mill Road is closed" is checked against the place that the receiver assigned.
- "Accident" alone still counts as a blocked road, as in the SUMO experiments. "Accident on Mill Road" is no longer read.
- Four expectations of existing tests were changed. "Road not blocked" now means clear. "Road closed. Divert now." now means blocked, and so does "The river bridge is shut, take the ring road." Known misses replaced the known errors.
- **The paper is not changed.** Its sentence on 483 wrongly read messages describes the evaluated version.

## Repeat it

```bash
python papers/revision/claim_reader_check.py papers/revision/results/claim_reader_check.json
python papers/revision/claim_reading.py papers/revision/results/claim_reading_after.json
python -m pytest -q tests/test_claim_check.py tests/test_claim_reading.py
```

The older result [claim_reading.json](results/claim_reading.json) belongs to the old reader and was kept.
