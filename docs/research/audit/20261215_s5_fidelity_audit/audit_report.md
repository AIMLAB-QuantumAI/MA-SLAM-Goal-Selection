판정: FAIL

# S5 최신 기준선 충실 구현 명세 v0.1 독립 감사 보고

## 0. 대상, 커밋, 건수

- 대상 파일: `docs/research/proposal/20261215_s5_baseline_fidelity_spec.md`(v0.1, 520행, git 미추적, 감사 시점 SHA-256 `0BBDB8C95DBCED124FE911A07DDF6C8D2B07A3ACB7C3CC53D945B8FB48661D55`).
- 저장소: 브랜치 `2d-simul-project`, `git rev-parse HEAD` = `da3738a82a504f9e08350ae8253a70edb7cbcee2`. 감사를 시작할 때 HEAD는 `8ee2cb409ee6e411222a6014136b856965c1743e`였고 그 사이 커밋 하나(`da3738a`)가 `generations/revisions/Gen.3.8.md`만 바꿨다. 감사한 코드와 문서는 두 커밋에서 같다.
- 건수: BLOCKER 0, MAJOR 6, MINOR 11, NOTE 9.
- 판정 근거: MAJOR가 6건이므로 FAIL이다. 여섯 건 중 네 건(KT, DW, 요약 끄기, IK 전달 방식)은 기준선을 원문보다 약하게 만드는 쪽으로 작용하고, 한 건(조정 노력)은 같은 방향의 공정성 문제이며, 한 건(GRID_KEYS)은 명세 자신의 불변 계약과 S4 도구를 깨뜨린다. 모두 명세 수정으로 고칠 수 있고 구현 전에 고치면 된다.

## 1. 읽은 것과 읽지 않은 것

읽은 것.
- 대상 명세 전체(1~520행).
- S5 설계 초안 `docs/research/proposal/20261215_s5_design_draft.md`의 3, 4, 7, 8절.
- S4 사전등록 `docs/research/proposal/20261207_gen38_prereg.md`의 3.5절 마지막 항목, 6.1절 회귀 표, 7.1~7.3절과 `.json`의 528-540행, 850-855행.
- S2 명세 `docs/research/proposal/20261201_s2_baseline_fidelity_spec.md`의 11절(11.2~11.6), 14절, 15.2절 제목.
- 원문 세 편의 추출본(`thesis/raw/`): Kang and Chung 2020 p.4~p.8, Chari 등 p.2~p.7, Diller 등(DORA) p.2~p.7. DORA 파일은 NUL 바이트 때문에 PowerShell `Select-String`과 Read로 읽고 쪽은 `--- Page N ---` 구분자로 정했다.
- 코드: `sim2d_gen3/share.py`, `sim2d_gen3/env.py`, 루트 `env.py`, `sim2d/faults.py`, `sim2d/component_maps.py`, `sim2d_gen3/metrics.py`, `sim2d_gen3/link_profiles.py`, `sim2d/research_environments.py`, `sim2d_gen3/rah_modules.py`, `sim2d_gen3/transport.py`, `sim2d_gen3/share_baselines/{__init__,arm,common}.py`, `sim2d_gen3/experiment/manifest.py`, `scripts/gen3/{eval_suite,tune_select,benchmark_s3_queue,benchmark_s4_tune}.py`, `scripts/gen3/analysis/g4_decide.py`의 일부, `tests/gen3/test_tune_select.py`의 해당 시험. 모두 명세가 인용한 줄과 그 주변만 읽었다.

읽지 않은 것.
- `outputs/` 전체, S3와 S4의 `results/`, WSL `~/maslam_out`, 봉인 지도 세트(test_id, test_family, test_external, test_arena). 열지 않았다.
- 카드 세 장과 색인(`docs/reference/cards/I_recent_baselines_20261215/`)은 2차 자료라 열지 않고 원문으로 직접 확인했다.
- 원문 그림 이미지(Kang 그림 4, DORA 그림 1, Chari 그림 6)는 보지 못했고 추출 텍스트의 설명만 읽었다.
- `sim2d_gen3/experiment/manifest.py`의 `eval_condition_sha256` 함수 본문과 짝 비교 도구의 조건 일치 검사.

## 2. 수행한 점검

실행한 것은 파일 읽기, 검색, `git rev-parse`, `git log`, `git diff --stat`, 파일 해시뿐이다. 시뮬레이션, 노트북, pytest는 돌리지 않았다. 저장소에서 바꾼 파일은 이 보고서 하나다.

### 2.1 원문 주장 (쪽 번호 대조, 31건)

