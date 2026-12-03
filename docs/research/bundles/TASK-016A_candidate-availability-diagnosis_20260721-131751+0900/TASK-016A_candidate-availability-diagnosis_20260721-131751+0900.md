# TASK-016A Candidate Availability Diagnosis

## 1. Identity

- Task ID: `TASK-016A`
- Slug: `training-spawn-candidate-availability-diagnosis`
- Start timestamp: `2026-07-21T13:09:17+09:00`
- End timestamp: `2026-07-21T13:32:34+09:00`
- Status: `PASS`
- Actor: Codex
- Repository root: `C:\research\active_slam_rl_v3_with_viz_logs\active_slam_rl_v3`
- Ownership scope: project-owned TASK-016A diagnostic schema, capture/comparator tools, tests, audit evidence, repair-contract specification, task log, and index row. `environment/**` remained immutable third-party upstream.

## 2. Objective

Diagnose the seven TASK-016 reset candidate-availability failures with two fresh CUDA captures per scenario, distinguish shared candidate-slot generation from per-robot reachability, issue one source-backed verdict, and freeze—but not execute—the future v2 split-repair contract.

Explicit non-goals were modifying either split, selecting replacements, changing candidates, masks, planner costs, `K`, `MAX_GOAL_COST`, rewards or RRT behavior, calling external `step()`, running a policy/model/training episode, or adding an experiment row.

## 3. Pre-state

- TASK-016 had exactly one `PARTIAL` index row and a resolving primary log.
- `fixed_map_train_val_spawn_split_v1.json` contained 240 training and 60 model-selection-validation scenarios. Its file SHA-256 was `6084da5328ac4306fd625a6186d616ee3360c289930bfbafc6a010744370b082`; canonical split SHA-256 was `8c874244b1bb0db409da863bed53b2cd97725c17dacb47796b761db6036b3025`.
- `TR102`, `TR108`, `TR150`, `TR196`, `TR224`, `VA048`, and `VA056` each resolved exactly once and had no TASK-016 primary capture. The other 293 primaries and both required repeats existed.
- EXP-001, EXP-002, and EXP-003 each had one row; EXP-004 was absent.
- External snapshot: 207 files, 190,884,990 bytes; missing/extra/duplicate/malformed/mismatch all zero. Snapshot SHA-256: `7707ed4264ff6bdc705c0d08d5247641139ed9f80a2f7fde889dca60194d4277`.
- `isaac_marl/**` pre-state: 109 files, 58,813,662 bytes, framed SHA-256 `4ea025a2b7b34ed66fec9d5a1ab66660da7b484f6066e1bf322a2d1cd9a39bce`.
- Python `3.11.15`; PyTorch `2.7.0+cu128`; CUDA available on `NVIDIA GeForce RTX 5070 Ti`; torch intra/inter-op threads `12/12`; `OMP_NUM_THREADS` and `MKL_NUM_THREADS` unset.
- Git was unavailable (`git status --short` exit 128); this was non-blocking.
- All authorized implementation/audit/log paths except `TASK_LOG_INDEX.md` and the parent directories were absent.

Canonical protected pre-state hashes:

| Artifact | SHA-256 |
|---|---|
| TASK-016 split file | `6084da5328ac4306fd625a6186d616ee3360c289930bfbafc6a010744370b082` |
| TASK-016 validation JSON | `f60aed803f9e79529d994a25810bc439e34a864e33b4abdf442537817fdf0dd4` |
| TASK-016 primary log | `25d5c906f0d9ed6df9fb5d3db0042931f3642206b58f32bb5eafe278520bf600` |
| `spawn_split.py` | `877c1c89eea26ce2b35adef7d9236e82683718353842768c8105dfbf43152053` |
| `capture_training_spawn_reset.py` | `b3157f04ebb3874a6114851dc1a4db8ad50de6eb723e7ed17d782b4b525de7d9` |
| TASK-014 suite | `a58e3a4c943e060600e49045ef5b05e4184fb51ce101936f026f87b919794cee` |
| TASK-015 evaluation plan | `3dd18092b4d583f770893c6603bc8be5e5856584bdfcd0b8201939d2229cbf18` |
| TASK-015 aggregate | `f136f77bb79b60e9fa26eba9c1e3e0d4482572149acddf0853b767d18ea5a517` |
| `EXPERIMENT_LOG.md` | `653120e12c86ad5ba0c629e206d65ee03745cff931e4089fe19e97fea0a6c6cc` |
| `TASK_LOG_INDEX.md` | `3f337a6343c0964aaa24c0f385cb2a93992986b6e15d2519b2f03df3e5772dc7` |

