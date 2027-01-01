# Further field datasets: feasibility

Checked on 2 January 2027 from the project pages, READMEs and papers. Nothing was downloaded. A suitable source needs two independently recorded observations of the same vehicle, one as receiver evidence and one only for scoring.

| | V2X-Seq / DAIR-V2X (in use) | TUMTraf-V2X |
|---|---|---|
| Recorded views | Vehicle and roadside | Vehicle and roadside, 9 sensors |
| Labeled size | More than 15,000 frames in 95 scenes of 10 to 20 s (perception part). 50,000 cooperative trajectory scenes of 10 s, 28 intersections | 800 frames (700 day, 100 night), 8 drives, 30,000 3D boxes, one site |
| Rate and offset between the views | 10 Hz. Offset not stated in the parts read | 10 Hz lidar, 15 Hz cameras. 24.9 ms average offset, same time server |
| Track identity | Yes, both views associated | Yes |
| Separate reference for scoring | Yes. The trajectory part has separate vehicle and roadside tracks, as used in our replay | **No, not as delivered.** People labeled the merged point cloud of both views, so its tracks cannot serve as evidence and as reference |
| Stationary vehicles and occlusion | Traffic lights recorded, so queues are likely. Counts not stated | Occlusion, near misses and violations are named. Counts of stationary vehicles not stated |
| Disagreement between sensors | Can be measured between the two track sets. Our replay found two contradictory tracks in 70 | Would need detections from the raw data |
| Terms | Data terms not stated in the README. Full download offered for mainland China, example subset open | Project page: CC BY-NC-SA 4.0. Development kit README: CC BY-NC-ND 4.0. These conflict |
| Effort | Low, the importer exists | High: new importer, own detection and tracking for independent evidence |

**Recommendation.** Ask for the full V2X-Seq trajectory part first. It keeps the importer and adds intersections that have never been inspected. Before use, someone must confirm the terms and the access from India. TUMTraf-V2X is second choice. It would need tracks computed from one sensor set only. Ask its authors which license holds.

Neither dataset contains V2X text. Any claim would still be written by us, and the results would test motion evidence, not language.

Sources: [DAIR-V2X](https://github.com/AIR-THU/DAIR-V2X), [V2X-Seq](https://github.com/AIR-THU/DAIR-V2X-Seq), [V2X-Seq paper](https://arxiv.org/abs/2305.05938), [TUMTraf-V2X page](https://tum-traffic-dataset.github.io/tumtraf-v2x/), [development kit](https://github.com/tum-traffic-dataset/tum-traffic-dataset-dev-kit), [TUMTraf-V2X paper](https://arxiv.org/abs/2403.01316).
