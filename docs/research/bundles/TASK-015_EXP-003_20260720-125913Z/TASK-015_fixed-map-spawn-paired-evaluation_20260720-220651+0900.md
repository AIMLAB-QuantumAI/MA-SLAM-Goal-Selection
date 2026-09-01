# TASK-015: Counterbalanced Paired Fixed-Map Spawn Evaluation

## 1. Identity

- Task ID: `TASK-015`
- Slug: `fixed-map-spawn-paired-evaluation`
- Experiment ID: `EXP-003`
- Start timestamp: `2026-07-20T21:46:26+09:00`
- Evaluation-plan timestamp: `2026-07-20T12:59:13Z`
- End timestamp: `2026-07-20T22:06:51+09:00`
- Status: `PASS`
- Actor: Codex
- Repository root: `C:\research\active_slam_rl_v3_with_viz_logs\active_slam_rl_v3`
- Ownership scope: project-owned evaluation implementation under `isaac_marl/**`, evaluation results under `results/active_exploration/**`, and research evidence under `docs/research/**`. `environment/**` remained immutable third-party material.

## 2. Objective

Implement and execute one predeclared, counterbalanced, paired exact-versus-canonical-greedy evaluation over all 16 validated held-out scenarios in `POHANG-SPAWN-EVAL-V1`. Each scenario was one paired unit. Each strategy ran once in a separate fresh Python process; comparisons used persisted artifacts only; the aggregate used deterministic paired scenario resampling.

Explicit non-goals were training, model inference, utility tuning, another heuristic or robot order, reward/candidate/map/RRT changes, solver changes, checkpointing, plots, CSV output, p-values, a composite score, a winner declaration, or population-generalization claims.

## 3. Pre-state

- TASK-014 index row count: 1. Primary log resolved to `docs/research/logs/TASK-014_fixed-map-spawn-suite_20260720-193310+0900.md`; its recorded task-index post-hash was present.
- Suite file: `isaac_marl/configs/active_exploration/fixed_map_spawn_suite_v1.json`, SHA-256 `a58e3a4c943e060600e49045ef5b05e4184fb51ce101936f026f87b919794cee`.
- Canonical suite SHA-256: `a50fd9918d8da0da72b167dffbf3d04cd669b5f9aa8c5e79efd55e6b90d47d24`.
- TASK-014 validation SHA-256: `9b456f6c711819a5674a99f65eb48a98bb5f412591d94a250accff9c250b9def`; validation passed with 16 unique scenario hashes, 16 unique initial fingerprints, S00/S08 repeat gates passed, one reachable component, and candidate availability passed.
- `EXP-001` and `EXP-002` each existed once in the experiment log; `EXP-003` row/root count was 0.
- Vendor snapshot SHA-256: `7707ed4264ff6bdc705c0d08d5247641139ed9f80a2f7fde889dca60194d4277`; 207 expected and current files, 190,884,990 bytes, with zero malformed, duplicate, missing, extra, or mismatched entries and no vendor cache/bytecode.
- Project pre-fingerprint: 96 files, 58,030,901 bytes, deterministic framed SHA-256 `2d65ef015d4b826325b85eb6ccd3c34023f8c80ddfc450361a34289de0da31f3`.
- Runtime: `C:\Users\minjs\anaconda3\envs\env_isaaclab\python.exe`, Python 3.11.15, PyTorch 2.7.0+cu128, CUDA available on `NVIDIA GeForce RTX 5070 Ti`, torch thread counts 12/12, `OMP_NUM_THREADS` and `MKL_NUM_THREADS` unset.
- Historical artifact hashes preserved:
  - EXP-001 rollout: `49582a98c6e449f2a646df8721b965a5c96d72d14c3a22b2bb61b336f68de8df`.
  - EXP-002 comparison: `c259e30096104bef307fbd788c03e6fe6633fba7a1bcf8bb9c08b9803b3e6e67`.
  - EXP-002 exact rollout: `3d59bc0938e181732889ff9aff08d99fd1f9247e9a888d457675d90f54b62430`.
  - EXP-002 greedy rollout: `3350403d5c9fe73fe8aee1dddd8f42a61b29c4047398249ba629e02773803d54`.
- Git was unavailable because the repository root has no `.git`; this was non-blocking and Git was not initialized.

## 4. Files inspected

Governance/research claims were read from `AGENTS.md`, `isaac_marl/AGENTS.md`, the named single-change and evidence-review skills, `docs/research/PROJECT_SCOPE.md`, `docs/research/DECISIONS.md`, `TASK_LOG_TEMPLATE.md`, `TASK_LOG_INDEX.md`, TASK-012 through TASK-014 logs/raw evidence, `EXPERIMENT_LOG.md`, the TASK-014 suite validation, and vendor provenance/snapshot files.

