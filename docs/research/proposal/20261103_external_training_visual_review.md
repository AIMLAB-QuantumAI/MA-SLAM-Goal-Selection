---
tags: [MA-SLAM, IoTJ, review, training, visualization]
date: 2026-11-03
---

# TASK-144 external-map training and visualization review

## Verdict

**Bounded implementation review: PASS WITH LIMITATIONS.** The new 06 workflow provides explicitly gated preparation, isolated detached exploratory training, run-specific metrics/log monitoring, and reconnectable observation. Parent verification and synthetic fixture tests pass. No training was started, so there are no actual selected-run learning curves or performance results to review.

This support is not blocked by the unfinished physical transport profile, matched non-learning baselines, or paired confirmatory evaluator. It remains exploratory new-map training. Those unfinished scientific items prevent using training curves as evidence for a forwarding benefit, field performance, generalization, or a confirmatory SpatialUnion95 effect.

## 01, 02, and 06 source contract

The trusted `nb` CLI 0.0.10 read of 01 confirms a map preview using `viz.load_map` and `viz.plot_map` at cell 14, separate from reset-derived start-position visualization at cells 15–16. The current stored `DRY_RUN=False` means executing the old 01 training entry point can start training; this review did not execute 01. The new 06 map panels are static GT/mask plots and do not depict poses or an episode trajectory.

02 selects archived model and run artifacts by `MODEL_LABEL`, reads the archived manifest and log, and places analysis outputs under that model label. The new 06 monitor instead binds to the explicitly selected prepared run. `train.py` writes `metrics.jsonl` and `metrics.csv` rows with `mode`, `update`, `coverage`, `reward`, and PPO metrics including `policy_loss`, `value_loss`, `entropy`, and `approx_kl`. The monitor reads only the selected run's nested trainer metrics and its own `training.log`; it does not select the newest project-wide run. Partial JSONL lines are ignored, and absent values are not synthesized.

## Notebook cells and visual evidence

Stable cell IDs and 1-based notebook positions match the current execution guide:

| Position | Stable ID | Role |
|---:|---|---|
| 3 | `iotj-setup` | Environment and package checks |
| 5 | `iotj-settings` | Team, budget, CPU/CUDA, and default-off action switches |
| 7 | `iotj-plan` | Explicit train/validation preflight |
| 9 | `iotj-map-compare` | Legacy tiled-map reconstruction beside selected maps |
| 11 | `iotj-map-gallery` | Train/validation family gallery |
| 13 | `iotj-map-masks` | GT, evaluation, spawn, and source-unknown masks |
| 15 | `iotj-map-archive` | Read-only archived 02 `initial_map.png` |
| 17 | `iotj-prepare` | Optional fresh run preparation and verification |
| 19 | `iotj-launch` | Optional detached launch |
| 21 | `iotj-monitor` | Optional run-specific monitor |

The saved comparison and gallery outputs show the chosen 16-agent selection: 9 train IDs and 3 validation IDs. The representative IDs are the sorted first IDs per selected family, with no test/OOD IDs opened. All selected maps in this bundle are synthetic industrial examples: the train/validation office IDs are `synthetic_office__n016_b11000` and `synthetic_office__n016_b21000`; family labels include synthetic factory, logistics, and office. Their declared raster scale is 0.4 m per cell, giving 96 m by 64 m plot extents for 240 by 160 rasters. Those units are catalog declarations for synthetic inputs, not measured factory dimensions or physical-radio evidence.

The 01/02 comparison reconstructs the archived model's configured 5×5 tiled map using the current generator and its default `MapConfig()`/seed 0. `env.py` confirms that same default construction path. It is labeled a reconstruction, not recovered ground truth from the training run. The 02 image is read from the existing archived output and is not regenerated: model `20260930_180203_246x146_16agents_large16_C0_seed7_2000upd`, manifest SHA-256 `d47c84e99235be22c2a4b783ad345ee0961db64048cf09118f3404432d0362eb`, initial-image SHA-256 `14eaacd412af3b154548943d15441271dbd920014af2e5e4162be76061fae627`.

