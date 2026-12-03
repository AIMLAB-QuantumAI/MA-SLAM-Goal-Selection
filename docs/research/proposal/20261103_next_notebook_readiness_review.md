# TASK-135 notebook readiness review

## Status

Source/API review is in progress. The `nb` CLI is unavailable in PATH, the project venv, uv tool directories, and user install directories per coordinator status. Notebook JSON has not been read or edited. Exact notebook cell labels and source-to-cell agreement remain unverified pending a trusted `nb` export and the coordinator's plan/cell-map cue.

## Implemented API contract

| Purpose | Implemented API | Execution effect and limits |
|---|---|---|
| Build per-arm PPO options | `sim2d.scale_suite.training_options(agents, case, seed, agent_budget)` | Returns an in-memory options dict; no environment, optimizer, or run directory is created. For a transport arm, caller must explicitly set `env_variant='component'`, `delivery_mode='transport'`, a valid JSON `transport_json`, `comm_json` with literal `enabled: true`, and `reward_json` with `frontier_utility_coef: 0`; the configuration contract requires local observation, KNN, grid, and relay policy `none`. |
| Select industrial train/validation data | `sim2d.map_sources_industrial.train_split_plan(...)` | Validates requested `team_size`/`track`, profile, split membership, and split disjointness; stamps `scale_track`, `team_size`, `agents_profile`, bundle/split hashes, and unit contract in the plan. |
| Cheap structural/resource preflight | `sim2d.scale_suite.preflight_scale(ppo_options, map_options, limit_gib=4., threads=2)` | Calls training config/map validation and a conservative static working-set estimate. No run directory, env reset/step, learning, rollout, evaluation, or GPU allocation. The estimate is not measured peak memory or throughput. |
| Create isolated prepared run | `sim2d.scale_suite.prepare_scale_run(ppo_options, map_options, output_root, track=...)` | Repeats preflight, then calls `prepare_run`: verifies inputs and writes a new timestamp+UUID directory containing map/config/identity manifests and `scale_protocol.json`. It does not call `train()`. |
| Read-only prepared-run validation | `scripts/train_external_maps.py --run-dir <path>` | Default CLI action calls `validate_prepared_run`; no `--train` means validation only. This rechecks input and source hashes before any trainer side effect. |
| Explicit isolated training | `scripts/train_external_maps.py --run-dir <path> --train` | Calls `launch_prepared_run`, validates the run and training contract, refuses pre-existing outputs, creates `TRAINING_STARTED.lock` exclusively, changes cwd to the unique run directory, and only then calls `train(cfg)`. A notebook gate must default false and guard this separate command. |
| Stream/detach and watch | `scripts/nb_utils.py:run_streaming`, `start_detached`, `watch_log` | Generic process helpers are available; `start_detached` returns PID/log/time and `watch_log` resumes from that handle. They do not themselves establish experiment ownership. Keep the run-dir path and handle together; launch only the isolated CLI from the selected interpreter. |

Use `sys.executable` (`scripts/nb_utils.PYTHON`) only when the active kernel is explicitly verified as `env_2dsimul`; otherwise use the explicit `env_2dsimul` interpreter. `scripts/nb_settings.TrainSettings` configures the legacy `train.py` path and does not replace the prepared external-map API.

## Selection, provenance, and freezing gaps

`sim2d.scale_suite.select_map_options(root, agents, track, families)` returns only `map_root`, `catalog_path`, train/validation IDs, and `spawn_clearance_cells`. It selects profile-size IDs (`agents` for `density_matched`, 128 for `fixed_world`) but does not itself stamp track/profile/split/bundle/unit provenance. The richer `train_split_plan` validates and stamps these, but its full returned plan is not a drop-in `map_options` argument: `external_training.prepare_run` rebuilds through generic `external_maps.build_map_plan`, and `prepare_scale_run` writes only its caller-supplied `track` into `scale_protocol.json`. Therefore `select_map_options` plus `prepare_scale_run(track=...)` gives useful but separately asserted provenance; preserve/validate the exact selection metadata and profile in the notebook or add an API that carries the stamped plan into the prepared identity. Do not imply that the split/bundle/unit contract from `train_split_plan` is automatically in `external_run.json`. Density-matched and fixed-world records must remain distinct.

The current `_collect_source_paths` snapshot includes root `*.py`, recursive `sim2d/**/*.py` and `sim2d/**/*.schema.json`, recursive `planners/**/*.py`, and only the named `scripts/train_external_maps.py`. It does **not** include arbitrary `scripts/*.py` helpers, notebook JSON, or helpers elsewhere. Therefore a newly added helper under `scripts/` is not source-frozen unless TASK-129's collector is expanded or the helper is explicitly recorded. Prepared runs validate every recorded source hash, but do not discover source files added after preparation. The notebook plan must not promise helper freezing based on directory location alone.

Transport config remains a simulator emulation. Time is simulator ticks and `rate_bps` is bits per tick. TASK-131/132 do not validate a physical Wi-Fi rate or connect a `NetworkProfile` to the training call site. A configured transport rate must never be reported as measured Wi-Fi.

The industrial bundle's raw source IDs, split roles, native shape, and 0.4 m/cell metadata must remain identifiable. The stated unit contract does not make `sensor_range_m` or `travel_distance_m` physical meters at runtime; current runtime distances are cell units unless explicitly translated by a separately validated adapter. Keep `train`, `validation`, `test_id`, `test_family`, and `test_industrial_sim` separate; no held-out/OOD data belongs in preparation or pilot training.

## Diagnostic notebook 07 primary evidence paths