Source facts were read from the protected TASK-003 through TASK-014 runtime/evaluation modules and tools, especially `boundary.py`, `runtime_reset.py`, `runtime_session.py`, `observation_snapshot.py`, `heuristic_utility.py`, `matching_problem.py`, `exact_matching.py`, `greedy_sequential.py`, `assignment_strategy.py`, `heuristic_rollout.py`, `paired_qualification.py`, `spawn_suite.py`, and their tests/tools. External files were only hashed or read as data; no external Python package was imported by pure comparison/statistics tools.

## 5. Plan

1. Gate TASK-014, suite, validation, CUDA, vendor integrity, historical experiments, and EXP-003 absence.
2. Implement pure plan/serialization/comparison/statistics logic plus four bounded tools and standard-library unit tests.
3. Pass focused and protected regression tests before real execution.
4. Create one immutable plan exactly once and freeze all plan-hashed code.
5. Execute S00 through S15 in order, with the fixed 8/8 process counterbalance; after each two-run pair, compare persisted artifacts and verify vendor/plan/transient integrity.
6. Aggregate exactly once, independently recompute all endpoints/statistics, append one experiment row and task row, create one primary log/raw transcript, and construct the requested copy bundle outside the strict EXP-003 result root.

Acceptance required 32 real strategy episodes, 16 valid pairs, 32 TASK-014 fingerprint matches, strict finite JSON, correct n=16 and n=15 analyses, no retry/tuning, cleanup, and unchanged vendor/protected/historical evidence. Strategy outcome direction was not a task-validity gate.

## 6. Work performed

### Implementation

- Created `isaac_marl/isaac_marl/evaluation/spawn_suite_evaluation.py`, a pure standard-library/NumPy artifact/statistics module with the required public error hierarchy, frozen data/config types, strict finite JSON, atomic JSON writes, immutable-plan validation, explicit rich-result serialization, pair gates, endpoint definitions, deterministic bootstrap, Cohen's dz, paired rank-biserial effect size, binary success tables, complete/partial aggregate handling, strata, and run-order diagnostics.
- Created plan, fresh-process scenario-run, pure comparison, and pure aggregate tools. No project Python tool starts a subprocess.
- Created 55 focused unittest cases covering all predeclared gates, formulas, statistics fixtures, exclusions, and static prohibitions.
- The plan was created once at `results/active_exploration/assignment_strategy_spawn_suite/EXP-003_20260720-125913Z/evaluation_plan.json`, 34,995 bytes, SHA-256 `3dd18092b4d583f770893c6603bc8be5e5856584bdfcd0b8201939d2229cbf18`, and was unchanged thereafter.

### Fixed protocol

- Suite/map: `POHANG-SPAWN-EVAL-V1`, `environment/rrt_marl/map_pohang_open.pgm`, `environment/rrt_marl/map_pohang_open.yaml`.
- `E/R/K=1/4/32`, cell `0.10`, `cuda:0`, seed and `PYTHONHASHSEED=2026072010`, maximum 60 decisions.
- Utility `3.0*information_gain - 1.0*path_cost`, IDLE `0.0`, greedy order `(0,1,2,3)`, all-zero headings.
- Exact-first: S00, S02, S04, S06, S08, S10, S12, S14. Greedy-first: S01, S03, S05, S07, S09, S11, S13, S15.
- Primary endpoint: `(sum(c_1..c_T) + (60-T)*c_T)/60`, with `1<=T<=60`, terminal transition coverage carried forward, and no post-auto-reset snapshot used. This is a restricted decision-index coverage mean, not simulated-time AUC.
- Secondary directions: higher is better for final/max coverage, total delta area, team return, and success; lower is better for restricted decisions-to-95, distance, collision events/rounds, and decisions. Unreached 95% is 61.
- Bootstrap: NumPy Generator seed `2026072015`, 20,000 paired scenario resamples, 95% percentile interval.
- Interval interpretation: “Descriptive paired scenario-resampling interval conditional on the deterministic POHANG-SPAWN-EVAL-V1 suite; not a population-generalization confidence interval.”

### Scenario provenance, fingerprints, outcomes, and raw differences

For every line below, both the exact and greedy observed initial fingerprints equaled the displayed TASK-014 expected `fp`, and `pair_valid=true`. Outcome vectors are `[success,end_reason,decisions,final_coverage,team_return,total_distance,collision_robot_events]`.

