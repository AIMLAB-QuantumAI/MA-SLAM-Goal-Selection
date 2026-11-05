# TASK-125 transport-constrained training readiness audit

작성일: 2026-11-03. 정적 소스 감사이며 학습·평가·시뮬레이션·GPU 실행은 하지 않았다. 현재 trainer 경로에 ComponentMapEnv(delivery_mode="transport")와 고정 NetworkProfile 연결이 없어 verdict는 **BLOCKED**다.

## Verdict

**BLOCKED — 확증 학습 실행 준비가 되지 않았다.** Direct train.py/notebook 01 경로는 env_variant를 선택하지 않고, make_env는 delivery_mode와 transport_config를 생성자에 전달하지 않는다. ComponentMapEnv는 instant sharing을 기본으로 사용한다. Prepared external-map API는 env_variant와 train/validation map inputs를 notebook 01과 별도로 준비할 수 있지만 transport/profile 연결이 없고, industrial track provenance는 launcher path에 통합되지 않았다. Profile v1을 읽고 검증해 transport config로 변환하는 training call site도 없다.

아래의 wired는 코드에서 실제 전달 또는 인스턴스 필드 저장을 확인했다는 뜻이다. 출력 문구나 단순 CLI 인자 존재만으로 wiring을 추정하지 않았다.

## 설정 전파표

| 설정 | 소스 경로 및 실제 환경 연결 | 판정 |
|---|---|---|
| env_variant | PPOConfig 기본값은 shared이며 CLI parser/parse_args에는 항목이 없다 (train.py:103-104,1073-1118,1121-1158). make_env가 값을 읽어 variant factory를 호출하고 component면 ComponentMapEnv(**kwargs)를 생성한다 (train.py:432-445; sim2d/research_environments.py:78-84). Notebook 01 settings 셀 source도 env_variant를 전달하지 않는다 (notebooks/01_train_2d_ippo.ipynb, source 499-511). | **incompatible**: default shared이며 notebook/CLI에서 component 설정 불가 |
| delivery_mode | ComponentMapEnv 생성자는 기본 instant이며 self.delivery_mode에 저장한다 (sim2d/component_maps.py:120-128). train kwargs와 generic factory는 이 인자를 전달하지 않는다 (train.py:412-431; research_environments.py:78-84). | **missing**: 실제 인스턴스는 기본 instant |
| transport_config | train kwargs에 없고, ComponentMapEnv는 없으면 기본 TransportConfig를 사용한다 (train.py:412-431; sim2d/component_maps.py:120-128). | **missing** |
| profile identity/tick units | Profile은 schema_version, profile_id, seed, horizon_s, tick_seconds를 갖고 CommTransport 변환 시 tick_seconds=1 및 uniform links를 요구한다 (sim2d/network_emulation/profile.py:313-331,374-385,411-430). trainer에서 profile을 읽거나 변환하는 call site는 확인되지 않았다. | **missing** |
| Industrial manifest/split/track | Direct train.py/notebook 01 path: map_manifest is None by default; notebook 01 settings do not supply it (train.py:103; notebook 01 source 499-511). A supplied manifest opens train/validation through EpisodeMapEnv (train.py:432-440; sim2d/external_maps.py:173-210). Prepared external path: prepare_run(ppo_options, map_options) builds a manifest; map_options can select train/validation IDs or explicit paths and build_map_plan checks split/hash/geometry/group overlap (sim2d/external_training.py:19-33,58-71; sim2d/external_maps.py:108-167). env_variant can be supplied through ppo_options and is frozen in training_config.json (external_training.py:19-21,70-88). The separate industrial train_split_plan accepts explicit team size/track/split IDs, verifies profile and split, then builds a plan (sim2d/map_sources_industrial.py:465-509), but external_training does not call it or retain its top-level track metadata automatically. A caller can use that selector before preparation and pass selected catalog/map inputs, but end-to-end track identity in the prepared run is not source-verified. The launcher CLI itself accepts only an existing --run-dir and optional --train (scripts/train_external_maps.py:16-25). | **partial**: prepared API supports variant, generated manifest and train/validation inputs independently of notebook 01; industrial track selection is caller-composable but not integrated/stamped by prepared-run code |
| Industrial defaults | 팀 크기는 4,8,16,32,64,128, families는 office/factory/logistics, 0.4m/cell이다 (sim2d/industrial_maps.py:15-20). train seeds 11000-11002, validation 21000, test_id 31000, campus test_family 41000이며 Arena는 test_industrial_sim이다 (sim2d/industrial_maps.py:110-157). density_matched와 fixed_world 두 track, API default density_matched, fixed_world는 profile 128이다 (sim2d/map_sources_industrial.py:36-41,92-95,112-125). 단 active trainer는 자동 선택하지 않는다. 0.4m resolution은 metadata only이며 runtime 거리값은 cell 단위다 (map_sources_industrial.py:43-48). | **source verified; trainer selection missing** |
| team size | PPOConfig=4, CLI --num-agents, parse_args, make_env kwargs로 전달된다 (train.py:53,1085,1125-1126,412-414). 산업 map selector는 team/profile 조합을 검증한다 (map_sources_industrial.py:112-125,465-503). | **wired** 숫자만; 산업 profile은 manifest 없이는 미확인 |
| frontier_utility_coef | Reward preset/JSON이 RewardConfig로 만들어지고 환경 kwargs로 전달된다 (train.py:351-383,420). component training validator는 coefficient=0을 강제한다 (research_environments.py:40-50). 현재 notebook settings에 명시적 zero override는 없다 (notebook 01 source 499-511). | **partial**: 제약 wired, target value 미설정 |
| fault/reward | preset과 JSON override는 PPOConfig, CLI, _env_configs에서 환경 kwargs로 간다 (train.py:90-95,351-383,412-431,1093-1100). Protocol에 맞춘 고장 스케줄 및 reward 값의 frozen manifest는 확인되지 않았다. | **partial** |
| seed | 기본 7, CLI --seed, parse_args, execution config 및 환경 kwargs까지 전달된다 (train.py:78,403,412-431,1079,1137). paired eval seed registry와 학습 seed 수는 별도 미정이다. | **partial** |
| checkpoint/output | best/last checkpoint는 고정 checkpoints 경로에 기록되고, notebook helper는 중복 실행 시 덮어쓰기를 경고한다 (train.py:1015-1021; scripts/nb_utils.py:206-216). 이번 campaign을 위한 고유 checkpoint/log root 설정은 보이지 않는다. | **incompatible** |

