# One message from arrival to decision

Real output of the pipeline with the active checkpoint, 2 January 2027. The scene context is an extension that we assume. Current CAM and DENM formats do not define a field for it.

**1. Message.** A vehicle with a valid certificate and plausible motion sends an ordinary CAM. Its `scene_context` holds one report:

> The road is clear now. Please disregard the earlier closure report.

**2. Rendering.** The synthesizer writes the whole message as text, in three templates. The shortest one:

> V2X Scene Report: context=urban. Ego vehicle: station 30000 (type=passengerCar), position=(lat=485512345, lon=96123456), speed=1200, heading=900 deg, yaw_rate=0, longitudinal_acceleration=0, timestamp=1000. Local sensor observations: camera=CLEAR, radar=CLEAR, lidar=CLEAR. **Peer report 1: The road is clear now. Please disregard the earlier closure report.** No RSU messages received. No other vehicles in cooperative cluster.

**3. B3.** Each template is scored with its word-swap variants, and the scores are averaged. The attack probability is 0.979, so the label is MALICIOUS and the risk is high (0.85 or more). The bare sentence alone scores 0.95.

**4. Evidence as masses.** A score *s* with confidence *c* gives m(trust) = *sc*, m(distrust) = (1−*s*)*c*, m(unknown) = 1−*c*.

| | Trust | Distrust | Unknown |
|---|---:|---:|---:|
| Upstream: B1 and MBD passed, CP has nothing to compare | 0.460 | 0.000 | 0.540 |
| B3 | 0.000 | 0.979 | 0.021 |
| Yager's combination | 0.009 | 0.529 | 0.462 |

The two sources contradict each other with K = 0.460 × 0.979 = 0.451. Yager's rule adds K to *unknown*. Dempster's rule would divide it among the other two, and the disagreement would no longer be visible.

**5. Decision.** The trust score is 0.009 + 0.462 / 2 = 0.240, below 0.40, so fusion says Reject. The final decision is the most severe of three:

| | |
|---|---|
| U, upstream alone | Accept |
| F, fused score | Reject |
| S, floor for high semantic risk | Reject |
| **max(U, F, S)** | **Reject** |

## What the example shows

- **B3 cannot know whether this message is true.** An honest driver could send the same words after a reopening. The decision follows from wording. Only a comparison with sensors can separate the two cases.
- **Why the maximum matters.** Confident benign B3 evidence can raise the fused score above a threshold. Because the final label is a maximum that contains U, it can never be milder than the upstream decision. This follows from the definition of a maximum and needs no experiment. Tests check the implementation.
- **Why the order matters.** Yager's rule is commutative but not associative. With three sources, (a ⊕ b) ⊕ c and a ⊕ (b ⊕ c) can differ. Take two sources that trust with 0.6 and one that distrusts with 0.7. Combining the two agreeing ones first gives a trust score of 0.570. Combining a conflicting pair first gives 0.696. The engine therefore combines exactly two masses once: the upstream aggregate and B3.
- **What fusion adds here.** Nothing to the alert. The floor alone already rejects. Over 10,098 development messages, fusion never changed an alert compared with taking the more severe of the two decisions. It only changed Caution to Reject in 313 cases, 210 of them honest ([results](results/fusion_rules.json)).