- Kang: K1(구조, E-AODV, 목적지), K2(E-RERR 필드), K3(재시도 뒤 DTN 진입), K4(가상 출발 노드, 식 1~3), K5(주기 교대와 전달 뒤 멈춤), K6(흐름도 설명), K7(표 1 값 일곱 개: 60 s, 20 s, 3회, 10,800 s, U[55, 65] s, U[0.5, 1.0] MB, 20 Mbps), K8(HSBR 차이). 값 일곱 개는 p.8 표 1과 모두 같다. K1의 쪽 번호와 K5의 해석은 MINOR m7, MAJOR 1에 적었다.
- Chari: I1(인프라 I, 올리기), I2(남은 대역 B, 합 β ≤ B), I3(후보 튜플), I4(분산 변형 한 문장), I5(방송과 간접 통신 비용의 합), I6(식 2, O(NB), N = O(n^2)), I7(알고리즘 1), I8(식 4와 주기당 총 대역 제약, p.4), I9(식 5의 κ, τ), 풀이 시간 0.4초 미만(p.6). 모두 원문과 같다. 원문 p.6의 통신 빈도 결과(그림 6a)를 명세가 다루지 않은 점은 MAJOR 4에 적었다.
- DORA: D1(트리거와 φ의 양 끝, φ = 1은 이탈하지 않음 p.6), D2(Explore, Relay, TSP, 동기화 뒤 H < φ), D3(재계획 세 조건), D4(실패 래치), D5(Neighbor Tour), D6(기회적 통신), D7(WC 식 19, φ_o ≥ 0, "trigger만 다름" p.5), D8(표 III의 WC φ_o: Camp 6.0, Suburbia 21.0, Farm 5.0, Business Park 13.0, UAV 2대, 75 m, 10 m/s), D9(표 II의 α 0.0~0.9). 수치는 모두 같다. D2와 D6을 DW7 근거로 쓴 해석은 MAJOR 2에 적었다.

### 2.2 코드 주장 (경로:줄 대조, 40건 이상)

다음은 명세 서술과 일치했다.
- `sim2d_gen3/share.py`: 64(응답 있는 규약), 84-119(`ShareStats`), 264-267(기본값), 693-703(초 단위 체류), 746-782(스키마, 751 θ_hi 0.25, 766 `sort_cells`, 780 `budget_beta` 하한 1.0), 812-876(클래스), 819(direct 없음), 825-828(정보 경계), 852(`mode_lock`), 855(모드 리스트), 859(`pending_D`), 943-951(`robot_rate`), 983-988(I0 위치로 n_dom), 1025-1028(ρ̂와 `_domains`), 1031-1042(문턱 갈래), 1033-1034(direct 고정), 1041(`mode_switches`), 1090-1106(stall 타이머와 큐 관문, 1105 서비스율 식), 1108-1114(`_submit`), 1201-1205(`_ack_direct`가 `has` 갱신), 1207-1246(`_settle_all`, 1208-1209 모드 무관, 1215-1239 L 모듈 관측, 1216-1222 done, 1228-1234 stall 포기, 1237 소진 되감기), 1251-1253(규약 가드), 1259(η), 1282-1389(R 송신), 1391-1396(`_queue_new_direct`), 1403-1496(D 송신, 1411 자기 로그, 1421, 1423, 1426, 1447-1496, 1457 `encode_compact`, 1465-1482 B 모듈), 1504-1569(요약, 1510-1513 `sync_out`), 1576-1582, 1612-1621, 1627-1629, 1633-1648(등록과 검증).
- `sim2d_gen3/env.py`: 25-35, 371-372, 406, 408-435, 413-417, 447-448, 489-491, 653-674, 그리고 771(덮어쓰기)과 773(루트 `reset`)의 순서.
- 루트 `env.py`: 567-568, 587, 636-639, 688-698(`_fork_fault_rng`가 `np_random`을 복사만 한다), 730-738, 785-792, 1458-1466, 1714(`fault_events`).
- `sim2d/faults.py`: 97-101, 109-131, 148-166, 190-199, 251-258, 405-415(일정 항목은 상한을 거치지 않음), 427-428(고장률 0이면 난수 전 반환).
- `sim2d/component_maps.py:21-28`, `sim2d_gen3/metrics.py:35-42`, `122-131`, `sim2d_gen3/link_profiles.py:28`, `sim2d/research_environments.py:68-74`.
- `scripts/gen3/eval_suite.py`: 113, 218, 340-343, 350-367, 448, 489-532, 636-637, 683-695.
- `sim2d_gen3/experiment/manifest.py`: 311-317(소스 목록에 `env.py`, `sim2d/faults.py`, `sim2d_gen3/env.py`, `share.py`, `eval_suite.py` 포함), 322-326(`fault_config_sha256` 포함).
- `scripts/gen3/benchmark_s3_queue.py:52-53`, `sim2d_gen3/share_baselines/arm.py:34-39`, `74-76`, `81-82`, `sim2d_gen3/share_baselines/__init__.py:27-33`, `50-58`, `scripts/gen3/benchmark_s4_tune.py:155-160`, `scripts/gen3/tune_select.py:59`, `62-68`, `sim2d_gen3/rah_modules.py:269-271`.
- S4 사전등록 `.json` 528-540(535-539 공통값), 850-855(TCP08), `.md` 3.5절 마지막 항목(초과 바이트 97% 이상이 요약).