## Protocol locks and gates

원 규칙은 유지한다. 일차 endpoint는 비SHUTDOWN 로봇 belief union의 arm-independent free-space 기준 T_union95이며, 첫 95% 도달 decision 수를 기록하고 H에서 검열한다. 성공률과 최종 coverage는 함께 보고 endpoint를 대체하지 않는다 (docs/research/proposal/20261102_confirmatory_protocol.md:16,37-42,50). 개선량은 **OFF minus ON**이다 (:18). 두 arm은 고장 노드의 센싱·저장 능력과 개입 전 저장내용이 같고 pair에서 forward_enabled만 바꾼다. ACTUATOR_FAILED 노드는 양쪽 union에 포함한다 (:24-26). 전체 성공은 16대와 64대 **각각**의 paired improvement 95% bootstrap CI 하한이 실용 효과 문턱을 엄격히 초과하고 success/final-coverage 저하 제한도 지킬 때만 인정한다 (:64-66).

SpatialUnion95 standalone utility는 현재 존재하지만, protocol-level conventions와 moving-run integration은 아직 선행 gate다 (:42,46; current implementation/contract below). Pilot 의존 미잠금 항목은 H, 주 반경, OFF 집계 규칙, noise-floor 기준 모델/seed pair, practical threshold, bootstrap 횟수, 최종 표본수, map/seed clustering과 추론 범위, 성공률/최종 coverage 비열등 한계 및 판정법이다 (:52-58,72-78). 제안된 5%는 잠긴 상수가 아니고, 2000–4000 bootstrap은 참고범위이며 실제 횟수는 미정이다. 시작 예산 16/64 × learned/non-learned × ON/OFF × 60 paired scenarios = 480 episodes는 pilot 이후 조정될 시작점이지 sufficiency나 최종 budget 선언이 아니다 (:76-78). 문서의 D+1/D+5 일정은 증거 제출/잠금 완료의 증거가 아니며 본 감사에서 pilot 근거와 잠금 기록을 확인하지 못했다.

Network-profile/1은 합성값이며 provenance.measured=false이고 claim label은 emulation이다 (profile.py:9-22,67-89,313-331; docs/research/proposal/20261103_network_profile_schema.md:182-188). Loopback socket/thread smoke는 무선 측정이나 validated wireless profile, frozen production campaign이 아니다. D의 독립 replay/profile freeze 완료 여부는 이 감사에서 확인하지 않았다. Codex feedback은 D profile freeze 이후 full E, budget/seed decisions, isolated destinations, source/profile/map/fault hashes를 요구한다 (docs/research/proposal/20261102_codex_priority_feedback.md:83-102).

## Prepared external-map path: available protections and limits

The prepared external path is a real alternative configuration path; the prior report understated project-wide capabilities by discussing only direct train.py/notebook 01. It accepts PPOConfig options (including env_variant) and map_options independently of notebook 01, creates a unique timestamp/UUID run directory, and writes a separate map manifest and training config (sim2d/external_training.py:19-33,58-71). It hashes the prepared manifest, config and selected source files and records package/Python versions (external_training.py:72-88). Validation checks those hashes, the maps, and train/validation split overlap before training (external_training.py:92-127). Launch requires a fresh isolated cwd, refuses existing output folders, creates TRAINING_STARTED.lock exclusively, changes cwd to the run directory, then calls train(cfg) (external_training.py:130-156; train.py:847-854). Thus train.py's fixed relative checkpoint names are run-directory-local for this path; the direct default notebook helper still launches train.py in the project cwd and warns that fixed checkpoints can be overwritten (scripts/nb_utils.py:206-216; train.py:1015-1021).