The current source-backed diagnostic is `scripts/spatial_endpoint_diagnostic.py`, limited by its API to an explicitly supplied horizon of 1–8 **decisions** and an output directory. The actual TASK-127 primary result is `docs/research/logs/raw/TASK-127_moving-endpoint_20261103-023124+0900/diagnostic/result.json`; `config-detail.json` is beside it in the `diagnostic/` child, while `pytest.txt` is in the TASK-127 raw root. The result records one synthetic component-map pair with both arms moving. Its decision horizon and the transport clock are separate quantities; the latter advances independently (the recorded clock sequence was 1, 9, 15, 21, 27). This is a bounded diagnostic, not Wi-Fi measurement or confirmatory evidence. Do not treat notebook 07 outputs as training outcomes.

### TASK-135 factual correction

The initial TASK-135 primary log used shorthand that misplaced `pytest.txt` beside the diagnostic result. It also called the decision horizon a simulator-tick horizon. The corrected locations and distinction above are authoritative; the original TASK-135 primary log is preserved unchanged. This correction is recorded in the TASK-136 primary log and index entries.

## Stale notebook navigation claims

`notebooks/README.md` describes notebook 01 as the only training entry point and says its default `DRY_RUN=True` prevents training (lines 10, 16, 42). It describes notebook 01's cells 12/14 as direct `nb.start_training(...)` and `camp.run_grid(...)` execution (lines 58–70), says omitted `TOTAL_UPDATES` inherits 50,000, and warns both routes write fixed project checkpoints (line 11 and nearby sections). These are not safe navigation instructions for the new prepared external-map path. Supersede the notebook list and “only training starts here”/01-cell descriptions with explicit roles for 06 preparation, read-only validation, and separately gated isolated launch; label 07 as diagnostics with its current bounded evidence status. Preserve clearly historical claims only if dated and separated from current execution instructions. Do not edit README until notebook cells and the plan's cell map are available.

## Plan review and verdict

Reviewed the finalized `docs/plans/2026-11-03-iotj-next-research-plan.md`. Its research direction, evidence status, held-out boundary, synthetic tick units, missing baseline/profile/endpoint integration, 16/64 primary density-matched tracks, 4-agent engineering pilot, pilot-before-budget-lock sequence, and explicit user-started gated-action wording are consistent with the inspected sources. The plan now names the `train_split_plan` reference versus generic preflight/prepared-manifest signatures, requires comparison on actual record fields, and requires a hashed/revalidated industrial provenance sidecar. It also correctly states these are future implementation acceptance criteria; generic `prepare_run` does not already retain all top-level industrial stamps. Verdict: **PASS for the corrected plan and source/API contract**.

The assigned agent remains constrained from starting training, rollout, evaluation, GPU or pilot execution in this task. The plan correctly says exact notebook/cell numbers must come from trusted notebook inspection. Since `nb` is absent and no trusted export was provided, notebook update and cell-level verification remain NOT VERIFIED/BLOCKED. No cell names, indices, execution effects, or default gate values are asserted here.

## Notebook review result

**BLOCKED for exact cell-map/readiness verification; no notebook contents were read or changed.** Missing evidence is specifically: (a) trusted export of `notebooks/06_train_external_maps.ipynb` and `notebooks/07_component_task_environments.ipynb`, (b) the actual source of every advertised helper cell and its source-freeze treatment, (c) observed default values and control flow proving setup/preflight do not run, (d) explicit train-only gate and isolated CLI command/cell, (e) exact selected interpreter/kernel evidence, and (f) cell-label consistency with the revised plan and README. Do not treat nb's absence as evidence that those conditions fail or pass.

This is a source/API and plan review, not authorization for runtime execution. No training, rollout, evaluation, held-out/OOD access, GPU work, tool installation, notebook JSON parsing, or commits were performed.

## Source hashes at review snapshot

| Source | SHA-256 |
|---|---|
| `scripts/train_external_maps.py` | `A72D8BF3DF636DD7687C88B407D4A0E8752AC9617441746EE696B559A2FA2FCE` |
| `sim2d/external_training.py` | `884E7C9C2AD212F3C6852AEED4B482291F86B471FD5F88CD187A0C101B88BC72` |
| `sim2d/map_sources_industrial.py` | `04E2047BEC6610E031851D9DB016A4D1069BEEC08C1D3B610B2C8743FB1C203C` |
| `sim2d/scale_suite.py` | `133B24A0C76CDEA8D1A3ECA06CFEB23936AD0DBAF1093FE57E6FBC2C3C9CACD0` |
| `scripts/nb_utils.py` | `3109D1A297658402008156CD2875D65891778FBC94C04A07230117FDD167640C` |
| `scripts/nb_settings.py` | `A17CBB82308A87152E87742A49452B874B78884B4EA7009CD5AA59C0D4EC2631` |
| `train.py` | `FE084608E98B15D90D82AA50158D4DF243FFD576C5B318273841F7B5333154B0` |
| `notebooks/README.md` | `C7D2552853A6883B13660C72B7F5406A819816AB59E0C0D314811AA8E8C50015` |
| `docs/research/proposal/20261103_training_transport_config.md` | `1C3A3925BE52ED1E3CB7DAF7D039CB8452CDA590F50496E9EFFAB3D28E47160C` |
| `docs/research/proposal/20261103_transport_training_readiness.md` | `314FE7BD34ED0845154430E963DB9AE8D8B945631D3DF3C3457172F7DC6A8299` |
| `scripts/spatial_endpoint_diagnostic.py` | `5ED8FFFF7612DC07E834E91414FE694275CC978A6F293A8168F75F9BBBBF1EFE` |