다음은 일치하지 않거나 서술이 부정확했다: `sim2d/faults.py:212-220`(m1), `share.py:1006`(m4), `link_profiles.py:50`(m8), `share.py:652-666`과 `1427-1433`이 C4의 근거와 충돌(MAJOR 3), `share.py:1418-1422`, `1444`, `1483`이 IK13과 충돌(MAJOR 4), `tune_select.py:272-273`이 6.2절 4항과 충돌(MAJOR 6).

### 2.3 그 밖의 점검

- 공정성: "우리 결정" 항목마다 방향 표시가 근거와 맞는지, 조정 노력이 P5와 기존 기준선에 비해 대등한지 확인했다(3절).
- F1: 난수 흐름 이동, 해시 설계, s_f의 정보 누출, 팔 사이 일정 동일성(3절 m1~m3, m9, NOTE n1~n4).
- S4 동결: `SOURCE_GLOBS`, `ARM_SOURCE_FILES`, 커밋 순서, S4 도구의 `tune_select` 의존(MAJOR 6, NOTE n5).
- 내부 일관성: 요약표의 항목 수와 시험 수, 격자와 합계, 회귀 표본 수, 교차 참조(NOTE n6, MINOR m11).
- 명세 9절의 미확인 항목 중 값싼 것을 닫았다(NOTE n8).

## 3. 발견 사항

### MAJOR 1. KT는 원문의 주기 교대가 아니다 (실패 조건 없는 교대는 우리 구성이다)

- 위치: 명세 157행(KT5), 170행, 177행(`test_kt_ignores_load_and_failure`), 93행.
- 근거(명세): "원문 K5는 부하와 실패에 무관한 주기 교대다"(157행), "부하와 무관한 교대는 원문의 성격이며 P5가 이기려는 대상이다"(170행).
- 근거(원문): Kang p.5 "If there is no E-RERR message until the expiration of a predefined timer value, the source node tries to deliver message using DTN protocol. It periodically switches between MANET mode and DTN mode, and if message is successfully delivered to a destination node, it stops its operation." p.6~p.7 흐름도 설명 "In MANET phase, a source node with a message broadcasts RREQ. If RREP is received, the message is delivered ... If E-RERR is not received, it firstly checks predefined switching timer expires. If the timer expires, it switched to DTN phase." 명세의 K6(87행)도 "RREP도 E-RERR도 없으면" DTN으로 간다고 적었다.
- 해석: 원문의 교대는 전달되지 않은 메시지 하나에 대해, MANET 전달이 실패한 뒤에만 시작되고 전달되면 멈춘다. RREP를 받는 노드는 DTN 위상에 들어가지 않는다. 명세의 KT는 D 전달이 잘 되는 로봇도 전체 시간의 절반을 R로 보낸다. 이는 원문에 없는 강제 R 체류다.
- 영향: KT는 원문보다 체계적으로 약하고(빠른 링크에서 R의 중복 바이트, 저속 링크에서 D가 성공해도 R 강제), "Kang and Chung 전환 규칙의 두 절반"이라는 표기(93행)는 실제로 원문에 없는 규칙을 절반으로 부른다. P5가 KT를 이기는 결과가 부풀려지고, 원고에서 허수아비 비교로 읽힌다.
- 고칠 방향: (a) KT를 실패 조건부 교대로 다시 정의한다. 예: 로봇 i의 D 메시지 중 `phase_s` 이상 ACK 없이 미결인 것이 있으면 R 위상으로 가고, 이후 그 미결이 남아 있는 동안만 `phase_s` 단위로 D와 R을 오가며, ACK로 미결이 비면 D에 머문다. 이것이 K3, K5, K6을 함께 따르는 가장 가까운 대응이다. (b) 지금 정의를 유지한다면 KT를 "우리 구성(무조건 시간 교대)"으로 표기하고 방향을 "KT에 불리"로 적으며, KT5의 원문 근거 문장과 170행을 지운다. (a)를 택하면 `test_kt_ignores_load_and_failure`를 "부하는 무시하고 미결 실패에는 반응"으로 바꾼다.