## 4. Files inspected

Governance and protocol claims were read completely from `AGENTS.md`, `isaac_marl/AGENTS.md`, both named active-exploration skills, `PROJECT_SCOPE.md`, `DECISIONS.md`, the task-log template/index, `EXPERIMENT_LOG.md`, the TASK-014/TASK-015/TASK-016 primary logs, the TASK-016 audit JSON, the TASK-014 held-out suite, and the TASK-016 v1 split.

Project source facts were read from `spawn_split.py`, `capture_training_spawn_reset.py`, protected TASK-006 `observation_snapshot.py`, TASK-007 `boundary.py`/`runtime_reset.py`, and TASK-012 `assignment_strategy.py`. Vendor source facts were read as text from `config.py`, `env.py`, `frontier.py`, and `planner.py` before runtime execution. Vendor files were not imported during the source audit.

## 5. Plan

1. Gate on canonical TASK-016 evidence, complete v1 scenario/capture counts, vendor integrity, CUDA, and the validated interpreter.
2. Add one pure schema/verdict/repair-contract module, one failure-preserving reset capture tool, one pure comparator, and independently executable unit tests.
3. Run focused and protected regressions plus static prohibitions before real capture.
4. Run two fresh processes for each of the seven fixed scenarios; preserve failed candidate contracts.
5. Compare persisted evidence, audit exact source semantics, issue one verdict, and freeze the future repair contract.
6. Reverify vendor/protected state, write one primary log/raw directory/index row, and create no experiment row.

## 6. Work performed

Created a strict finite-JSON diagnostic contract with a common public error base, frozen evidence/comparison/diagnosis/repair dataclasses, deterministic a/b comparison gates, four-valued verdict logic, and atomic artifact persistence. Created a reset-only CUDA capture tool using the protected TASK-007 path and TASK-012 fingerprint functions. It records all bounded candidate summaries and intentionally persists a failed availability contract with exit 0. Created a pure comparator and source-backed JSON/Markdown diagnosis, plus the immutable future v2 repair specification.

Two implementation defects were exposed and corrected before final acceptance:

- The first three attempted captures completed runtime cleanup but failed schema validation because `module_origins` retained tuple values. No capture file was persisted. The capture serializer now emits JSON objects.
- The first comparator execution calculated the comparison but failed before writing because dataclass `mismatches` remained a tuple. No audit artifact was created. It now emits a JSON list.

An initial static check also incorrectly rejected a documentation-only `rollout` word, and the first post-verifier used a short TASK-015 result path. Both non-mutating checks were corrected and rerun. A cp949 console rendering attempt failed before the same line audit was rerun with ASCII backslash escaping. All failures, stderr, and corrected reruns are retained in the raw transcript.

### Exact failed scenario geometries

| ID | Split / stratum | Ordered spawns `(x,y)` | Scenario SHA-256 |
|---|---|---|---|
| TR102 | training / medium | `[[-5.449999999999999,2.5500000000000007],[3.0500000000000007,-7.449999999999999],[7.550000000000001,-7.949999999999999],[9.05,0.5500000000000007]]` | `00e703a7969585a5cb487fc76b2148ef20033e4c426b50d8a3350e6ddb6316c2` |
| TR108 | training / medium | `[[2.5500000000000007,-7.949999999999999],[5.050000000000001,2.0500000000000007],[6.050000000000001,2.5500000000000007],[-7.449999999999999,-7.949999999999999]]` | `64b0f997d9f32295e17bfec1e7846919e7f1a7fb22ac14e21a061a3e0fd09ecf` |
| TR150 | training / medium | `[[-4.949999999999999,-3.4499999999999993],[6.550000000000001,6.550000000000001],[7.550000000000001,6.550000000000001],[-4.449999999999999,0.5500000000000007]]` | `531ab1d654034978413e32f1e7d90cb0bfda641c511e1c9555016aec01564204` |
| TR196 | training / dispersed | `[[-7.449999999999999,6.050000000000001],[5.550000000000001,6.550000000000001],[6.550000000000001,-6.449999999999999],[-2.4499999999999993,6.550000000000001]]` | `0aaecc5e3c0ec43340491f91d1912ac5df5a512d32b66d6bc80f43cf17657971` |
| TR224 | training / dispersed | `[[-7.449999999999999,4.550000000000001],[2.0500000000000007,6.050000000000001],[6.550000000000001,-7.949999999999999],[11.05,2.0500000000000007]]` | `f0ee28e09f82b8a9cacbcf1449d314c107a74b14286440f260b34b2cdd787f78` |
| VA048 | model_selection_validation / dispersed | `[[-1.9499999999999993,6.050000000000001],[5.050000000000001,-6.949999999999999],[5.550000000000001,6.050000000000001],[-8.95,0.05000000000000071]]` | `96713235c56edb091b1d60e9d6d26765399057f6d83c1773b358106c983aa65f` |
| VA056 | model_selection_validation / dispersed | `[[-10.95,1.5500000000000007],[4.550000000000001,2.5500000000000007],[8.05,2.0500000000000007],[7.550000000000001,-7.449999999999999]]` | `ae6801b8a6fde5b19ed4d0370b4e0983e9c22f169f1d497234376cd1fc37c7df` |

