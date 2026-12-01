# 실제 통신 스택 검증(개방 루프 궤적 재생)

시뮬레이터 안의 전송 기준선이 실제 통신 스택과 같은 경향을 보이는지 확인하는 하니스다. 합성 링크를 보정하는 도구가 아니라
프로토콜 거동의 타당성 점검이다. 결과는 "시뮬레이터가 실제와 같다"가 아니라 경향의 일치와 불일치로 읽는다.

## 구성

| 파일 | 역할 | 실행 환경 |
|---|---|---|
| `exp_real_trace_export.py` | `Gen3Env` 한 에피소드가 전송 계층에 넣은 메시지(시각, 출발지, 도착지, 바이트, 셀 목록)와 시뮬레이터 결과를 JSONL로 내보낸다 | 시뮬레이터 환경 |
| `exp_real_sim_compare.py`, `exp_real_sim_matrix.py` | 같은 궤적을 시뮬레이터 전송 계층의 2노드 링크에 넣는다. 규약 이름이 인자다 | 시뮬레이터 환경 |
| `exp_real_make_links.py` | 조건별 링크 값(속도, 손실, 대기열)을 프로필에서 읽어 JSON으로 쓴다 | 시뮬레이터 환경 |
| `lib_real_linkemu.py` | 사용자 공간 링크 모사기(UDP 패킷 단위, TCP 바이트열 중계) | 표준 라이브러리 |
| `exp_real_replay_quic.py`, `_tcp`, `_mqtt`, `_dds` | 실제 스택 재생 | 가상환경(aioquic, paho-mqtt, amqtt, cyclonedds, numpy) |
| `exp_real_report.py` | 결과 JSON을 모아 조건별 비교표를 만든다 | 어느 쪽이든 |

실제 스택 쪽 가상환경은 저장소와 메인 환경 밖에 따로 만든다(예: Ubuntu의 `~/venvs/realproto`). 저장소와 메인 환경에는 의존성을 더하지 않는다.
시험(`tests/gen3/test_real_protocol.py`)은 환경변수 `MA_SLAM_REAL_VENV_PYTHON`에 그 가상환경의 python 경로가 있을 때만 실제 스택 스모크를 돌린다.
모든 모사기는 `127.0.0.1`(DDS는 같은 호스트의 `127.0.0.x`와 호스트 주소)에서만 동작하고 외부로 패킷을 보내지 않는다.

## 링크 모사기

양방향 독립. 직렬 송신기(속도 x MAC 효율), 송신 전 대기 바이트가 한도를 넘으면 꼬리 폐기, 송신 뒤 확률 손실, 전파 지연.
패킷마다 IP+UDP 28바이트(TCP는 40바이트)를 공기시간에 더한다. 시간 압축 `time_scale`은 속도를 배로 늘리고 지연을 배로 줄인다.
스택 내부 타이머는 압축되지 않으므로 배율이 클수록 스택이 보는 링크는 상대적으로 빠르고 짧다. 지연이 작은 조건은 배율을 작게 쓴다.
TCP 바이트열 중계는 속도, 지연, 대기열 한도(역압)만 모사하고 손실은 모사하지 못한다.

## 실행 순서

```
# 1. 궤적 내보내기(시뮬레이터 환경). 지도 3장, 규칙 R1, 프로필 rate1e4(legacy_rate100), compact
python scripts/gen3/real_protocol/exp_real_trace_export.py --out-dir <traces> --maps 3 --horizon 60
# 2. 링크 값
python scripts/gen3/real_protocol/exp_real_make_links.py --out <links.json>
# 3. 시뮬레이터 측 비교(새 규약이 병합되면 --protocols에 이름만 더해 별도 파일로 쓴다)
python scripts/gen3/real_protocol/exp_real_sim_matrix.py --traces <traces>/*.jsonl --drain-s 30 --out <results>/sim_all.json
# 4. 실제 스택(가상환경 python)
python exp_real_replay_quic.py --trace T.jsonl --condition rate1e4 --link-json <links.json> --seeds 0-4 --time-scale 5 --drain-s 30 --out R.json
# 5. 표
python scripts/gen3/real_protocol/exp_real_report.py --results-dir <results> --out-md report.md --out-json report.json
```

관찰 마감 `T_obs` = 마지막 송신 시각 + `drain_s`(시뮬레이션 초)이며 시뮬레이터 측과 실제 스택 측이 같다. 전달 비율, 지연(전달된
메시지만), 처리량(전달 응용 바이트 / `T_obs`), 와이어 대비 응용 바이트 비(송신을 시작한 바이트 / 원 바이트)를 같은 정의로 센다.

## 시험

`python -m pytest tests/gen3/test_real_linkemu.py tests/gen3/test_real_protocol.py -q -p no:cacheprovider`
가상환경이 없으면 실제 스택 스모크 시험은 건너뛴다(`MA_SLAM_REAL_VENV_PYTHON`으로 경로를 줄 수 있다).