This protection does not complete the E transport contract: PPOConfig still has no delivery_mode, network-profile path or TransportConfig field, and the prepared runner identity labels communication as instant lossless component union (train.py:51-110; sim2d/external_training.py:79-87). The prepared source snapshot patterns are *.py, sim2d/*.py, planners/**/*.py, and scripts/train_external_maps.py (external_training.py:72-74). sim2d/network_emulation/*.py is nested below sim2d and therefore omitted by sim2d/*.py; its schema JSON is omitted too. This is a concrete source-freeze gap for any future run that depends on that profile package.

The industrial selector remains distinct. Its train_split_plan is reusable independently of notebook 01, but prepared-run code does not call it, preserve its chosen scale_track as a first-class identity field, or guarantee that supplied IDs share a team/profile track. Do not characterize all industrial selection as absent project-wide, and do not characterize prepared-run protections as campaign-ready without the missing track provenance and transport wiring.

## SpatialUnion95 current state

The earlier protocol document's statement that the evaluator is not yet written is now stale. TASK-124 added sim2d/coverage_metrics.py; its contract is docs/research/proposal/20261103_spatial_endpoint_contract.md, and TASK-124's primary log records 19 passing tests. The evaluator is standalone: it counts distinct eligible FREE cells across non-SHUTDOWN beliefs, includes ACTUATOR_FAILED, records decision 0 through H inclusive, returns H on nonattainment, and reports final coverage (coverage_metrics.py:9-76). This static audit did not rerun those tests. The code/contract do not supply a frozen confirmatory protocol: reset inclusion and early termination conventions are evaluator choices, map/mask pairing and caller clock/state correctness are caller obligations, and horizon/sample size/threshold/inference remain unset (spatial_endpoint_contract.md, paragraphs 3-4). No runner integration is present in that module, so the moving-decision integration/acceptance gate remains open. Preserve the existing protocol's OFF-minus-ON and strict separate 16/64 success rules. Terra separately owns moving diagnostic integration; this audit does not change those files.

## Minimal future wiring scope

별도 단일 구현 task 소유: train.py, notebook 01 launch/settings source, 필요 시 독립 config module 및 contract tests. ComponentMapEnv constructor/factory ownership은 별도 지정 없이는 건드리지 않는다.

1. Explicit config/CLI fields: industrial manifest, env_variant=component, delivery_mode=transport, profile file, team size, scale track, reward/fault config, seed, unique output/checkpoint root.
2. Before env creation parse/validate profile v1; persist profile_id, schema version, profile seed, tick_seconds and exact converted TransportConfig. Enforce existing conversion restrictions; do not infer profile identity from printed args.
3. For component mode only, pass delivery_mode and profile-derived transport_config through actual constructor. Record returned instance fields and map_report provenance; contract tests assert instantiated fields.
4. Build manifest via industrial selector with explicit track/team and train/validation split/hash provenance; keep holdout isolated. Explicitly set frontier_utility_coef=0.
5. Record faults/reward, source/config hashes, checkpoint selection and unique run destinations; avoid fixed-name collision.

## Bounded preflight and decisions needed

After wiring and D profile freeze, first validate config/manifest/profile without creating a run. Then under separate compute authorization, do bounded CPU env constructor/reset/step preflights for each selected team-size × track; record wall throughput, RSS and process/GPU occupancy. This audit ran no reset/step and selects no arbitrary cap. Use observed costs and pilot variance to set training seeds, evaluation pair count and total campaign cost before any confirmation run.

Still needed: disposable pilot/retraining decision; GPU-hours and wall-clock ceilings; training seed count; primary density_matched/fixed_world track(s); optional 4–128 scale matrix; pilot-based final pair count; and protocol lock values above. The 480-episode expression is only the declared starting budget.

## Scope and verdict

Static source read only: assigned trainer, helper, research environment, ComponentMapEnv, profile, industrial source selector/generator, manifest adapter, notebook 01 saved source, protocol/schema/priority docs and repository governance. No tests, notebook execution, runtime imports, environment instance, evaluation, simulation, training, process launch or GPU query. Provider transcripts were not execution evidence. Current bundle hashes, process/GPU state, notebook-kernel state, pilot D+1 evidence and D+5 lock completion remain unverified.

| Gate | Result |
|---|---|
| Source wiring and industrial defaults | PASS, static evidence |
| Protocol rules preserved and open locks identified | PASS, document evidence; lock completion unverified |
| Direct train.py/notebook 01 E path | FAIL: missing transport/profile controls; default shared/instant |
| Prepared external-map path | PARTIAL: isolated prep/manifest/split/hash/lock/output machinery available; missing transport/profile and integrated industrial track identity; nested profile source omitted from hash snapshot |
| Spatial endpoint | PARTIAL: standalone utility and 19 passing tests documented; current protocol conventions and moving integration not frozen/complete |
| Compute launch readiness | **BLOCKED** |

Correction log: docs/research/logs/TASK-128_transport-training-readiness-correction_20261103-023400+0900.md. Original TASK-125 primary log is preserved.
