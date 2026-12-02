"""Generation 3 보조 실행 절의 셀 목록(역할 노트북 03_aux): 실제 통신 스택(QUIC, TCP, MQTT, DDS) 재생 하니스.

하니스(``scripts/gen3/real_protocol/``)는 시뮬레이터가 한 에피소드에서 전송 계층에 넣은 메시지 궤적을 내보내고, 같은 궤적을
사용자 공간 링크 모사기를 거쳐 실제 통신 스택으로 다시 보내 전달 비율, 지연, 처리량을 시뮬레이터 전송 계층과 같은 정의로 잰다.
이 절은 하니스 구성과 실행 순서를 안내하고 저장된 결과(``exp_real_report.py``의 ``report.json``)를 읽는다. 재생 자체는
스크립트가 돌리며 노트북은 실행하지 않는다(실제 스택 가상환경 시험만 스위치로 짧게 돌릴 수 있다).

옛 노트북에 대응하는 원본이 없는 새 절이다(``legacy_cells`` 없음). 세대 개정 번호는 적지 않는다(조립기가 레지스트리에서 읽는다).
셀 태그: ``nbcheck:light``(점검 도구가 스크래치 프로세스에서 실행, 스위치는 모두 False로 강제).
"""
from __future__ import annotations

import textwrap

LIGHT = "nbcheck:light"

SECTION = {
    "generation": 3,
    "title": "실제 통신 스택 재생",
    "inputs": ["재생 결과 폴더 `outputs/gen3/p1_protocol_20261201/handoff/real/results/`(`report.json`, 실행별 JSON)",
               "실제 스택 가상환경 파이썬(환경변수 `MA_SLAM_REAL_VENV_PYTHON`)"],
    "outputs": ["없음(저장된 결과를 읽고 명령을 보인다. 재생 결과는 스크립트의 `--out`이 정한 곳에 쓴다)"],
    "prerequisites": ["`00_setup` Generation 3 절 7절(Linux 복제본 안내)"],
    "duration": "스위치를 모두 끄면 약 5초, 실제 스택 시험을 켜면 수십 초",
}


def _nw(text: str) -> str:
    """마크다운 표 첫 번째 열의 줄바꿈을 막는다."""
    return f'<span style="white-space: nowrap;">{text}</span>'


def _md(cell_id: str, text: str) -> dict:
    return {"cell_type": "markdown", "id": cell_id, "source": textwrap.dedent(text).strip("\n"), "tags": []}


def _code(cell_id: str, text: str, tag: str = LIGHT) -> dict:
    return {"cell_type": "code", "id": cell_id, "source": textwrap.dedent(text).strip("\n"), "tags": [tag]}