```text
S00_baseline baseline exact-first hash=597af3395bd394e7cdaa4c22f1b857a7b9aa9821e9ea9d493770b6079c7dca04 spawns=[[8.0,-2.5],[8.0,0.0],[8.0,2.7],[8.0,-5.0]] fp=c4b30e98ff64122b54439bc681a4a344795e03f96f04ebeba97716afbbd61496 exact=[true,terminated,6,0.9815879464,5.7108712569,165.7834908962,0] greedy=[true,terminated,8,0.9994611144,-4.1424376518,160.1876139641,13]
S01 compact greedy-first hash=0024e5605deb20ececb73eb9e45347d744991a69ff09e16bab7080e086be6aa6 spawns=[[-5.949999999999999,-4.949999999999999],[-1.9499999999999993,-6.949999999999999],[0.5500000000000007,-7.449999999999999],[3.0500000000000007,-6.949999999999999]] fp=104d708eb71691a6e2cc2716b1ae5795e7c8dfc6a8966fea9bb568f1fbc95611 exact=[true,terminated,4,0.9982935190,10.1272805035,108.1670813560,0] greedy=[true,terminated,4,0.9982935190,9.9091454744,112.4700207710,0]
S02 compact exact-first hash=8a23238225d3e51e6cef75747977c4faab8d96c8260de3b5ef27b1a35cfb8328 spawns=[[4.550000000000001,6.050000000000001],[6.050000000000001,6.550000000000001],[9.05,2.5500000000000007],[-6.449999999999999,6.550000000000001]] fp=20efd028435185fc851a349307de3e9560da2cc77e9cf74c23226320f8ba2940 exact=[true,terminated,6,0.9974402785,3.7835863978,146.7613453269,2] greedy=[true,terminated,5,0.9993712902,5.4727315381,134.3258959651,0]
S03 compact greedy-first hash=08b4309d043b4ae68f9e7870b7e499bae6de386ab4a217014b6a137a2e968e9d spawns=[[-10.95,-7.449999999999999],[-5.949999999999999,5.550000000000001],[-2.4499999999999993,6.050000000000001],[-10.95,-1.4499999999999993]] fp=f8c5373ef7f6f3a35ed9ef56d3911ebd39013bf5f08dc0335bdabccdcfa1eecd exact=[true,terminated,5,0.9501975775,5.0338119417,141.9715976715,0] greedy=[true,terminated,7,0.9501975775,0.8396433145,137.9995908141,12]
S04 compact exact-first hash=fd2a0e043a1a2ea0d9e6bad0189aec8b0d386b5beeef2cdab57c0e4604e7b3b3 spawns=[[-9.95,-2.4499999999999993],[-9.45,-0.9499999999999993],[-7.949999999999999,-0.4499999999999993],[9.05,-0.4499999999999993]] fp=87dbee365f9f494df35952594ea700de09cca11506e02cc07bb348e5dbbef3e2 exact=[true,terminated,13,0.9991018772,-8.6064327285,140.2405895442,34] greedy=[true,terminated,8,0.9507814050,1.6326726675,114.9554262012,16]
S05 compact greedy-first hash=1e160bcc594068d82dc854ee68fda479cd5ef4a7b368a23726425b1b65b37ecc spawns=[[5.050000000000001,-7.449999999999999],[7.050000000000001,6.550000000000001],[11.05,2.0500000000000007],[9.05,-0.4499999999999993]] fp=61fb567a03a3558d951e9baa09a544b5654bbe32f07de88ca9db7b46dd528971 exact=[true,terminated,4,0.9845967293,0.2472879291,156.8109214306,4] greedy=[true,terminated,5,0.9960032105,0.1671096534,147.9275251031,8]
S06 medium exact-first hash=0031d5d323f3d92cf62287ce93def9efece6889e1279be1ecdac1ce74df9f9c9 spawns=[[-7.449999999999999,-6.949999999999999],[5.050000000000001,0.05000000000000071],[5.550000000000001,-1.4499999999999993],[-7.449999999999999,0.5500000000000007]] fp=bb2a9e7578bdf6a6d3f2ef4bf5b3cc9ec8035a98301f4df9a7468bd7b7d0417b exact=[true,terminated,3,0.9897161722,5.0684409142,86.9220018387,0] greedy=[true,terminated,3,0.9898508787,4.2812319100,82.5504343510,2]
S07 medium greedy-first hash=e806624ed7c987c7e048da81af9bc93263e51061b8df9511883e85699060689c spawns=[[-10.95,-1.4499999999999993],[-10.45,-2.4499999999999993],[-8.45,2.5500000000000007],[10.05,0.05000000000000071]] fp=be6829b28d47ccae550d0ec41ade4618fc635183993c7a286ce7271869d55bcc exact=[false,truncated,17,0.9425184131,-19.7929714024,129.3402522504,43] greedy=[true,terminated,8,0.9937578440,-7.2115970552,161.4667730629,18]
S08 medium exact-first hash=95dfb5f00050de2b8e74c024660006da107647148fcadd1f22faae79e548d953 spawns=[[5.550000000000001,3.5500000000000007],[8.05,-0.9499999999999993],[10.55,2.0500000000000007],[-8.95,-6.949999999999999]] fp=7418b74a853d59e067b37cdcbd21a46967e03d50fb8cc31e3f47aa3ce4ce206f exact=[true,terminated,7,1.0,2.1967868358,145.0602713004,10] greedy=[true,terminated,6,0.9507364631,-0.4235803634,149.8166044354,8]
S09 medium greedy-first hash=37e0203a291647185409de6525fce9989e36d2c3e930a70a5585573a902ef748 spawns=[[-6.949999999999999,5.550000000000001],[-2.9499999999999993,-7.949999999999999],[3.5500000000000007,6.050000000000001],[-9.45,-0.9499999999999993]] fp=6fd597664a6d9d83300d25ed7c431ce95a6ebb781a29fc88c28c4c1795e2ebe8 exact=[true,terminated,14,0.9963175654,0.7252871245,121.0459492803,28] greedy=[true,terminated,14,0.9963175654,0.6729732305,121.0850016475,28]
S10 medium exact-first hash=44a6fcb043ff4af3997cf37ef244f642c260050cdd2661b6f315efe7b18d52d6 spawns=[[-9.45,-6.949999999999999],[-9.45,-2.9499999999999993],[10.05,1.5500000000000007],[-4.949999999999999,-5.45]] fp=fba656e148a1aba63f88cbf23932f81355ba843f7914592bdd851ec14f21aceb exact=[true,terminated,6,0.9506466389,-3.1016467214,88.0757744908,12] greedy=[true,terminated,6,0.9508262873,-3.1580499709,88.1651046574,12]
S11 dispersed greedy-first hash=003c5257e12e6d691a78a8978472a79977aafd6b055647ea8500aa5391e87c57 spawns=[[-5.949999999999999,3.5500000000000007],[-4.949999999999999,-1.4499999999999993],[8.55,-7.949999999999999],[-9.45,-5.45]] fp=74811ef1c82b5449f0a374c001ec06008a1c4580850e8c131d54ba32540d5094 exact=[true,terminated,4,0.9954194427,5.2378211468,87.4577952772,4] greedy=[true,terminated,3,0.9747619629,6.6317803264,72.7666229010,0]
S12 dispersed exact-first hash=f76461d0188be8e96f0672a32a93307f7265b29d30b5723ff5a6876485c48a84 spawns=[[-10.45,-6.449999999999999],[-5.949999999999999,6.550000000000001],[3.5500000000000007,-7.949999999999999],[10.55,2.5500000000000007]] fp=ec339db078703f45e02a5885e2ed62affbb7482834ebae399c093dc30adba67b exact=[true,terminated,3,0.9665439129,-3.0254670084,85.8611771166,6] greedy=[true,terminated,3,0.9707652330,-3.6802534908,87.4910628498,6]
S13 dispersed greedy-first hash=5a288f77c34001931b948b79de333bccdcb232f35a62ec7395247d2b415ab92f spawns=[[-10.45,-6.449999999999999],[-9.45,-6.449999999999999],[-6.949999999999999,6.050000000000001],[2.5500000000000007,6.550000000000001]] fp=edee8b49e676abfc59f15c95bc2f11e95febfbf0e9534dd352c504bc982e6ce7 exact=[true,terminated,6,0.9989671111,3.7686022073,118.4413625300,6] greedy=[false,truncated,24,0.9409017563,-23.5206936598,174.7344352379,47]
S14 dispersed exact-first hash=7da78aead7c53e6538110fe7403f076759d8aab8d1cbb0ee7d93339172eb2969 spawns=[[7.050000000000001,-7.949999999999999],[9.55,1.0500000000000007],[11.05,0.5500000000000007],[-10.95,-6.949999999999999]] fp=0ae2994b4b714329f1047868fa0942074c8c4b4cb27fca1dee3ff3f566aabb07 exact=[true,terminated,8,0.9597628713,-1.5675225556,117.0854167938,18] greedy=[true,terminated,8,0.9981138706,-8.4491421208,134.0417747051,17]
S15 dispersed greedy-first hash=300865cc14047f0dce7f3c1b8b120ba0b48abd16dda1aca194efc961faf3df0a spawns=[[-9.45,2.0500000000000007],[0.05000000000000071,5.550000000000001],[10.55,1.0500000000000007],[10.55,2.5500000000000007]] fp=33252f10bde163e96a38411b67507b454f438c935fd262c6aa7733e0e6e3e2e2 exact=[true,terminated,3,0.9965870380,9.7728279829,58.4952994585,0] greedy=[true,terminated,3,0.9965870380,9.7728279829,58.4952994585,0]
```