### MAJOR 2. DW의 송신 관문과 잔량 무강제는 DORA에 없는 동작이며 DW7의 원문 근거는 오독이다

- 위치: 명세 291행(DW5), 293행(DW7), 295행(DW9), 303행, 326행.
- 근거(명세): DW5 "`unacked_ij ≥ φ_o`이면 D 모드 묶음 송신 ... 아니면 미룬다", DW7 "강제로 보내지 않는다 | DORA도 H < φ이면 동기화된 것으로 본다(D2)".
- 근거(원문): DORA p.4 "Robot-to-robot communication is opportunistic ... transmissions occur only when two robots are within communication range of one another. This gossip-style mechanism allows information to diffuse through the team over multiple encounters", 같은 쪽 "When robot j encounters a candidate i, the two robots synchronize their databases using the opportunistic communication stack described above. After synchronization, H(Ij, Iji) drops below φ and i is removed from the relay candidate list." p.5 "All methods use DORA's decentralized tasking algorithm and differ from it only in how we trigger deviating from exploration to communicate with peers." p.6 "φ = 1 is equivalent to never deviating from exploration to communicate".
- 해석: DORA와 WC에서 트리거는 탐색을 벗어나 팀원을 만나러 가는 이동 결정을 정한다. 통신 범위 안에 있으면 로봇은 트리거와 무관하게 동기화한다. "동기화 뒤 H가 φ 아래로 떨어진다"는 동기화가 일어났다는 뜻이지, φ 아래의 차이를 보내지 않는다는 뜻이 아니다. 명세는 이동 부분(DW9)을 빼고, 원문에 없는 "연결돼 있어도 문턱 전에는 보내지 않음"을 넣었다.
- 영향: DW는 원문의 핵심 동작(만나러 가기)이 없고 원문에 없는 보류가 더해져 두 방향 모두 DW에 불리하다. 격자 {128, 32, 512}칸은 모두 보류를 만든다. 원문에서 "늘 동기화"에 해당하는 설정이 격자에 없어 조정이 원문 쪽 동작을 고를 수 없다.
- 고칠 방향: DW를 "WC 개수 문턱 송신 관문(우리 구성)"으로 표기하고 방향을 "DW에 불리"로 적는다. DW7의 근거 문장을 고친다. 격자에 φ_o = 1(늘 동기화, H37 direct와 같아짐)과 작은 값을 넣고, 문턱 미만 잔량을 일정 시간(예: 한 결정) 뒤 보내는 선택지를 하나 둔다. 이동 이탈을 빼면 DW와 H37 direct의 차이가 보류뿐이라는 점을 결과 문서에 적는다.

### MAJOR 3. 요약 끄기(C4)의 근거와 방향이 코드와 맞지 않고 DW 시험 하나가 성립하지 않는다

- 위치: 명세 56행(C4), 214행(IK10), 296행(DW10), 290행(DW4), 324행(`test_dw_phi1_equals_direct_map_messages`), 413행.
- 근거(명세): "D 전용 운용에서 요약은 R 모드의 중계 칸 억제용이다(추정) ... 방향: IK와 DW에 유리(바이트)".
- 근거(코드): `share.py:652-666` `on_other`가 받은 요약의 블록 칸을 `has`에 넣는다: "has = self.has.setdefault((j, i), set()) ... has |= fresh". `share.py:1427-1433`의 D 송신은 "has = self.has.get(pair, ())"를 읽고 "if ((own[p][0] << 16) | own[p][1]) in has: drop.append(p)  # j has it: removed from the pending list for good"로 수신자가 이미 가진 칸을 대기에서 지운다. `share.py:1398-1401` `_dropped_direct`는 요약으로 알게 된 칸 때문에 지운 수를 `sync_corrections`로 따로 센다.
- 해석: 요약은 D 모드에서도 수신자가 스스로 감지한 칸의 중복 송신을 막는다. 요약을 끄면 요약 바이트는 줄지만 D 바이트(겹친 감지 영역의 칸)가 늘고, 저속 링크에서는 새 칸이 중복 칸 뒤에 줄을 선다. 방향이 "유리"로 정해지지 않는다. 인용한 S4 3.5절의 97%는 빠른 세 무선 조건의 초과 바이트에 관한 것이라 목표 세 조건(rate1e4, sub_ghz_lowrate, loss30)에 옮길 근거가 아니다. IK3의 효용과 DW3의 발산량도 `has`를 쓰므로 요약 유무에 따라 값이 달라진다.
- 시험: `test_dw_phi1_equals_direct_map_messages`는 요약 없는 DW와 요약 있는 H37 direct의 지도 메시지 열이 같다고 기대한다. 두 팔의 `has`가 다르므로 지도 메시지 열이 달라지고, "요약 제외" 비교로도 닫히지 않는다. DW4의 근거 문장도 같은 이유로 성립하지 않는다.
- 고칠 방향: IK와 DW도 KF, KT, P5와 같이 요약을 켠다(C1의 "공유 기반" 원칙과도 맞는다). 요약을 끄는 쪽을 유지하려면 두 가지를 모두 돌리는 민감도 팔을 두고 방향을 "불명"으로 적는다. DW 시험의 비교 대상은 요약 설정이 같은 H37로 바꾼다.

