# L1 원문 확보 요청 (L1_need_download.md)

작성일: 2026-12-01. 서지는 Crossref DOI 또는 arXiv API로 존재를 확인했으나, 유료 페이월이나 봇 차단으로 본문을 읽지 못한 문헌이다. `archive/papers/`에 넣은 뒤 `python archive/scripts/sync_all.py`의 신규 항목만 채우는 절차(메모리 기록 참고)로 등록하면 되고, 받은 뒤에는 `L1_gap_resurvey.md`의 해당 행(읽은 수준, a~e 축)을 원문 쪽 번호로 갱신해야 한다.

## 우선순위 1 (결론에 직접 영향)

| 키 | 전체 제목 | 저자 | 게재 | DOI / 식별자 | 필요 사유 |
|---|---|---|---|---|---|
| `abuaisheh2021coordinating` | Coordinating a Swarm of Micro-Robots Under Lossy Communication | Razanne Abu-Aisheh, Francesco Bronzino, Myriana Rifai, Lou Salaun, Thomas Watteyne | Proc. ACM Conference on Embedded Networked Sensor Systems (SenSys), Nov. 2021, pp. 635-641 | `10.1145/3485730.3494040` (HAL: `hal-03470187`, 봇 차단으로 자동 수신 실패. 브라우저로는 열릴 가능성이 높다) | 손실을 탐사 알고리즘에 직접 반영하고 탐사 시간 대 PDR을 보고하는 거의 유일한 선행 연구이다. 이웃 중계, 중복 억제, 우선순위가 있는지 초록만으로는 판정 불가. 현재는 2차 요약뿐이다. |
| `ginting2021chord` | CHORD: Distributed Data-Sharing via Hybrid ROS 1 and 2 for Multi-Robot Exploration of Large-Scale Complex Environments | Muhammad Fadhil Ginting, Kyohei Otsu, Jeffrey A. Edlund, Jay Gao, Ali-Akbar Agha-Mohammadi | IEEE Robotics and Automation Letters 6(3), July 2021, pp. 5064-5071 | `10.1109/LRA.2021.3061393` | ACHORD와 CoSTAR 통신 설계의 출발점이며 ROS 1 대 ROS 2 비교의 정량 근거가 원문에 있을 가능성이 있다. 현재는 초록과 NeBula(arXiv:2103.11470) Sec. 10의 2차 서술뿐이다. |
| `shi2024realtime` | Real-time Bandwidth-efficient Occupancy Grid Map Synchronization for Multi-Robot Systems | Liuyu Shi, Longji Yin, Fanze Kong, Yunfan Ren, Fangcheng Zhu, Benxu Tang, Fu Zhang | Proc. IEEE/RSJ International Conference on Intelligent Robots and Systems (IROS), Oct. 2024, pp. 8489-8496 | `10.1109/IROS58592.2024.10802281` | 점유 격자 동기화를 대역폭 제약 하에서 다룬 거의 유일한 직접 관련 연구이다. 압축 기반으로 요약되나 증분 전송, 중복 억제, 손실 처리가 있는지 모른다. 현재는 초록 요약뿐이다. |

## 우선순위 2 (표와 서술 보강)

| 키 | 전체 제목 | 저자 | 게재 | DOI / 식별자 | 필요 사유 |
|---|---|---|---|---|---|
| (미등록) | Autonomous Multi-Robot Exploration with Ground Vehicles in DARPA Subterranean Challenge Finals | Jan Bayer, Petr Čížek, Jan Faigl | Field Robotics 3, Feb. 2023, pp. 266-300 | `10.55417/fr.2023008` (Crossref로 존재 확인. 출판사 호스트가 접속 불가라 PDF 수신 실패) | 같은 그룹의 결선 시스템. 검색 요약에 따르면 방송량이 100 B/s 미만인 분산 탐사이며 Bayer & Faigl 2025의 전신이다. 우리와의 관계를 확정하기 위해 필요하다. |
| `schmuck2019ccm` | CCM-SLAM: Robust and Efficient Centralized Collaborative Monocular Simultaneous Localization and Mapping for Robotic Teams | Patrik Schmuck, Margarita Chli | Journal of Field Robotics 36(4), 2019, pp. 763-781 | `10.1002/rob.21854` | 대역폭, 지연, 메시지 손실을 고려한 통신 전략이 있다는 요약만 확인했다. 중앙 서버형이라 범위 밖일 가능성이 높으나 통신 처리 방식을 확인하면 비교표를 완결할 수 있다. |
| `meier2005coordinating`, `meier2006cooperative` | 위 두 편(제목은 `L1_refs.bib` 참고) | Daniel Meier, Cyrill Stachniss, Wolfram Burgard | ECMR 2005 pp. 26-31; Informationsfusion in der Mess- und Sensortechnik 2006 pp. 145-157 | 원문 PDF는 읽었다. **게재지, 쪽수, 편집자만** 2차 서지 레코드 기준이라 1차 기록(예: 학회 프로시딩 목차나 출판사 페이지)으로 확인이 필요하다 | 서지 정확성 확인용. 내용 열람은 필요 없다. |
| (미등록) | Synthesis of a Time-Varying Communication Network by Robot Teams With Information Propagation Guarantees | Xi Yu, M. Ani Hsieh | IEEE Robotics and Automation Letters 5(2), 2020, pp. 1413-1420 (MOCHA의 참고문헌 [16] 기재 기준. DOI는 확인하지 못했다) | DOI 미확인 | 정보 전파 보장을 갖는 시변 통신 망 합성. 우리 설계와 직접 겹칠 가능성은 낮으나 MOCHA가 근접 연구로 인용했다. |

## 이전 목록에서 이월 (이번에도 열람 못 함)

`../handoff/lit/need_download.md` 우선순위 1의 다음 세 편은 이번 조사에서도 원문을 구하지 못했고 결론에 영향을 줄 수 있다(서지는 이전 문서 참조).

- Rooker, Birk, Multi-robot exploration under the constraints of wireless networking, Control Engineering Practice, `10.1016/j.conengprac.2006.08.007`.
- Hollinger, Singh, Multirobot Coordination With Periodic Connectivity: Theory and Experiments, IEEE Transactions on Robotics, `10.1109/TRO.2012.2190178`.
- Corah, O'Meadhra, Goel, Michael, Communication-Efficient Planning and Mapping for Multi-Robot Exploration in Large Environments, IEEE Robotics and Automation Letters, `10.1109/LRA.2019.2897368`.

## 읽었으나 서지 확정이 약한 항목(참고)

- Consensus-Based Protocol for Distributed Exploration and Mapping (IEA/AIE 2020, Springer, 초록만 검색으로 확인, DOI는 Unpaywall 주소 형태로 `10.1007/978-3-030-55789-8_46`로 추정되나 제목·저자 대조 안 함). 우리 축과 겹칠 가능성이 낮아 우선순위 낮음.