Raw exact-minus-greedy arrays below use this fixed metric order:

```text
[restricted_coverage_auc_60,final_transition_coverage,maximum_transition_coverage,total_delta_area,cumulative_team_return,episode_success,restricted_decisions_to_95,total_distance,collision_robot_events,collision_rounds,decisions_executed,real_selections,idle_selections,idle_fraction,all_idle_rounds,cumulative_exact_minus_greedy_assignment_utility,assignment_disagreement_rounds,robot_decision_assignment_differences,exact_solver_latency_seconds_total,greedy_solver_latency_seconds_total]
S00 [-0.008732248842716173,-0.017873167991638184,-0.017873167991638184,-3.9799957275390625,9.853308908641338,0,-2,5.595876932144165,-13,-7,-2,-9,1,0.0625,0,-0.21723270416259766,-4,-12,-0.38981899997452274,-0.0070257000043056905]
S01 [0,0,0,0,0.2181350290775299,0,0,-4.302939414978027,0,0,0,0,0,0,0,0,0,0,-0.0026331000262871385,-0.00003239989746361971]
S02 [-0.0035903453826904297,-0.00193101167678833,-0.00193101167678833,-0.42999267578125,-1.689145140349865,0,1,12.435449361801147,2,1,1,3,1,0.016666666666666663,0,0.03523969650268555,4,8,-0.04735099995741621,-0.0029455000767484307]
S03 [0.000038920839627643034,0,0,0,4.1941686272621155,0,-2,3.972006857395172,-12,-6,-2,-9,1,0.0642857142857143,0,0.13995623588562012,-2,-3,-0.1842630000319332,-0.003900399955455214]
S04 [0.033892439802487684,0.048320472240448,0.048320472240448,10.759994506835938,-10.239105395972729,0,5,25.28516334295273,18,4,5,20,0,0,0,0.030193805694580078,3,13,0.2714698998024687,0.006419400044251233]
S05 [-0.009705985585848453,-0.011406481266021729,-0.011406481266021729,-2.5399932861328125,0.08017827570438385,0,-1,8.883396327495575,-4,-2,-1,-4,0,0,0,0.0000002384185791015625,0,0,-0.07699970004614443,-0.0023212999803945422]
S06 [-0.000035910805066374785,-0.0001347064971923828,-0.0001347064971923828,-0.029998779296875,0.7872090041637421,0,0,4.371567487716675,-2,-1,0,0,0,0,0,0,0,0,-0.004169799969531596,-0.0003279999364167452]
S07 [-0.04380649228890743,-0.05123943090438843,-0.05123943090438843,-11.410003662109375,-12.58137434720993,-1,53,-32.126520812511444,25,10,9,31,5,0.056985294117647065,0,-1.2253546714782715,4,5,0.5216359000187367,0.011716999928466976]
S08 [0.04500780204931887,0.04926353693008423,0.04926353693008423,10.970001220703125,2.6203671991825104,0,1,-4.756333135068417,2,1,1,4,0,0,0,-0.2756481170654297,-2,-6,0.05990020005265251,0.00077039998723194]
S09 [0,0,0,0,0.05231389403343201,0,0,-0.039052367210388184,0,0,0,0,0,0,0,0,0,0,0.09987850015750155,0.000578699866309762]
S10 [-0.00017665326595306396,-0.00017964839935302734,-0.00017964839935302734,-0.0399932861328125,0.05640324950218201,0,0,-0.08933016657829285,0,0,0,0,0,0,0,-0.03083515167236328,-1,-2,0.09838919993489981,0.002363900071941316]
S11 [0.01803787549336744,0.020657479763031006,0.020657479763031006,4.5999908447265625,-1.393959179520607,0,1,14.691172376275063,4,2,1,4,0,0,0,0.14766550064086914,1,2,0.24894590000621974,0.004782200034242123]
S12 [-0.0036494970321655495,-0.004221320152282715,-0.004221320152282715,-0.94000244140625,0.6547864824533463,0,0,-1.629885733127594,0,0,0,0,0,0,0,-0.00000095367431640625,0,-1,0.09532239992404357,0.0024929000064730644]
S13 [0.07071205973625183,0.05806535482406616,0.05806535482406616,12.930007934570312,27.289295867085457,1,-55,-56.29307270795107,-41,-16,-18,-44,-28,-0.26041666666666663,0,0.05130290985107422,-10,-22,-1.0423103999928571,-0.023617600090801716]
S14 [-0.033185139298439026,-0.03835099935531616,-0.03835099935531616,-8.539993286132812,6.881619565188885,0,0,-16.956357911229134,1,1,0,1,-1,-0.03125,0,0.01571345329284668,0,-2,-0.06461590004619211,-0.0011310999398119748]
S15 [0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0.021358400059398264,0.0003149001859128475]
```