### MAJOR 4. IK의 제출 경로가 창, 관문, 주기와 맞물려 IK를 원문 밖의 이유로 묶는다

- 위치: 명세 205-217행(IK1~IK13), 236행(대응 요약), 259행(`test_ik_period_gating`), 503행(위험 4).
- 근거(명세): "고른 묶음을 기존 방식으로 제출(`_submit`, `out_D` 기록)"(236행), IK2 묶음 50칸, IK6 "그 밖의 마이크로스텝에는 새 지도 메시지를 내지 않고 정산만 한다 | ... 결정 주기는 새 칸이 생기는 단위다", IK13 "8 x 50 = 400칸이 주기당 구성원당 상한".
- 근거(코드): `share.py:1418-1422` "outs = self.out_D.get(pair, []); if len(outs) >= self.window: continue" 와 "while len(outs) < self.window", 창은 3(C3, 55행). `share.py:1444-1446` 큐 관문과 `1483-1486` 연결 관문이 송신 반복을 끊는다.
- 근거(원문): Chari p.6 "Regarding communication frequency (Fig. 6a), higher frequency improves performance for all approaches".
- 해석: (1) 묶음 하나가 메시지 하나면 한 구성원에게 동시에 미결일 수 있는 것은 3묶음, 즉 150칸이다. 풀이가 5 s마다만 일어나므로 IK의 주기당 구성원당 상한은 IK13의 400칸이 아니라 약 150칸이며, H37의 창 3 x 최대 400칸보다 훨씬 작다. (2) 배낭이 고른 묶음이 창이나 두 관문에 막히면 어떻게 되는지(같은 주기 안 재시도, 다음 주기까지 보류, 용량에서 차감 여부)가 정해지지 않았다. (3) 50칸 묶음을 따로 보내면 메시지당 머리와 ACK 비용이 H37보다 자주 든다. (4) IK6의 근거는 DW6(292행, 한 마이크로스텝에 새 칸 약 31칸)과 2.3절(정책 호출은 매 마이크로스텝)과 모순된다. 원문이 빈도가 성능을 바꾼다고 보였는데 `period_s`는 조정하지 않는다.
- 영향: 네 가지 모두 IK에 불리하고 방향 표(238-247행)와 5절 공정성 점검에 없다. 빠른 링크에서 IK가 지는 이유가 배낭 규칙이 아니라 이식 방식일 수 있다.
- 고칠 방향: 고른 묶음을 수신자별로 모아 `cap_direct`와 MTU 안의 프레임 맞춤 메시지로 묶어 보낸다(H37과 같은 메시지 형태). 막힌 항목의 처리와 용량 회계를 정하고 시험을 더한다(예: 같은 주기 안 다음 마이크로스텝에 남은 선택분을 먼저 보낸다, 실제 제출 바이트만 용량에서 뺀다). IK13의 상한 서술을 고치고, `period_s`를 격자에 넣거나(예: 1 s, 5 s) 원문 근거와 함께 고정 이유를 다시 쓴다.

### MAJOR 5. 새 기준선의 조정 노력이 기존 기준선보다 훨씬 작고, 근거로 든 S4 7.2절은 반대 내용이다