### Candidate results and repeated-capture comparison

All a/b comparisons passed scenario hash, complete and eight field fingerprints, slots, valid/reachable counts, zero-valid indices, bounded candidate table, reachable hash/area, protocol, protected code hashes, and map hashes.

| ID | Real slots | Valid = reachable per robot | Unreachable real slots per robot | Zero valid/reachable | a/b reproducible | CPU hypothesis comparison |
|---|---:|---|---|---|---|---|
| TR102 | 32 | `[0,32,28,6]` | `[32,0,4,26]` | `[0]` | yes | exact |
| TR108 | 32 | `[21,0,0,32]` | `[11,32,32,0]` | `[1,2]` | yes | exact |
| TR150 | 32 | `[0,32,32,11]` | `[32,0,0,21]` | `[0]` | yes | hypothesis `[0,32,32,12]`; delta `[0,0,0,-1]` |
| TR196 | 32 | `[30,0,31,20]` | `[2,32,1,12]` | `[1]` | yes | exact |
| TR224 | 32 | `[32,2,30,0]` | `[0,30,2,32]` | `[3]` | yes | hypothesis `[32,3,29,0]`; delta `[0,-1,1,0]` |
| VA048 | 32 | `[7,32,0,32]` | `[25,0,32,0]` | `[2]` | yes | exact |
| VA056 | 32 | `[30,0,9,25]` | `[2,32,23,7]` | `[1]` | yes | exact |

Every capture had `valid_mask == real_candidate & reachable` with zero mismatches and reset bans source-declared inactive. Therefore the shared slot generator succeeded (32 real slots in every scenario), while at least one robot in every scenario had zero belief-space-reachable real candidates. The single verdict is `CONFIRMED_PER_ROBOT_REACHABILITY_STARVATION`.

### Complete and field fingerprints

The a and b fingerprints are identical for each row.