### Aggregate statistics

Counts are exact-favorable/tie/greedy-favorable after applying each metric direction.

| n=16 metric | Direction | Exact mean | Greedy mean | Raw mean difference | 95% paired bootstrap interval | dz | Rank-biserial | Counts |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| restricted coverage AUC60 | higher | 0.971107033 | 0.967056606 | 0.004050427 | [-0.008517027, 0.017914452] | 0.146575 | -0.010989 | 5/3/8 |
| final coverage | higher | 0.981731068 | 0.978545438 | 0.003185630 | [-0.010444076, 0.017469163] | 0.108356 | -0.025641 | 4/4/8 |
| maximum coverage | higher | 0.981731068 | 0.978545438 | 0.003185630 | [-0.010444076, 0.017469163] | 0.108356 | -0.025641 | 4/4/8 |
| total delta area | higher | 105.326875 | 104.617498 | 0.709376 | [-2.325686, 3.890032] | 0.108356 | -0.025641 | 4/4/8 |
| team return | higher | 0.973660 | -0.700352 | 1.674013 | [-2.085168, 6.178614] | 0.192208 | 0.300000 | 11/1/4 |
| episode success | higher | 0.937500 | 0.937500 | 0 | [-0.1875, 0.1875] | 0 | 0 | 1/14/1 |
| restricted decisions to 95% | lower | 9.562500 | 9.500000 | 0.062500 | [-10.1875, 9.9375] | -0.003159 | 0 | 4/7/5 |
| total distance | lower | 118.595020 | 121.154949 | -2.559929 | [-12.583839, 5.704297] | 0.132697 | -0.016667 | 8/1/7 |
| collision robot-events | lower | 10.437500 | 11.687500 | -1.250000 | [-8.4375, 5.0] | 0.088939 | 0.045455 | 5/5/6 |
| collision rounds | lower | 4.500000 | 5.312500 | -0.812500 | [-3.625, 1.625] | 0.146970 | 0.090909 | 5/5/6 |
| decisions executed | lower | 6.812500 | 7.187500 | -0.375000 | [-3.3125, 1.875] | 0.069259 | 0 | 4/7/5 |