- 위치: 명세 401-411행(5절 표와 합계), 485행(결정 3), 413행(공정성 점검), 206행, 210행, 217행, 290행(고정한 우리 결정).
- 근거(명세): 새 기준선 네 종 모두 한 축 3값(사전 선택 포함 실행 4), 결정 3 "P5는 3값, IK와 DW도 3값이라 같은 조정 노력을 주는 규칙(S4 7.2절)을 지킨다".
- 근거(문서): S4 사전등록 7.2절 358행 "고른 전송 위에서 S2 명세 11.4절 격자를 그대로 돈다", 360행 "MB 2 + 17, MO 2 + 17, DC 2 + 14, SH 2 + 17(합 73설정). 모두 S2 상한 21 이하다". S2 명세 14절 5항 "같은 조정 예산과 공통 선택식". DORA p.6은 기준선 트리거를 범위로 바꿔 Pareto 전선을 그렸다.
- 해석: S4 7.2절은 기존 기준선에 15~19개 설정의 결합 격자를 줬다. S5는 새 기준선에 3개를 주고, 원문이 정하지 않아 우리가 고른 매개변수(IK의 `period_s`, `ik_bundle`, `ik_lookahead`, u, KF의 `fail_limit`, DW의 평가 주기, KT의 위상차 규칙)는 조정하지 않는다. P5는 S3에서 7조건으로 조정한 H37 위에 β 3값을 더 받는다. "P5도 3값"은 P5 쪽 누적 조정을 빼고 센 비교다.
- 영향: 새 기준선이 덜 조정된 상태로 P5와 비교되고, 우리가 고정한 값 중 하나가 나쁘면 그것이 결과를 정한다. S2 14절 5항을 만족하지 못한다.
- 고칠 방향: 방법마다 S2 상한 21 안의 결합 격자를 동결 순서와 함께 정한다. 예: KF (`retry_s`, `phase_s`) x `fail_limit` {2, 3, 5}, KT `phase_s` x 위상차 {엇갈림, 전역}, IK c x `period_s` x `ik_bundle`, DW φ_o(1과 작은 값 포함) x 잔량 규칙. 비용은 방법마다 약 17설정을 더하면 4 x 17 x 84 = 약 5,700 에피소드이며, 설계 초안 7절의 에피소드당 직렬 약 64초와 10배 병렬 가정으로 약 10시간이다(산술). 결정 3의 S4 7.2절 인용을 고친다.

### MAJOR 6. `tune_select.GRID_KEYS`에 새 이름을 더하면 S4 도구와 기존 시험이 깨진다

- 위치: 명세 428행(6.1절 표), 440행(6.2절 4항).
- 근거(명세): "`scripts/gen3/tune_select.py` | `GRID_KEYS`(`:62-68`)에 새 이름과 격자 키 | 밖", "기존 시험은 바꾸지 않고 통과한다".
- 근거(코드): `scripts/gen3/tune_select.py:272-273` "if set(plan.get("methods") or {}) != set(GRID_KEYS): raise PlanError("tuning plan methods differ from GRID_KEYS")". `frozen_candidates`(282-285행)가 `load_tuning_plan`을 부르고, `scripts/gen3/benchmark_s4_tune.py:148` `literature_grid`가 `tune_select().frozen_candidates(...)`를 부른다. 시험: `tests/gen3/test_tune_select.py:61-65`가 `GRID_KEYS` 전체의 격자 수를 다섯 방법의 사전과 정확히 비교하고, `105-109`가 동결 계획 파일과 해시(`tune_select.py:76` `TUNING_PLAN_SHA256`)를 확인하며, `372`가 `GRID_KEYS`의 모든 방법에 실제 평가 행 검증을 매개변수화한다.
- 영향: `GRID_KEYS`에 키를 더하면 S2 동결 계획 파일과 어긋나 `PlanError`가 나고, S4의 문헌 기준선 격자 생성(`literature_grid`)과 위 시험 세 개가 실패한다. 계획 파일을 고치면 S2 동결 해시가 바뀐다. `tune_select.py`는 `SOURCE_GLOBS` 밖이라 S4 동결 해시가 이 변경을 잡지 못하므로, 주 작업 트리에서 S4 조정 도구를 다시 돌리는 순간에야 드러난다.
- 고칠 방향: S5 격자는 새 파일(예: `scripts/gen3/benchmark_s5_tune.py`와 S5 전용 동결 계획 JSON)에 두고 `tune_select.GRID_KEYS`와 S2 계획 파일은 건드리지 않는다. 6.1절 표를 그에 맞게 고친다.

### MINOR