- TR102 complete `78890b2f135048704b573ac08c15b08c32771fb0aba0365c669f6693257df827`; pair `28006f44fc37ff34139978586070ec969efb3ac8b88f55605424f675465477bf`; candidate `440aa0b1ed0d83fa0c9c7899473522d07b94fb060b6839dd4fbb109da695d7be`; slot `28e00212cd812e6b58aac42ab108c034e374ceb32d424834f2190ac4bddff53f`; valid `e0d6ac28f1c09bd971c4fa7ad7cbc79ba8ea16d86d73fd8bc4c13931a3a2f587`; map `975d460f65514aa03c7583f88873bfe210d629beda5f18ab485128f5465da921`; scalars `4e725aa997892131d66e53a3c2f5eeff7d7238830185c80a7e5bda2ee3a579db`; robot type `1ccdd1009b96e3dbe53d40bf26f772ee68ee181ee68c15c96c5b2ed725e319aa`; scan `74bce09f4bdce36cde48f5e51ee84967e535f20303301899e67abdf550842e9b`.
- TR108 complete `530ff1695955fad303b72b88937ce9d9e52e912a276d24410b4792460df235f2`; pair `021fa79afc8fb661a58386d5544449358557555bcd1220b9a097554908789806`; candidate `4343e94bc449120fe53de3f1988954494e585912dc97dede8a118e883f04de0a`; slot `28e00212cd812e6b58aac42ab108c034e374ceb32d424834f2190ac4bddff53f`; valid `71143e8d20a66d044a7d2ab4a08979c79b10ef5918ae6b58488e280faf0566d0`; map `0c834311c8ca08a91fcceaa1f259b38c804506d5bf1ae08ecc1efe37583ccf63`; scalars `a3bee45729443c83d93f7f61d93561e5962b8df8a096978c68b398ef0314a6de`; robot type `1ccdd1009b96e3dbe53d40bf26f772ee68ee181ee68c15c96c5b2ed725e319aa`; scan `e4677392d979f063445c63f3824bee3c3db226c6e714220eedf98535e289c0d4`.
- TR150 complete `5cfd1a1e862b41206f2da09bb3fa8ccb81389249c214baeb19d0fad020a2a47e`; pair `7a58c4c095c1668df9c3d77d219b7a164905ce63106a14a4f73ae147f8aab779`; candidate `cc9bafefc2ba465aad0d8410df2cf3efc48ca335a4b1430b2ebe5052a6080728`; slot `28e00212cd812e6b58aac42ab108c034e374ceb32d424834f2190ac4bddff53f`; valid `649e2d76979c882df04cbab632d50f6781c22dfb1dc13f11338fac8351c20fca`; map `08333b7846541e0655869c27b9e53a21d44205fc7ef49dd5aab0159d8166a586`; scalars `ac8acb5a880fdae692f18dcf67f96e24eee7e40e089909bc471770102984483c`; robot type `1ccdd1009b96e3dbe53d40bf26f772ee68ee181ee68c15c96c5b2ed725e319aa`; scan `225531603a66ff3bbe2ca87233d089c908668077b9dbba01ba3537464e538992`.
- TR196 complete `26362a95da90bc298ed5f79295f119f5f76a9afa719046818d19891574177b25`; pair `4821c5bb7828a31d86cc8991396521716c04542c5f6f768a9df128e654280ce7`; candidate `3b96794495ba32c1dda0e25083ee64127ae19a4ebbedd70b5f25d16641788b3f`; slot `28e00212cd812e6b58aac42ab108c034e374ceb32d424834f2190ac4bddff53f`; valid `8935cdf6a9f3e55194239392c2678c2a5c067429f5664a28284e8253ccc1806e`; map `61350ad7e88b3784b8dae7ab90d2315bf63ed95a2433e637a27dd4936a34038f`; scalars `c9d6f6fd7f623a78f6e0a66d76a57a2eaf49c2c4867f43cfedea58729c36243a`; robot type `1ccdd1009b96e3dbe53d40bf26f772ee68ee181ee68c15c96c5b2ed725e319aa`; scan `03c76de95e36811401743f94cb978036976f21910b17c798613127e5ee58c026`.
- TR224 complete `fffb3129efe997b894125d0ba79c3176d87788ece19379cc9a046a9be82d4ec2`; pair `4d443055a47c405633b586e44b30df1b883ab2a0a4938963793b4e60bbb2edc6`; candidate `1dafb2a9aba2d21daf9b74145f646cdffb3e253075f0fb3b430f4cd9428b1785`; slot `28e00212cd812e6b58aac42ab108c034e374ceb32d424834f2190ac4bddff53f`; valid `167eb6cfe4582fa7b3cab09dd4248aba61f0a29974799080712bc74b697cb27f`; map `894a32cc239cb1e265899cbb8cb1296b628a535b8872d7e4ee55345bd8f25589`; scalars `07397e994efe072f9692611ae1b682765f0bbb6d1dc6325f68b84a64c82fe8a2`; robot type `1ccdd1009b96e3dbe53d40bf26f772ee68ee181ee68c15c96c5b2ed725e319aa`; scan `bb1fc55846a782ae7d7803f262ee0b9f5543a2619116dd1eeeeceed3c4530680`.
- VA048 complete `e316b4cfcc1f3ac04d549f338c5bf7c07ded9cd47be828de181f952777713052`; pair `f528cc3b3af375a7bfe419f43fe701efdc5cc35ecd1b372c4b9ee07680cfc796`; candidate `128f8236933854c762e40bd1f2f4b194e0c7ce1a5003dbb759168fb0a87c71d1`; slot `28e00212cd812e6b58aac42ab108c034e374ceb32d424834f2190ac4bddff53f`; valid `1573347c791294c35cff1fdfd7b28790e90a0be27e90d3d9915328a7c96b3935`; map `c94b9c603386ea847310bf9680ec3a13491dfa1bc0259fc2a05e0adde90a80f8`; scalars `723e1acdf19678be6b835352695c189ae8890ef1912141a0dc179c0f1a45eba8`; robot type `1ccdd1009b96e3dbe53d40bf26f772ee68ee181ee68c15c96c5b2ed725e319aa`; scan `f19b449483ed0f6dfa5c35e08346c2d44ace95649cb3782df2490d38d6da052b`.
- VA056 complete `cf5518be22c041e7bc4dbe025c7faff1001bbe727da98fb391529e1c667fd4d6`; pair `b78080693a5267b56dfbb9488b7bdf1ed62fdaf091a528cd283d74334455426e`; candidate `f749bab568ce7815b6cf3c2267bceed2faf5cd3ae6dcc2cef19ff6a93c453739`; slot `28e00212cd812e6b58aac42ab108c034e374ceb32d424834f2190ac4bddff53f`; valid `b945357fc63fea0f8844e3e2e570bc3758de4713ab3c8c6126eade8857b42041`; map `a766a123b56f821ae00e02919de60f782757469e7e186847a8572eacddf1d680`; scalars `7b379ed76745b534a0f94b7bf0ee5b4d1135c8cdf6d7fda02b5c2f40dca62984`; robot type `1ccdd1009b96e3dbe53d40bf26f772ee68ee181ee68c15c96c5b2ed725e319aa`; scan `eb044ed6b13117fd69d8b1969956364e2dac80dd15724ca108e3bb04e21659a6`.

