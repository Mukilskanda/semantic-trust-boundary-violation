# Documents

Current work is in [papers/revision](../papers/revision/CONTINUE.md). The reports here are older records. Many contain numbers that were later corrected, so check the [progress log](../papers/revision/PROGRESS_LOG.md) before quoting one.

| Folder | Contents |
|---|---|
| [guides](guides) | Onboarding, architecture decisions, interfaces, datasets, and how to write the [development scenes](guides/DEV_SCENE_AUTHORS.md) and the [sealed test](guides/SEALED_TEST_AUTHORS.md) |
| [plans](plans) | Revision plan, master plan and handoff |
| [evaluation](evaluation) | Benchmark, ablation, deployment and audit reports |
| [figures](figures) | Figure and table design reports |
| [manuscript](manuscript) | Paper changelogs, reviews and submission checks |
| [presentation](presentation) | Slides, script and reviews |

## Figures in the paper

Some older scripts write to the same file names with older data. After changing a paper figure, run only the script in this table, and check the numbers.

| Figure in `figures_generated/` | Script in `figures_generated/scripts/` |
|---|---|
| `fig_layer_responsibility.pdf` | `redesign_layer_responsibility.py` |
| `fig_attack_family_v25b.pdf` | `generate_attack_category_v25b.py`, not `generate_attack_family_v25b.py` |
| `fig_v25b_confusion_single.pdf` | `generate_v25b_confusion_single.py`, not `redesign_confusion.py` |
| `fig_pr_curve.pdf` | `generate_pr_curve_fig.py` |

## Moved on 30 December 2026

Older reports and recorded results still use the old paths. The commit before the move is `826679f1`.

| Old path | New path |
|---|---|
| `*.md`, `*.docx` and `*.pptx` in the root | `docs/`, except `README.md` and `CHANGELOG.md` |
| Evaluation and import scripts in the root | `scripts/` |
| `debug_b3.py`, `diagnose_b3_*.py`, `scratch_*.py`, `run_classifier.py`, `run_lolo_patch.py` | `scripts/archive/` |
| `test_system.py` | `tests/test_system.py` |
| `b1_bad_actors.json`, `b1_stress_test_batch.json` | `b1_scsv/fixtures/` |
| Logs, slide dumps and single outputs in the root | `archive/` |
| `figures/` | `figures/original/` |
| `figures_v2/`, `FINAL_FIGURES/`, `UPDATED_FIGURES/` | `figures/v2/`, `figures/final/`, `figures/updated/` |
| `figures_src/`, `tikz_figures/` | `figures/source/`, `figures/tikz/` |

`figures_generated/` did not move because every paper draft loads its figures from there. Run scripts from the repository root, for example `python scripts/run_veremi_evaluation.py`.