- m1. 사건 기록 키 이름(374행). 명세는 `fault_events` 항목을 `step`, `robot`, `kind`, `source`라 하고 "`FaultEvent.as_dict`(`sim2d/faults.py:212-220`)에서 온다"고 했으나 `as_dict`의 키는 `step`, `agent_index`, `agent_id`, `kind`, `cause`다. 그대로 쓸지 이름을 바꿀지 정하고, `test_f1_events_logged_once`가 그 키를 확인하게 한다.
- m2. 덮어쓰기 확장(358행). `sim2d_gen3/env.py:424`의 저장 튜플은 세 값이고 복원(413-417행)도 세 값만 되돌린다. `fault_schedule`을 더하려면 튜플과 복원에 고장 설정과 주입기를 넣어야 한다. 또 덮어쓰기 사전에 없는 키는 `link_profile`, `protocol`은 기본값으로, `map_drop_prob`은 0.0으로 채워진다(426, 431, 432행). F1이 `{"fault_schedule": ...}`만 넘기면 `map_drop_prob`이 생성자 값이 아니라 0.0이 된다. 지금 평가 도구는 이 값을 쓰지 않으므로 무해하지만 시험으로 고정한다.
- m3. 조건 해시를 상수로 두면(376행) 행마다 실현 일정은 해시에 들어가지 않는다. G5 판정 도구가 같은 (지도, 시드)에서 모든 팔의 `fault_schedule`이 같은지 대조하는 단계를 명세에 적는다.
- m4. KF2(102행)의 "`share.py:1006`의 시작 모드도 D다". 1006행은 초기 목록을 D로 채우지만 모듈이 꺼진 하이브리드는 1035-1036행 `rah_mode_start`로 부하에 따라 R로 시작할 수 있다. KF는 훅으로 덮으므로 동작 영향은 없고 근거 문장만 고친다.
- m5. C1(53행)과 5절 공정성 점검(413행)은 기준선이 P5의 창, 관문, stall, 되감기, R 모드를 물려받는 것을 "보수적"이라 적는다. S2 명세 14절 10항 "기준선에 제안 메커니즘을 넣지 않고 원문 메커니즘을 빼지 않음"과 충돌하는데 그 사실을 밝히지 않았다. 또 MAJOR 4처럼 상속한 창과 관문이 IK에 불리하게 작용하므로 일괄 "보수적"은 성립하지 않는다. 이탈 목록에 넣고 방향을 항목별로 적는다.
- m6. DW3(289행)은 제출됐으나 ACK 전인 칸도 센다. 문턱을 한 번 넘으면 미결 칸이 남아 있는 동안 관문이 계속 열려 새 칸이 한 칸이라도 생기면 곧바로 나간다. 실효 묶음 크기가 φ_o가 아니라 ACK 지연에 따라 달라진다는 점을 적는다. 또 훅 `_direct_gate(pair, own, pend, has)`를 1421행 직후에 둔다고 했으나 `pend`, `has`는 반복문 안(1423, 1427행)에서야 정의된다. 훅 위치나 인자를 고친다.
- m7. K1(82행)의 E-AODV는 p.4가 아니라 p.5(HSBR 비교 문단)에 있다. "목적지는 메시지마다 하나"는 원문이 명시하지 않은 추론이므로 "(추정)"을 붙인다.
- m8. 2.3절(65행)의 "해시 키 50행". `link_profiles.py:50`은 생성 뒤 검증 줄이며 해시 키 목록이 아니다.
- m9. s_f(350행)는 세 목표 조건을 합친 D95_CUR 중앙값 하나로 정한다. 조건마다 D95 분포가 크게 다르면 한 조건에서는 s_f가 D95보다 뒤가 되어 F1이 효과가 없을 수 있다. 조건별 s_f를 두거나, 파일럿에서 조건별 D95 하위 분위수보다 s_f가 앞인지 확인하는 규칙을 적는다.
- m10. IK-B(223행, 236행)의 제출이 `_submit`을 `kind` 없이 부르면 `ByteBudget.observe_submit`이 가상 초과를 셀 때 `self.virtual[...][kind]`(`rah_modules.py:260`, 사전 키는 237행의 `KINDS[1:]`)에서 키 오류가 난다. `_compose`(`share.py:1116`)로 구성 종류를 얻어 넘기도록 적는다.
- m11. 결정 3(485행)의 "비용은 에피소드 168개다"는 한 방법의 증가분이다. KF와 KT를 합치면 336개다. 또 4절 합계가 설계 초안의 "약 22설정"과 맞는다는 서술(411행)은 초안 7절의 항목(KF, KT 각 1)과 셈 방식이 달라 우연한 일치다.

### NOTE