### Source semantics and exact references

- Candidate refresh and shared slot population: `environment/rrt_marl/marl_explore/env.py:74-96`.
- Global frontier detection: `environment/rrt_marl/marl_explore/frontier.py:20-32`.
- Per-robot belief-space planner distance/cost: `environment/rrt_marl/marl_explore/env.py:83-96` and `environment/rrt_marl/marl_explore/planner.py:83-138`.
- Robot-specific action mask `real & reach & not_banned`, plus always-valid IDLE: `environment/rrt_marl/marl_explore/env.py:104-113`.
- Reset ban initialization and the constructor-reset refresh/get-observation path: `environment/rrt_marl/marl_explore/env.py:55-71`.
- Candidate feature/mask assembly and returned observation dictionary: `environment/rrt_marl/marl_explore/env.py:376-427`.
- `K`, IDLE action index, `MIN_FRONTIER_CLUSTER`, and `MAX_GOAL_COST`: `environment/rrt_marl/marl_explore/config.py:70-80`.

The ground-truth reachable component is the map-level component persisted through the redirected cache; it is not the action mask. Initial belief-space path reachability is the robot/candidate planner result bounded by `MAX_GOAL_COST`. Global frontier detection builds the shared K-slot candidate representation. Robot-specific validity then applies real, reachable, and not-banned predicates; IDLE is the separate always-valid final action.

### Frozen split-repair contract

The repair contract keeps `POHANG-SPAWN-TRAIN-VAL-V1` immutable historical `PARTIAL` evidence and proposes a separate `POHANG-SPAWN-TRAIN-VAL-V2` path without creating it. It replaces only the seven IDs with exact quotas training-medium 3, training-dispersed 2, validation-dispersed 2; leaves all 293 other IDs/spawns/hashes/split classifications and every compact scenario unchanged; enforces TASK-014 geometry, 1.50 m held-out, 1.00 m v2 registry, stratum/split, slot/robot/edge, and fingerprint gates; regenerates the deterministic 12,000 pool; records every rejected reserve; forbids threshold relaxation and policy-outcome input; and permits reuse of at most 293 captures only through exact scenario/hash/spawn/map/seed/code/schema/reachable/fingerprint gates. Replacements require fresh captures and training/validation repeats. Removed geometries remain diagnostic evidence.

Contract path: `docs/research/audits/TASK-016A_SPLIT_REPAIR_CONTRACT.json`; file SHA-256 `ac79da6af1fef4401ce9e91cc788188f7225d71b2d1d982ff4af6d9f06a4a8a3`; canonical contract SHA-256 `5d1e9f8bb753995a4b45b26b1a017390da24d1c2f62f877dc0728b1292a06438`.

## 7. Commands and evidence

The exact ordered command transcript, exit codes, relevant stdout/stderr, failed attempts, and corrected reruns are at `docs/research/logs/raw/TASK-016A_candidate-availability-diagnosis_20260721-131751+0900/01_command-transcript.txt` (SHA-256 `bf0a9d3bf3e4e4631b5e875bc9e9b3516d4ede22da6093cfc7ab09e861d0a694`).

The exact successful capture commands were the following, each with `PYTHONDONTWRITEBYTECODE=1`, `PYTHONHASHSEED=2026072010`, and the validated interpreter:

```text
python -B isaac_marl/tools/capture_failed_spawn_candidate_diagnostic.py --split isaac_marl/configs/active_exploration/fixed_map_train_val_spawn_split_v1.json --scenario-id TR102 --capture-id TR102-a --seed 2026072010 --output docs/research/logs/raw/TASK-016A_candidate-availability-diagnosis_20260721-131751+0900/captures/TR102-a.json
python -B isaac_marl/tools/capture_failed_spawn_candidate_diagnostic.py --split isaac_marl/configs/active_exploration/fixed_map_train_val_spawn_split_v1.json --scenario-id TR102 --capture-id TR102-b --seed 2026072010 --output docs/research/logs/raw/TASK-016A_candidate-availability-diagnosis_20260721-131751+0900/captures/TR102-b.json
python -B isaac_marl/tools/capture_failed_spawn_candidate_diagnostic.py --split isaac_marl/configs/active_exploration/fixed_map_train_val_spawn_split_v1.json --scenario-id TR108 --capture-id TR108-a --seed 2026072010 --output docs/research/logs/raw/TASK-016A_candidate-availability-diagnosis_20260721-131751+0900/captures/TR108-a.json
python -B isaac_marl/tools/capture_failed_spawn_candidate_diagnostic.py --split isaac_marl/configs/active_exploration/fixed_map_train_val_spawn_split_v1.json --scenario-id TR108 --capture-id TR108-b --seed 2026072010 --output docs/research/logs/raw/TASK-016A_candidate-availability-diagnosis_20260721-131751+0900/captures/TR108-b.json
python -B isaac_marl/tools/capture_failed_spawn_candidate_diagnostic.py --split isaac_marl/configs/active_exploration/fixed_map_train_val_spawn_split_v1.json --scenario-id TR150 --capture-id TR150-a --seed 2026072010 --output docs/research/logs/raw/TASK-016A_candidate-availability-diagnosis_20260721-131751+0900/captures/TR150-a.json
python -B isaac_marl/tools/capture_failed_spawn_candidate_diagnostic.py --split isaac_marl/configs/active_exploration/fixed_map_train_val_spawn_split_v1.json --scenario-id TR150 --capture-id TR150-b --seed 2026072010 --output docs/research/logs/raw/TASK-016A_candidate-availability-diagnosis_20260721-131751+0900/captures/TR150-b.json
python -B isaac_marl/tools/capture_failed_spawn_candidate_diagnostic.py --split isaac_marl/configs/active_exploration/fixed_map_train_val_spawn_split_v1.json --scenario-id TR196 --capture-id TR196-a --seed 2026072010 --output docs/research/logs/raw/TASK-016A_candidate-availability-diagnosis_20260721-131751+0900/captures/TR196-a.json
python -B isaac_marl/tools/capture_failed_spawn_candidate_diagnostic.py --split isaac_marl/configs/active_exploration/fixed_map_train_val_spawn_split_v1.json --scenario-id TR196 --capture-id TR196-b --seed 2026072010 --output docs/research/logs/raw/TASK-016A_candidate-availability-diagnosis_20260721-131751+0900/captures/TR196-b.json
python -B isaac_marl/tools/capture_failed_spawn_candidate_diagnostic.py --split isaac_marl/configs/active_exploration/fixed_map_train_val_spawn_split_v1.json --scenario-id TR224 --capture-id TR224-a --seed 2026072010 --output docs/research/logs/raw/TASK-016A_candidate-availability-diagnosis_20260721-131751+0900/captures/TR224-a.json
python -B isaac_marl/tools/capture_failed_spawn_candidate_diagnostic.py --split isaac_marl/configs/active_exploration/fixed_map_train_val_spawn_split_v1.json --scenario-id TR224 --capture-id TR224-b --seed 2026072010 --output docs/research/logs/raw/TASK-016A_candidate-availability-diagnosis_20260721-131751+0900/captures/TR224-b.json
python -B isaac_marl/tools/capture_failed_spawn_candidate_diagnostic.py --split isaac_marl/configs/active_exploration/fixed_map_train_val_spawn_split_v1.json --scenario-id VA048 --capture-id VA048-a --seed 2026072010 --output docs/research/logs/raw/TASK-016A_candidate-availability-diagnosis_20260721-131751+0900/captures/VA048-a.json
python -B isaac_marl/tools/capture_failed_spawn_candidate_diagnostic.py --split isaac_marl/configs/active_exploration/fixed_map_train_val_spawn_split_v1.json --scenario-id VA048 --capture-id VA048-b --seed 2026072010 --output docs/research/logs/raw/TASK-016A_candidate-availability-diagnosis_20260721-131751+0900/captures/VA048-b.json
python -B isaac_marl/tools/capture_failed_spawn_candidate_diagnostic.py --split isaac_marl/configs/active_exploration/fixed_map_train_val_spawn_split_v1.json --scenario-id VA056 --capture-id VA056-a --seed 2026072010 --output docs/research/logs/raw/TASK-016A_candidate-availability-diagnosis_20260721-131751+0900/captures/VA056-a.json
python -B isaac_marl/tools/capture_failed_spawn_candidate_diagnostic.py --split isaac_marl/configs/active_exploration/fixed_map_train_val_spawn_split_v1.json --scenario-id VA056 --capture-id VA056-b --seed 2026072010 --output docs/research/logs/raw/TASK-016A_candidate-availability-diagnosis_20260721-131751+0900/captures/VA056-b.json
```