The two selected office map hashes printed by the comparison cell are `579285178cea35952f2b7bc8b4aaf2939c679e8393b1634c9bf2b54920118086` for train and `1f103c2b408058416a5c711fda171b4e21986262962259941e0dbbcd4cc5d18f` for validation. The gallery reports all 9/3 selected IDs and displays one representative per available family and split. Static figures show terrain/masks only; they do not imply that any plotted cell is a robot pose or that an episode was run.

## Gating, provenance, isolation, and monitor behavior

The 06 defaults keep `Q_PREPARE`, `Q_VALIDATE_PREPARED`, `Q_START_TRAINING`, and `Q_WATCH` false. The parent executed the safe prefix through zero-based cell index 20 in `env_2dsimul`; it exited 0, with no training, optimizer call, environment reset/step, protected map array, production preparation, or whole-notebook Run All. All four map figures were rendered and reviewed. Preflight for teams 4, 16, and 64 returned 9 train and 3 validation IDs each. The 4 GiB static working-set estimates were 0.525, 0.612, and 1.167 GiB respectively; these are estimates, not measured peak memory or FPS.

Preparation is opt-in and creates a fresh UUID run under the supplied output root. The corrected call path no longer adds a second `runs/active_exploration` directory. The run records the selected maps, map hashes, config, code-source hashes, and research-selection sidecar hash. Validation occurs again before launch. The trainer owns its exclusive launch/training locks and writes checkpoints and metrics inside the prepared run, avoiding the legacy shared checkpoint aliases. Duplicate starts are rejected; the design does not resume or overwrite a previous run.

The detached wrapper and inner trainer now use unbuffered output, hidden Windows process flags, and bounded thread environment variables. The status reader captures PID plus process creation time. It distinguishes `COMPLETE`, `FAILED`, `LOST`, and `UNKNOWN`; lost or inaccessible process identity is not treated as success. Watch interruption only closes the monitor; it does not signal or stop training. Reconnecting with the same run path rereads its log and partial metrics. If the wrapper disappears while a child may remain, child status is explicitly unknown.

The prepared-run manifest hashes Python sources, schema files, configuration, map manifest, and the research-selection sidecar. It does not persist a hash of the notebook file itself. The exact reviewed notebook hash is recorded below, but a future prepared run would not independently bind its Jupyter cell source; this is a reproducibility limitation, not a blocker for the gated exploratory workflow.

## Verification and evidence limits

Parent verification reports 30 passing focused tests across `tests/test_iotj_training.py` and `tests/test_iotj_workflow.py`. Fixtures and mocked processes cover 4/16/64 preparation contracts, source/sidecar drift, disabled gates, duplicate/failing launch, run-scoped partial metrics, watcher interruption/reconnection, and conservative liveness reporting. A separate benign hidden-child probe verified launcher exit while a generic child continued and logged; it did not invoke the trainer, simulator, optimizer, or GPU.

The static notebook execution and source/fixture checks demonstrate safe plumbing, not actual training throughput, convergence, checkpoint quality, transfer, generalization, physical network behavior, or field KPIs. The default sample budget is 100 updates × 128 rollout steps on CPU with validation every 10 updates over three validation episodes. Repeated validation is model-selection feedback, not a final independent evaluation. Transport uses synthetic tick parameters (including zero configured loss and propagation delay); no matched baseline or paired confirmatory protocol was executed.

## Source fingerprints

| Artifact | SHA-256 |
|---|---|
| `notebooks/06_train_external_maps.ipynb` | `9301943f63f0b9c9820716d97acaf843eec41877215374e56fcc2a84247802d7` |
| `sim2d/iotj_training.py` | `a56446bab390b6092cf32dbd5366a5144c2937c17f69e6abf89904fef5940cc9` |
| `sim2d/iotj_workflow.py` | `e0ab5350378df42610b90be46973c86f1c55803d4afb5ad1514340cc5df09e80` |
| `train.py` | `fe084608e98b15d90d82aa50158d4df243ffd576c5b318273841f7b5333154b0` |
| `sim2d/external_training.py` | `884e7c9c2ad212f3c6852aeed4b482291f86b471fd5f88cd187a0c101b88bc72` |

Evidence record: `docs/research/logs/raw/TASK-142_external-training-visual-notebook_20261103-153000+0900/verification.json` and `parent_tests.json`. No source, notebook, runtime, or test file was edited for this review.