def cells() -> list:
    """역할 노트북 ``03_aux.ipynb``의 Generation 3 절(0~3절)."""
    return [
        _md("intro", """
        **Generation 3: 실제 통신 스택 재생**
        - 이 절은 시뮬레이터 안의 전송 규약이 실제 통신 스택과 같은 경향을 보이는지 점검하는 재생 하니스를 다룬다.
        - 하니스는 합성 링크를 보정하는 도구가 아니라 프로토콜 거동의 타당성 점검이다.
            - 결과는 "시뮬레이터가 실제와 같다"가 아니라 경향의 일치와 불일치로 읽는다.
        - 근거 문서: `scripts/gen3/real_protocol/README.md`, P1 결과 문서 `docs/research/proposal/20261201_p1_protocol_results.md`의 '실제 통신 스택 재생'
        """),

        # -------------------------------------------------------------------------------- 0. 개요와 실행 환경
        _md("sec0", f"""
        ### 0. 개요와 실행 환경

        #### 0.1 고지와 용어

        <div style="border:3px solid #444; padding:12px; margin:8px 0;">
          <b>고지. 개방 루프 재생 결과</b>
          <ul style="margin:6px 0 0 0;">
            <li>궤적은 시뮬레이터 에피소드에서 내보낸 고정된 메시지 순서이며, 실제 스택의 전달 결과가 로봇의 다음 행동을 바꾸지 않는다(개방 루프).</li>
            <li>16대의 모든 전송을 링크 하나로 모은 보수적 추상화라서 느린 링크에서는 부하가 링크 용량을 크게 넘는다.</li>
            <li>이 재생은 제안 규약이 실제 망의 용량 안에서 동작한다는 증거가 아니다.</li>
          </ul>
        </div>

        | 용어 | 뜻 |
        | :--- | :--- |
        | {_nw("궤적")} | `Gen3Env` 한 에피소드가 전송 계층에 넣은 메시지(시각, 출발지, 도착지, 바이트, 칸 목록)의 JSONL 기록이다. |
        | {_nw("링크 모사기")} | 표준 라이브러리로 만든 사용자 공간 링크다.<br>방향별 직렬 송신기, 대기열 꼬리 폐기, 송신 뒤 확률 손실, 전파 지연을 모사한다. |
        | {_nw("시간 압축 배율")} | 재생 시계와 링크 속도를 배로 늘리고 지연을 배로 줄이는 값(`time_scale`)이다.<br>스택 내부 타이머는 압축되지 않으므로 배율이 클수록 거동이 달라진다. |
        | {_nw("관찰 마감")} | 마지막 송신 시각에 `drain_s`를 더한 시각이다.<br>시뮬레이터 측과 실제 스택 측이 같다. |
        | {_nw("전달 비율, 지연, 처리량")} | 관찰 마감까지 전달된 메시지 비율, 전달된 메시지만의 지연, 전달된 응용 바이트를 관찰 구간으로 나눈 값이다. |
        | {_nw("와이어 / 응용 바이트")} | 공기시간을 쓰기 시작한 바이트(ACK, 재전송, 헤더 포함)를 원래 응용 바이트로 나눈 비다. |
        | {_nw("nominal, rate1e4, loss30")} | 재생 조건이다.<br>보통 Wi-Fi 링크, 1e4 bit/s 링크, 1e6 bit/s에 손실 0.30인 링크다. |

        #### 0.2 진행 순서

        | 절 | 내용 | 실행 스위치 | 시간 대략 |
        | :--- | :--- | :--- | :--- |
        | {_nw("**0**")} | 개요와 실행 환경: 고지와 용어(0.1), 진행 순서(0.2), 도구와 가상환경 점검(0.3) | 읽기 전용 | 1~3초 |
        | {_nw("**1**")} | 하니스 구성과 실행 순서: 파일 표(1.1), 실행 순서(1.2) | 읽기 전용 | 1초 |
        | {_nw("**2**")} | 실제 스택 가상환경 시험 | `RUN_REAL_TESTS` | 꺼짐 0초, 켜면 수십 초 |
        | {_nw("**3**")} | 저장된 결과 보기: 전체 부하와 가장 많이 보낸 출발지만 | 읽기 전용 | 1초 |

        - 셀은 위에서부터 차례로 실행한다.
        - 모든 셀은 공통 `## 1. 실행 환경` 셀의 `ROOT`를 쓴다.
        """),

        _md("sec0-env", """
        #### 0.3 실행 환경 (Generation 3 도구와 실제 스택 가상환경)

        - Generation 3 노트북 도구(`sim2d_gen3.nbtools`)를 불러오고 실제 스택 가상환경 파이썬의 위치를 확인한다.
        - 실제 스택 가상환경은 저장소와 메인 환경 밖에 따로 만든다(예: Ubuntu의 `~/venvs/realproto`).
            - 설치 패키지: aioquic, paho-mqtt, amqtt, cyclonedds, cryptography, numpy
            - 저장소와 메인 환경(`env_2dsimul`)에는 의존성을 더하지 않는다.
        - 환경변수 `MA_SLAM_REAL_VENV_PYTHON`에 그 가상환경의 python 경로를 적으면 2절의 시험이 실제 스택 스모크까지 돈다.
        """),

        _code("env", """
        # 이 셀이 하는 일: Generation 3 노트북 도구를 불러오고 실제 스택 가상환경 파이썬 경로(환경변수)를 확인한다(실행·쓰기 없음).
        # 바꿔도 되는 값: 없음(가상환경은 환경변수 MA_SLAM_REAL_VENV_PYTHON으로 지정한다)
        # 실행 시간 대략: 1~3초
        from IPython.display import Markdown, display

        from sim2d_gen3.nbtools import common as nbc
        from sim2d_gen3.nbtools import studies as nbst

        FONT = nbc.setup_korean_font(10)
        REAL_VENV = nbst.real_venv_status()
        display(Markdown(nbc.table([
            {"항목": "환경변수", "값": f"`{REAL_VENV['env']}`"},
            {"항목": "설정 여부", "값": "설정됨" if REAL_VENV["set"] else "설정 안 됨(실제 스택 스모크 시험은 건너뛴다)"},
            {"항목": "파이썬 파일", "값": "있음" if REAL_VENV["exists"] else "없음"},
        ], nowrap_first=True)))
        """),

        _md("env-read", """
        **결과 확인**
        - '설정 안 됨'이어도 1절과 3절은 그대로 실행된다.
        - 실제 스택 재생을 직접 돌리려면 Ubuntu 복제본에서 가상환경을 만들고 환경변수를 지정한다(`00_setup` Generation 3 절 7절).
        """),

        # -------------------------------------------------------------------------------- 1. 하니스 구성과 실행 순서
        _md("sec1", """
        ### 1. 하니스 구성과 실행 순서

        #### 1.1 파일 표

        - 하니스 파일과 각 파일이 도는 환경을 보인다.
            - 시뮬레이터 환경: `env_2dsimul`
            - 실제 스택 가상환경: 0.3절의 가상환경
        """),

        _code("files", """
        # 이 셀이 하는 일: 재생 하니스 파일 표(역할, 실행 환경, 파일 유무)를 보인다(실행·쓰기 없음).
        # 바꿔도 되는 값: 없음
        # 실행 시간 대략: 1초 미만
        display(Markdown(nbc.table(nbst.real_harness_rows(ROOT), nowrap_first=True)))
        """),

        _md("files-read", """
        **결과 확인**
        - 모든 파일이 '있음'이어야 아래 순서로 재생할 수 있다.
        - 링크 모사기는 `127.0.0.1`(DDS는 같은 호스트의 `127.0.0.x`와 호스트 주소)에서만 동작하고 외부로 패킷을 보내지 않는다.
        """),

        _md("order", """
        #### 1.2 실행 순서 (스크립트가 돌린다)

        1. 궤적 내보내기(시뮬레이터 환경): 지도 3장, 규칙 R1, 프로필 rate1e4(`legacy_rate100`), compact 인코딩
        2. 링크 값 만들기(시뮬레이터 환경): 조건별 속도, 손실, 대기열을 링크 프로필에서 읽는다.
        3. 시뮬레이터 측 비교(시뮬레이터 환경): 같은 궤적을 시뮬레이터 전송 계층의 2노드 링크에 넣는다(새 규약은 `--protocols`에 이름만 더한다).
        4. 실제 스택 재생(실제 스택 가상환경): QUIC, TCP, MQTT, DDS
        5. 비교표 만들기(어느 환경이든)

        ```bash
        # 1~3: 시뮬레이터 환경(env_2dsimul)
        python scripts/gen3/real_protocol/exp_real_trace_export.py --out-dir <궤적 폴더> --maps 3 --horizon 60
        python scripts/gen3/real_protocol/exp_real_make_links.py --out <링크 JSON>
        python scripts/gen3/real_protocol/exp_real_sim_matrix.py --traces <궤적 폴더>/*.jsonl --drain-s 30 --out <결과 폴더>/sim_all.json
        # 4: 실제 스택 가상환경($MA_SLAM_REAL_VENV_PYTHON)
        $MA_SLAM_REAL_VENV_PYTHON scripts/gen3/real_protocol/exp_real_replay_quic.py --trace <궤적 JSONL> --condition rate1e4 --link-json <링크 JSON> --seeds 0-4 --time-scale 5 --drain-s 30 --out <결과 JSON>
        # 5: 비교표
        python scripts/gen3/real_protocol/exp_real_report.py --results-dir <결과 폴더> --out-md report.md --out-json report.json
        ```

        - 시간 압축 배율은 지연이 작은 조건일수록 작게 쓴다(저장된 재생은 QUIC과 DDS가 nominal 2, loss30 2, rate1e4 5).
        - TCP 바이트열 중계는 속도, 지연, 대기열 한도(역압)만 모사하고 손실은 모사하지 못한다.
        """),

        # -------------------------------------------------------------------------------- 2. 실제 스택 가상환경 시험
        _md("sec2", """
        ### 2. 실제 스택 가상환경 시험

        - `RUN_REAL_TESTS=True`면 링크 모사기 시험과 실제 스택 스모크 시험을 자식 프로세스로 돌린다.
            - `tests/gen3/test_real_linkemu.py`: 처리량, 손실, 대기열, 지연 모사 정확도
            - `tests/gen3/test_real_protocol.py`: `MA_SLAM_REAL_VENV_PYTHON`이 있을 때만 실제 스택 스모크(없으면 건너뜀)
        - 시험은 파일을 남기지 않는 임시 폴더에서 돈다(pytest 기본 임시 폴더).
        """),

        _code("tests", """
        # 이 셀이 하는 일: 스위치를 켜면 링크 모사기와 실제 스택 스모크 시험을 자식 프로세스로 돌리고 마지막 줄을 보인다.
        # 바꿔도 되는 값: RUN_REAL_TESTS
        # 실행 시간 대략: 꺼짐 0초, 켜면 수십 초
        import subprocess
        import sys

        RUN_REAL_TESTS = False     # True면 tests/gen3/test_real_linkemu.py, test_real_protocol.py를 돌린다

        _cmd = [sys.executable, "-m", "pytest", "tests/gen3/test_real_linkemu.py", "tests/gen3/test_real_protocol.py",
                "-q", "-p", "no:cacheprovider"]
        if RUN_REAL_TESTS:
            _r = subprocess.run(_cmd, cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8")
            _tail = [ln for ln in (_r.stdout or "").splitlines() if ln.strip()][-3:]
            print("종료 코드:", _r.returncode)
            print("\\n".join(_tail))
        else:
            print("꺼짐: 시험을 돌리려면 RUN_REAL_TESTS = True로 바꾼다. 명령:", " ".join(_cmd[1:]))
        """),

        _md("tests-read", """
        **결과 확인**
        - 종료 코드 0이면 모사기 시험이 모두 통과한 것이다.
        - 가상환경이 지정되지 않으면 실제 스택 스모크 시험은 건너뜀(`s`)으로 표시되며 이것이 정상이다.
        """),

        # -------------------------------------------------------------------------------- 3. 저장된 결과 보기
        _md("view-md", """
        ### 3. 저장된 결과 보기

        - 계산하지 않고 비교표 도구(`exp_real_report.py`)가 저장한 `report.json`만 읽어 조건 x 스택 표를 보인다.
        - 각 칸은 지도 3장 x 시드(또는 반복)의 평균 ± 표준편차다.
            - 시뮬레이터 전송 계층(`sim:` 접두), QUIC, DDS는 15회, TCP와 MQTT는 6회
        - 두 묶음을 보인다.
            - 전체 부하: 에피소드의 모든 메시지
            - 가장 많이 보낸 출발지만: 약 1/16 부하(전체 부하에서 rate1e4가 용량의 약 8배라 비교력이 낮아 더한 변형)
        - 결과 위치는 `REAL_RESULTS_REL`(`outputs/gen3` 아래 상대 경로)로 바꿀 수 있다.
        """),

        _code("view", """
        # 이 셀이 하는 일: 저장된 결과 보기. 실제 스택 재생 요약(report.json)을 읽어 조건 x 스택 표를 보인다(계산·쓰기 없음).
        # 바꿔도 되는 값: REAL_RESULTS_REL
        # 실행 시간 대략: 1초
        REAL_RESULTS_REL = nbst.REAL_RESULTS_REL     # outputs/gen3 아래 재생 결과 폴더
        REAL_REPORT = nbst.load_real_report(ROOT, REAL_RESULTS_REL)
        if not REAL_REPORT:
            display(Markdown(f"저장된 결과가 없다(`outputs/gen3/{REAL_RESULTS_REL}/report.json`). 1.2절 순서로 재생한 뒤 다시 실행한다."))
        else:
            for _variant, _title in (("all", "표 3-1. 전체 부하"), ("busiest_sender", "표 3-2. 가장 많이 보낸 출발지만(약 1/16 부하)")):
                _rows = nbst.real_report_rows(REAL_REPORT, _variant)
                display(Markdown(f"**{_title}**"))
                display(Markdown(nbc.table(_rows, nowrap_first=True) if _rows else "이 묶음의 결과가 없다."))
        """),

        _md("view-read", """
        **결과 해석**
        - nominal에서는 시뮬레이터 전송 계층과 실제 스택 모두 전달 비율이 1에 가깝다(P1 결과 문서: 모두 100% 전달).
        - rate1e4는 부하가 링크 용량을 크게 넘어 모든 스택이 용량에 묶이므로, 가장 많이 보낸 출발지만의 표가 스택 사이 차이를 더 잘 보인다.
        - loss30에서는 스택마다 손실 복구 방식(QUIC의 재전송, DDS 신뢰 전달의 이력과 재요청)의 차이가 전달 비율로 드러난다.
        - 지연은 전달된 메시지만의 값이라(생존 편향) 전달 비율과 함께 읽는다.
        - 모사기 지연은 수십 ms의 편향이 있어 그 이하의 차이는 해석하지 않는다.
        """),
    ]