- All 14 corrected capture commands exited 0. Each constructed exactly one vendor environment, used one constructor-internal reset, performed zero explicit resets, invoked project `get_obs()` once, and called external `step()` zero times.
- Focused TASK-016A tests: 19/19 passed; final run exit 0.
- TASK-016 regression: 43/43 passed; exit 0.
- TASK-014 regression: 49/49 passed; exit 0.
- TASK-007 regression: 40/40 passed; exit 0.
- Static prohibitions: final exit 0, three files parsed, zero prohibited imports/calls.
- Corrected comparator: exit 0; 14 captures, seven reproducible pairs, verdict confirmed; five of seven CPU count hypotheses exact.
- Corrected post-verifier: exit 0; vendor/canonical/capture/repair and no-v2/no-runtime-output gates passed.

## 8. Acceptance criteria results

| Criterion | Result (`PASS`, `FAIL`, `NOT VERIFIED`) | Evidence |
|---|---|---|
| Fourteen fresh CUDA captures persisted | PASS | 14 JSON files; 268,588 bytes; manifest SHA-256 `b59b53c82d600812fa207dc8d0a24df7fd9d8cd43b0d85cea541a4ab525678b1` |
| Failed candidate contracts preserved | PASS | all captures exit 0 with `candidate_contract_passed=false` and explicit reasons |
| Repeated-capture determinism resolved | PASS | all seven complete/field/table/reachable/protocol/code/map comparisons passed |
| Exact zero-valid/zero-reachable robots measured | PASS | scenario table; equal for all seven |
| Slot vs per-robot reachability distinguished | PASS | all scenarios had 32 real slots; starvation tied to zero reachability |
| Source semantics cited | PASS | exact line ranges recorded above and in Markdown diagnosis |
| One permitted verdict issued | PASS | `CONFIRMED_PER_ROBOT_REACHABILITY_STARVATION` |
| Repair contract complete and immutable | PASS | canonical hash and 3/2/2 contract verified |
| v1 split byte-identical; no v2 created | PASS | canonical hashes exact; v2 path absent |
| No external step, episode, inference, or training | PASS | capture protocols and static checks; counts below |
| Vendor integrity exact | PASS | 207 files, 190,884,990 bytes, zero issues before/after every capture and final verifier |
| Protected regressions | PASS | focused 19, TASK-016 43, TASK-014 49, TASK-007 40 |
| No experiment row | PASS | `EXPERIMENT_LOG.md` byte-identical; EXP-004 absent |
| Exactly one log/raw/index row | PASS | final logging verification |

## 9. Diff and risk summary

Created implementation/test/tool files (pre-state absent → post hash):

- `isaac_marl/isaac_marl/training/candidate_availability_audit.py` → `9a26d671920a90d2e9bfacfe85a1af949a94c40c270bd4d186e552ee003e597c`
- `isaac_marl/tests/test_candidate_availability_audit.py` → `71945ec97dce19fcd17d076197904cf896cabe2c7e4b6e9c6e4638985cfa1c39`
- `isaac_marl/tools/capture_failed_spawn_candidate_diagnostic.py` → `307d39c924a6695de9e1974b936b801ea4e37e186062a6f095baf8ee165cbd3c`
- `isaac_marl/tools/compare_failed_spawn_candidate_diagnostics.py` → `99e6406e77935c76ed893fa282f429fc2451333ed638a71b86de54f306f98ca0`

Created audit/log evidence:

- `docs/research/audits/TASK-016A_CANDIDATE_AVAILABILITY_DIAGNOSIS.json` → `365e010ab7131752aa647ce1fe3c82e45f6cf768d0761e146c4b23671ec385a8`; canonical SHA-256 `4d3d3cc2b447a9021a1e7ad39baa7d4def2b403449c5136ea8662ff37de49f7a`
- `docs/research/audits/TASK-016A_CANDIDATE_AVAILABILITY_DIAGNOSIS.md` → `f24e85f404996019dc20c988eaab05f4b22ab74dc759c71740d2180489891fe6`
- `docs/research/audits/TASK-016A_SPLIT_REPAIR_CONTRACT.json` → `ac79da6af1fef4401ce9e91cc788188f7225d71b2d1d982ff4af6d9f06a4a8a3`
- 14 capture JSON files under the one raw `captures/` directory; individual hashes are recorded in the transcript and diagnosis JSON.
- `01_command-transcript.txt` → `bf0a9d3bf3e4e4631b5e875bc9e9b3516d4ede22da6093cfc7ab09e861d0a694`.
- This primary log and exactly one `TASK_LOG_INDEX.md` row were added. `TASK_LOG_INDEX.md` was the only pre-existing file modified.

The current `isaac_marl/**` state is 113 files, 58,892,825 bytes, framed SHA-256 `a5397286add8d90f4426fabd790f9555e1a98a90dd9d0de87572d630cf4996c1`. Excluding exactly the four authorized new files reproduces the pre-state fingerprint exactly, proving all previous `isaac_marl/**` files—including protected runtime and TASK-014/TASK-015 implementation/artifacts there—remained byte-identical.

Protected snapshot/reset/fingerprint hashes were identical across all captures and at postcheck: `boundary.py` `0614c59360056750334aadc9dd6425e55807b57d5a8d17e8c2539e8ea7ef8050`; `observation_snapshot.py` `2f6415db4b26060801f410a236bfe43db2f58985cafe0783f83d60482e552df6`; `runtime_reset.py` `ba250bfad261e77eab0e5a99bf92d24822789d32ca1f2e134e42399730dc377e`; `assignment_strategy.py` `d53c661119b6c11725fdd4ae960c7e038d621d9f8863f1643df56f67dbf72a9c`.

No external file, split, prior log, EXP record, cache, bytecode, checkpoint, result, plot, policy artifact, or transient sandbox was added or changed. Git diff commands were unavailable because the repository has no `.git` metadata; complete hashes/fingerprints substitute for Git evidence.

Carried limitation: TASK-016A measures deterministic reset-time candidate feasibility only. It does not establish policy performance or episode behavior. The CPU review hypothesis differed by one candidate at TR150 robot 3 and by `[-1,+1]` across TR224 robots 1/2; fresh a/b CUDA evidence was exact in both cases and is authoritative for this task.

## 10. Unverified facts and blockers

- Git status/diff cannot be verified because Git metadata is unavailable; this is explicitly non-blocking.
- No blocker remains.
- TASK-016A does not verify whether a future reserve replacement improves policy outcomes; policy outcomes are intentionally prohibited as split-selection inputs.

## 11. Final result

Status `PASS`. Seven deterministic failures are confirmed as per-robot belief-space reachability starvation rather than candidate-slot generation failure. The v1 split remains immutable `PARTIAL` history, no replacement was selected, and no v2 split was created.

Runtime totals for the accepted 14 captures: environment constructions 14; constructor-internal resets 14; explicit resets 0; project `get_obs()` calls 14; external steps 0; policy episodes 0; model inferences 0; training runs 0. The three pre-correction schema-failure processes also performed no explicit reset or external step and removed their sandboxes, but are not counted as accepted captures.

- Primary log: `docs/research/logs/TASK-016A_candidate-availability-diagnosis_20260721-131751+0900.md`
- Task-log index: `docs/research/TASK_LOG_INDEX.md` (exactly one TASK-016A row)
- Diagnosis JSON: `docs/research/audits/TASK-016A_CANDIDATE_AVAILABILITY_DIAGNOSIS.json`
- Diagnosis Markdown: `docs/research/audits/TASK-016A_CANDIDATE_AVAILABILITY_DIAGNOSIS.md`
- Repair contract: `docs/research/audits/TASK-016A_SPLIT_REPAIR_CONTRACT.json`
- Raw directory: `docs/research/logs/raw/TASK-016A_candidate-availability-diagnosis_20260721-131751+0900/`
- Raw transcript: `docs/research/logs/raw/TASK-016A_candidate-availability-diagnosis_20260721-131751+0900/01_command-transcript.txt`
