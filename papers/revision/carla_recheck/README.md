# CARLA replay verification

Both checks replayed the same 4,000 recorded windows across 10 seeds (400 per seed). The replay measures decisions on recorded traffic. It does not measure live simulator latency.

Python 3.12.7, PyTorch 2.13.0+cu130, Transformers 5.13.1, NVIDIA GeForce RTX 4050 Laptop GPU. Both runs used CUDA, offline model loading and the default checkpoint at temperature 3.18.

Checkpoint SHA-256 `d126cc3cb998a4717fa833859c6affcd1320f4d60f38c3c98f9cf175720b3759`. The local weights matched the Git LFS pointer in both versions.

The replay commands below ran from each respective checkout with `HF_HUB_OFFLINE=1` and `USE_HUB_KERNELS=NO`.

## Copy 7

`paper/change-7-submission` at `df1f3820259248aaa640e3ae4b9a2a2d25e5137f`

[carla_copy7.csv](carla_copy7.csv) · [carla_copy7.json](carla_copy7.json)

```text
python -u papers/revision/carla_rescore.py deployment_eval/results/carla_paired/1798482113312408000 ../carla_copy7.csv
```

Last five console lines

```text
4000 windows, same as recorded: {'before': 3355, 'after': 4000}
before honest {'ACCEPT': 1574, 'CAUTION': 36}
before attack {'CAUTION': 819, 'ACCEPT': 771, 'REJECT': 800}
after honest {'ACCEPT': 394, 'CAUTION': 1216}
after attack {'CAUTION': 1590, 'REJECT': 800}
```

Across all eight columns, 0 of 4,000 rows differed from this branch’s saved `papers/revision/results/carla_hardmined.csv`.

## Copy 6

`paper/change-6-combine-main` at `8940cd5373586d69e1251c148dba03d56b097ba5`

[carla_copy6.csv](carla_copy6.csv) · [carla_copy6.json](carla_copy6.json)

```text
python -u papers/revision/carla_rescore.py deployment_eval/results/carla_paired/1798482113312408000 ../carla_copy6.csv
```

Last five console lines

```text
4000 windows, same as recorded: {'before': 3355, 'after': 4000}
before honest {'ACCEPT': 1574, 'CAUTION': 36}
before attack {'CAUTION': 819, 'ACCEPT': 771, 'REJECT': 800}
after honest {'ACCEPT': 394, 'CAUTION': 1216}
after attack {'CAUTION': 1590, 'REJECT': 800}
```

Across all eight columns, 0 of 4,000 rows differed from this branch’s saved `papers/revision/results/carla_hardmined.csv`.

## Comparison

0 of 4,000 rows differed between the two replays. The “same as recorded” counts above compare each replay with the original trace decisions.