Binary success: exact 15, greedy 15, both 14, exact-only 1, greedy-only 1, neither 0, paired risk difference 0, paired bootstrap interval `[-0.1875,0.1875]`.

Generated-only n=15 sensitivity retained S01-S15. Primary AUC exact/greedy means were `0.971426508/0.966523903`, raw mean difference `0.004902605`, interval `[-0.008174145,0.019534172]`, dz `0.172716447`, rank-biserial `0.051282051`, counts `5/3/7`. Its binary successes were 14/15 for each strategy, with both 13, exact-only 1, greedy-only 1, neither 0, and risk-difference interval `[-0.2,0.2]`. All 11 n=15 numeric endpoint summaries are retained in `aggregate.json` and were independently recomputed.

Primary-AUC descriptive stratum summaries were: baseline n=1 exact/greedy/difference `0.966314907/0.975047156/-0.008732249`; compact n=5 `0.974905098/0.970778092/0.004127006`; medium n=5 `0.965155220/0.964957471/0.000197749`; dispersed n=5 `0.974219205/0.963836145/0.010383060`. No stratum interval was computed.

Primary-AUC process-order diagnostics were: exact-first n=8 difference mean `0.003691306`; greedy-first n=8 `0.004409547`. These are diagnostics for possible drift, not randomized or causal effects.

On exact-executed trajectories, mean cumulative exact-minus-greedy assignment utility was `0.179557517`, disagreement rounds `3.9375`, and robot-decision differences `9.125`. On greedy-executed trajectories the respective means were `0.262620002`, `4.375`, and `10.375`. Later counterfactual summaries are conditional on each executed trajectory and are not causal cross-run comparisons.