- n1. F1은 스폰, 링크, 전송 난수 흐름을 옮기지 않는다. 고장 난수는 `np_random`을 복사해 파생하고 전진시키지 않으며(`env.py:688-698`), 고장률 0이면 `step_random`이 난수 전에 돌아오고(`sim2d/faults.py:427-428`), 일정 항목은 상한 규칙을 거치지 않는다(405-415행). `test_f1_no_stream_shift`는 적절하다.
- n2. s_f를 train_v2 조정 지도의 CUR 행에서 정하는 것은 평가 정보 누출이 아니다. 평가 분할(val_v2)과 봉인 세트를 쓰지 않는다. 다만 파일럿은 CUR 행만 읽고 다른 팔의 조정 행은 읽지 않도록 적어 두면 좋다.
- n3. 일정은 (지도, 시드, N)만의 함수이고 스폰 난수가 바뀌지 않으므로 모든 팔에서 같은 로봇이 같은 결정 번호에 고장 난다. 팔 사이 일정 동일성은 설계상 성립한다.
- n4. `sim2d_gen3/env.py:771`의 덮어쓰기가 773행의 루트 `reset`보다 먼저라 `set_fault_config`가 고장 난수 파생(루트 `env.py:730-738`)보다 앞선다. 순서는 맞다.
- n5. 동결: `benchmark_s3_queue.py:52-53`의 `sim2d_gen3/share_baselines/*.py`가 새 파일 `kang.py`, `iknap.py`, `dora_wc.py`를 덮고, `arm.py:34-39`에 새 모듈을 더하는 계획도 맞다. `g4_decide.py`는 기록된 메타 해시를 쓰므로(758행 부근) WSL 작업 트리를 S4 평가 커밋에 고정하면 S4는 보호된다. "S4 평가 시작 뒤 커밋"이라는 순서는 타당하다. 단 MAJOR 6의 `tune_select.py`는 이 보호 밖이다.
- n6. 내부 수치는 맞다. 원문 확인과 우리 결정 수(KF 8/9, KT 6, IK 9/13과 IK-B 3, DW 9/11), 시험 수 8 + 6 + 11 + 8 + 8 + 4 = 45, 설정 수 KF 4, KT 4, IK 4, DW 4, P5 3, IK-B 1, CUR 1, H37 1 = 22, 22 x 84 = 1,848, 회귀 102 + 42 + 54 + 24 = 222와 새 코드 264의 합 486(S4 사전등록 6.1절과 같다).
- n7. 원문 수치(Kang 표 1 일곱 값, DORA 표 III의 WC 네 값과 팀 설정, Chari 0.4초)는 모두 원문과 같다.
- n8. 명세 9절의 미확인 항목 중 다음을 이번에 닫았다. `transport.abandon`(`transport.py:1084-1125`)은 `pending` 키에만 동작하고, `tcp_stall_s`를 주면 첫 재전송 이후이면서 시작부터 정지 문턱과 RTO 하한 중 긴 시간이 지나야 성공한다(1101-1107행). `_queue_new_direct`(`share.py:1391-1396`)는 자기 로그의 새 위치를 대기에 붙이기만 한다. `normalize_option_values`는 `share_baselines/common.py:121`에 있고 `OptionSpec.lo_open` 기본값은 거짓이다(81행). `design_a` 기본값은 참이다(`share.py:749`).
- n9. n8의 조건 때문에 TCP08에서는 D 메시지의 stall 포기가 TCP 재전송이 한 번 일어난 뒤에만 생긴다. KF가 TCP08을 고르면 실패 사건이 T1보다 늦고 드물 수 있다. 명세 위험 2와 함께 조정 보고에 KF의 실패 사건 수를 기록하도록 적는다.

## 4. 확인하지 못한 것

- `sim2d_gen3/experiment/manifest.py`의 `eval_condition_sha256` 함수 본문과 짝 비교 도구의 조건 일치 검사. F1 해시를 상수로 둘 때 짝 비교가 어떤 키로 행을 맞추는지는 확인하지 못했다.
- 원문 그림 이미지(Kang 그림 4 흐름도, DORA 그림 1 상태 기계, Chari 그림 6). 추출 텍스트의 설명만 대조했다. 특히 Kang 흐름도에서 DTN 위상 뒤 MANET으로 돌아가는 조건이 메시지별인지는 텍스트로만 판단했다.
- 50칸 묶음의 `encode_compact` 바이트, 메시지당 머리 비용, IK 풀이의 에피소드당 추가 시간, 마이크로스텝당 새 칸 수(DW6의 31칸, 155칸). 실행하지 않았으므로 MAJOR 4의 머리 비용 영향 크기는 정량화하지 못했다.
- 요약을 켜고 끌 때 D 모드 바이트와 D95가 실제로 어느 쪽으로 움직이는지. MAJOR 3은 방향이 정해지지 않는다는 주장이며 크기는 측정하지 않았다.
- 목표 세 조건의 D95 분포 차이(m9). 결과 행을 열지 않았으므로 단일 s_f가 실제로 어느 조건에서 늦는지는 모른다.
- 지도 메타데이터의 해상도 0.4 m. 명세와 같이 다시 열지 않았다.
- 카드 세 장의 내용. 원문으로 직접 확인했으므로 카드와 명세의 일치 여부는 보지 않았다.