Mean recorded exact/greedy solver totals were `0.430666175/0.010071350` seconds on exact-executed trajectories and `0.455370019/0.010812762` on greedy-executed trajectories. Exact is always computed before greedy within a decision; GPU/thread/runtime effects are not isolated, so these latency fields do not support an algorithm-speed claim.

## 7. Commands and evidence

The exact ordered command record, exit codes, relevant stdout/stderr, all 32 fresh-process commands, 16 comparator commands, 16 post-pair integrity checks, aggregate command, test commands, and failed/inconclusive diagnostic commands are in:

`docs/research/logs/raw/TASK-015_fixed-map-spawn-paired-evaluation_20260720-220651+0900/01_command-transcript.txt`

Command groups in order:

1. Required file reads and TASK-014/vendor/EXP preconditions: exit 0.
2. AST parse: exit 0.
3. Focused tests: 55, exit 0.
4. Nine protected regression patterns: 49, 36, 17, 10, 33, 38, 32, 46, and 57 tests; every command exit 0.
5. Final CUDA/vendor/protected-code gate: exit 0.
6. Plan builder: one invocation, exit 0.
7. Strategy runners: 32 direct shell invocations in the prescribed scenario and process order; every invocation exit 0; no retry.
8. Scenario comparators: 16 invocations, every invocation exit 0.
9. Vendor/plan/transient verifier: 16 post-pair invocations, every invocation exit 0.
10. Aggregate: one invocation, exit 0.
11. Independent strict parsing/formula/bootstrap/effect/integrity verifier: exit 0.
12. Git status/diff checks: 128/129/129 because this is not a Git worktree; non-blocking.
13. Requested 22-file bundle construction: exit 0.
14. Final bundle/log/result/vendor/protected integrity verifier: exit 0; bundle comparison count 16 and source-copy hash mismatches 0.

No research execution command failed. One read-only `rg` wildcard invocation exited 1 because Windows wildcard expansion differed and was corrected with explicit paths. A quiet unittest count rerun showed PowerShell `NativeCommandError` formatting because unittest printed summaries on stderr, while all child/enclosing exit codes were 0.

Result manifest: `aggregate.json` contains paths, byte sizes, and SHA-256 for the plan, all 32 rollouts, and all 16 comparisons. The aggregate itself is 160,171 bytes, SHA-256 `f136f77bb79b60e9fa26eba9c1e3e0d4482572149acddf0853b767d18ea5a517`. Strict parsing covered exactly 50 JSON artifacts with no NaN or infinity.

## 8. Acceptance criteria results

| Criterion | Result | Evidence |
|---|---|---|
| TASK-014 suite/validation preconditions | PASS | Required file/canonical/validation hashes exact; 16 unique valid held-out scenarios |
| Vendor integrity | PASS | 207 files, 190,884,990 bytes, all issue counts 0 before, after each pair, and post-aggregate |
| Protected TASK-003 through TASK-014 evidence | PASS | 23 plan-hashed paths unchanged; suite/validation hashes exact |
| EXP-001/EXP-002 unchanged | PASS | Four pre/post hashes exact |
| One immutable pre-run plan | PASS | One file, hash `3dd18092...cbf18`, unchanged |
| 16 exact and 16 greedy fresh-process episodes | PASS | 32 runner artifacts/processes; exact steps 109, greedy steps 115 |
| Fixed 8/8 counterbalance and protocol | PASS | Plan validation plus artifacts |
| Initial fingerprint gates | PASS | 32/32 observed equal TASK-014 expected |
| First-decision paired gates | PASS | 16/16 comparisons, mismatch count 0 |
| Configured strategy alone executed | PASS | Explicit serialized executed columns/actions; counterfactual columns never labeled executed |
| Post-auto-reset snapshots excluded | PASS | Formula/unit tests and 32 artifacts |
| Strict finite JSON/layout | PASS | 50/50 strict parses; exact root/scenario/strategy layouts; no `.tmp` |
| Endpoint/statistics recomputation | PASS | 640 endpoint values plus n=16/n=15 summaries, bootstrap, dz, rank-biserial independently matched |
| No p-value/composite/winner output | PASS | Recursive aggregate key scan and static tests |
| Focused/protected tests | PASS | 55 focused plus 318 protected regression tests |
| Cleanup | PASS | 32 sandboxes removed; `.task_runtime` absent; no vendor modules remained in a process result |
| Experiment/task logging | PASS | One EXP-003 row, one TASK-015 row, one primary log, one raw directory |
| Requested copy bundle | PASS | 22 files: plan, 16 comparisons, aggregate, source, test, EXP-003 row, and final TASK-015 log; every source/copy hash matched |
| Prohibited research changes absent | PASS | No training/model/tuning/reward/candidate/map/RRT/checkpoint/plot work |

## 9. Diff and risk summary

Created project code/test/tool files:

- `isaac_marl/isaac_marl/evaluation/spawn_suite_evaluation.py` — SHA-256 `adfaeccc90620e8303b50c2d205323b6c6f5c420111f381f3e3d35b6cba07827`.
- `isaac_marl/tests/test_spawn_suite_evaluation.py` — `96fc4e3d4a3bd723f1a719be6fc45c4025d21827287a36890d1c144a4027de5a`.
- `isaac_marl/tools/build_spawn_suite_evaluation_plan.py` — `5decadd08294e605ff0c85fe95d0dcfa2452c1db0b9c92b464856c9bef2a12c0`.
- `isaac_marl/tools/run_spawn_suite_strategy.py` — `223d72c82029e1aaab25eebf5ee3bb741d191e191741e73e5244a9a57ad77ac2`.
- `isaac_marl/tools/compare_spawn_suite_pair.py` — `114143e549d1495de0239f72d7ae07eb83f82275fe6c9c92571e553cae9a2da2`.
- `isaac_marl/tools/aggregate_spawn_suite_evaluation.py` — `7e2f0338e1ffcd96051bc9fa262a5c3bff7f5177ff9ef6f3cf6e82ecd6b3bddb`.

Created result root: `results/active_exploration/assignment_strategy_spawn_suite/EXP-003_20260720-125913Z/`, containing exactly one plan, `scenarios/` with 16 exact/greedy/comparison triplets, and one aggregate (50 files total). Created this primary log and its one raw transcript. Modified append-only `docs/research/EXPERIMENT_LOG.md` and `docs/research/TASK_LOG_INDEX.md` once each.

The requested copy bundle is `docs/research/bundles/TASK-015_EXP-003_20260720-125913Z/`. It contains copies of the plan, aggregate, 16 comparisons, evaluation module, evaluation test, exact EXP-003 row, and this final primary log. It is outside the strict result root and does not alter scientific artifacts.

No file under `environment/**` changed. No protected TASK-003 through TASK-014 implementation, suite, validation, previous log, EXP-001, or EXP-002 file changed. No training/runtime policy/model code was modified. Git diff output was unavailable; complete hashes, pre/post fingerprints, strict layout checks, and the aggregate artifact manifest replace it.

Residual risks/limitations:

- Results are scenario-conditional on one fixed map and a deterministic designed suite; they are not a random sample of maps or all spawns.
- S00 uses TASK-014 canonical homogeneous-LoCoBot ordering, not the robot-indexed EXP-002 tuple.
- Initial fingerprints cover the eight project-visible tensors, not all hidden vendor state.
- Exact tied-optimum selection remains implementation-defined.
- Exact is computed before greedy inside every decision; the 8/8 fresh-process counterbalance only controls between-run order and does not remove intra-decision latency ordering.
- Both strategies use deterministic heuristic utilities, not a learned policy.
- No p-values or population confidence/generalization claims were produced.

## 10. Unverified facts and blockers

- No blockers remain for TASK-015.
- Population behavior beyond `POHANG-SPAWN-EVAL-V1`, other maps, randomized seeds, learned-policy behavior, and hidden vendor-state equality were not verified and are not claimed.
- Solver latency does not isolate algorithmic speed due to fixed exact-before-greedy calculation order, GPU synchronization, and system effects.

## 11. Final result

Status `PASS`: all 32 predeclared strategy episodes ran once, all 16 persisted-artifact pair gates passed, all 32 expected fingerprints matched, the n=16 primary and n=15 sensitivity aggregates verified independently, all sandboxes were removed, and vendor/protected/historical integrity remained exact. Outcome variation, including the S07 exact and S13 greedy truncations, was preserved without retry.

- Primary log: `docs/research/logs/TASK-015_fixed-map-spawn-paired-evaluation_20260720-220651+0900.md`
- Raw transcript: `docs/research/logs/raw/TASK-015_fixed-map-spawn-paired-evaluation_20260720-220651+0900/01_command-transcript.txt`
- Task index: `docs/research/TASK_LOG_INDEX.md` (exactly one TASK-015 row)
- Experiment log: `docs/research/EXPERIMENT_LOG.md` (exactly one EXP-003 row)
- Result root: `results/active_exploration/assignment_strategy_spawn_suite/EXP-003_20260720-125913Z/`
- Aggregate: `results/active_exploration/assignment_strategy_spawn_suite/EXP-003_20260720-125913Z/aggregate.json`
- Bundle: `docs/research/bundles/TASK-015_EXP-003_20260720-125913Z/`
