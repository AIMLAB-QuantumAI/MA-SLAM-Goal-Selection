# L2 원문 열람 요청 목록

작성일 2026-12-01. `L2_slow_link_evidence.md`를 쓰면서 원문을 열지 못했거나 초록만 본 문헌(A), 읽었으나 `archive/papers`에 아직 없는 공개 PDF(B), 찾지 못한 주제(C)를 정리했다.
서지는 A의 마지막 항목을 제외하고 Crossref DOI 직접 조회로 존재를 확인했다. 기관 인증 다운로드는 `browser-paper-downloader` 스킬로 받아 `archive/papers`에 등록한 뒤 `python archive/scripts/sync_all.py`를 쓰되, 연구실 기록상 전체 실행은 기존 스텁까지 채우므로 신규 항목만 채우는 절차를 따른다.

## A. 원문을 열지 못한 문헌

| 우선 | 전체 제목 | 저자 | 식별자 | 필요한 이유 | 상태 |
|---|---|---|---|---|---|
| 1 | Emergency Response to the Nuclear Accident at the Fukushima Daiichi Nuclear Power Plants Using Mobile Rescue Robots | K. Nagatani, S. Kiribayashi, Y. Okada, K. Otake, K. Yoshida, S. Tadokoro, T. Nishimura, T. Yoshida, E. Koyanagi, M. Fukushima, S. Kawatsuma | J. Field Robot. 30(1), 44~63, 2013. DOI 10.1002/rob.21439 | S09의 하마오카 무선 시험 결과와 통신 실패 사례를 본문 수치와 함께 확인. 현재는 Crossref 초록만 읽음 | Wiley 403. 기관 인증 필요 |
| 1 | Relay Communications Strategies for Mars Exploration through 2020 | C. D. Edwards Jr., B. Arnold, R. DePaula, G. Kazz, C. Lee, G. Noreen | Acta Astronautica 59(1~5), 310~318, 2006. DOI 10.1016/j.actaastro.2006.02.038 | P01의 중계 대역폭과 통과 창 수치가 서베이 인용이어서 원전 대조 필요. 같은 저자의 확장판도 후보(Int. J. Satell. Commun. Netw. 25(2), 111~145, 2007, DOI 10.1002/sat.871) | 미열람 |
| 1 | The WHOI Micro-Modem: An Acoustic Communications and Navigation System for Multiple Platforms | L. Freitag, M. Grund, S. Singh, J. Partan, P. Koski, K. Ball | Proc. OCEANS 2005 MTS/IEEE, vol. 2, 1086~1092. DOI 10.1109/OCEANS.2005.1639901 | U03의 Micro-Modem 정격(최대 5400 bit/s)을 원전에서 확인. WHOI 서버가 500 오류를 반환해 받지 못함 | 미열람 |
| 2 | CHORD: Distributed Data-Sharing via Hybrid ROS 1 and 2 for Multi-Robot Exploration of Large-Scale Complex Environments | M. F. Ginting, K. Otsu, J. A. Edlund, J. Gao, A. Agha-Mohammadi | IEEE RA-L 6(3), 5064~5071, 2021. DOI 10.1109/LRA.2021.3061393 | CoSTAR 통신 계층의 우리 요청 항목(통신 노드 배치와 데이터 공유). ACHORD의 선행 | 미열람 |
| 2 | Throughput Analysis of IEEE 802.11 Multi-Hop Ad Hoc Networks | P. C. Ng, S. C. Liew | IEEE/ACM Trans. Netw. 15(2), 309~322, 2007. DOI 10.1109/tnet.2007.892848 | M04가 인용하는 1/(n-1) 대역폭 감소의 원전 | 미열람 |
| 2 | Link-Level Measurements from an 802.11b Mesh Network | D. Aguayo, J. Bicket, S. Biswas, G. Judd, R. Morris | ACM SIGCOMM CCR 34(4), 121~132, 2004. DOI 10.1145/1030194.1015482 | Roofnet 링크 손실 분포의 별도 실측. M01의 손실 값을 독립 문헌으로 보강 | 미열람 |
| 2 | Underwater Acoustic Communication Channels: Propagation Models and Statistical Characterization | M. Stojanovic, J. Preisig | IEEE Commun. Mag. 47(1), 84~89, 2009. DOI 10.1109/MCOM.2009.4752682 | 수중 음향의 대역과 거리 제한의 표준 인용 | 미열람(검색 요약만) |
| 2 | Signal-Based Deployment Planning for Robot Teams in Tunnel-Like Fading Environments | C. Rizzo, D. Tardioli, D. Sicignano, L. Riazuelo, J. L. Villarroel, L. Montano | Int. J. Robot. Res. 32(12), 1381~1397, 2013. DOI 10.1177/0278364913501779 | 터널에서 로봇 위치가 몇 cm 달라도 수신 전력이 크게 바뀐다는 CERBERUS 인용(원전 확인) | 미열람 |
| 3 | Human-Robot Interactions during the Robot-Assisted Urban Search and Rescue Response at the World Trade Center | J. Casper, R. R. Murphy | IEEE Trans. Syst. Man Cybern. B 33(3), 367~385, 2003. DOI 10.1109/tsmcb.2003.811794 | 붕괴 건물 로봇의 무선과 유선 통신 서술. 이번 조사에서 원문 열람 못 함 | 미열람 |
| 3 | Emergency Response by Robots to Fukushima-Daiichi Accident: Summary and Lessons Learned | S. Kawatsuma, M. Fukushima, T. Okada | Industrial Robot 39(5), 428~435, 2012. DOI 10.1108/01439911211249715 | 후쿠시마 대응 교훈 요약. S09 보강 후보 | 미열람 |
| 3 | Special Issue Editorial: Advancements and Lessons Learned during Phases I and II of the DARPA Subterranean Challenge | N. Kottege, S. Scherer, J. Faigl, A. Agha | Field Robotics 2, 1947~1950, 2022. DOI 10.55417/fr.2022062 | 이번에 찾지 못한 팀(Explorer, Coordinated Robotics 등)의 특집 논문 목록을 이 서문에서 확인 | 미열람 |
| 3 | Empirical Performance Evaluation of Enterprise Wi-Fi for IIoT Applications Requiring Mobility (제목은 검색 요약 기준) | A. Fink, R. S. Mogensen, I. Rodriguez, T. Kolding, A. Karstensen, G. Pocovi | European Wireless 2021 | Wi-Fi 6 핸드오버에서 99.9 백분위 지연이 63 ms에서 297 ms로 늘었다는 수치의 출처 확인. 해당 수치는 같은 연구실의 석사학위논문(A. Fink, Aalborg Univ., 2021)에 있다고 검색 요약이 말함 | 서지 미검증(Crossref에서 못 찾음). 어느 쪽도 열지 못함 |

## B. 읽었으나 `archive/papers`에 아직 없는 공개 PDF

로컬 색인(`find_paper.py`)에는 ACHORD만 있었다. 아래는 이번에 공개 경로에서 내려받아 읽은 문헌이며 사본은 세션 스크래치에만 있다.

| 문헌 | 공개 경로 |
|---|---|
| Roofnet(`bicket2005architecture`) | https://www.cs.princeton.edu/courses/archive/spring21/cos563/papers/roofnet05.pdf |
| Li 외 2001(`li2001capacity`) | https://pdos.csail.mit.edu/~jinyang/pub/mobicom01.pdf |
| Heusse 외 2003(`heusse2003performance`) | https://www.csd.uoc.gr/~hy439/reading/list_2011/10.1.1.12.3822.pdf |
| Mishra 외 2003(`mishra2003empirical`) | https://cs.uwaterloo.ca/~brecht/courses/856/readings/handoff/empirical-analysis-of-handoff.pdf |
| Gupta-Kumar 2000(`gupta2000capacity`) | 수업 자료실 사본을 읽었으나 저작권이 있는 IEEE 논문이므로 기관 인증(IEEE Xplore)으로 받기를 권한다 |
| Tardioli 외 2019(`tardioli2019ground`) | https://zaguan.unizar.es/record/89260/files/texto_completo.pdf |
| Bahr 외 2009(`bahr2009cooperative`, 저자 초안) | https://infoscience.epfl.ch/record/134049/files/IJRR2007_abahr.pdf |
| Kane 외 2023(`kane2023experimental`) | https://www.mdpi.com/1424-8220/23/17/7409/pdf |
| Branch 2022(`branch2022measurements`) | https://www.mdpi.com/1424-8220/22/22/8653/pdf |
| O'Brien 외 2025(`obrien2025datadriven`) | https://www.mdpi.com/2224-2708/14/6/110/pdf |
| Arendt 외 2025(`arendt2025towards`) | https://cni.etit.tu-dortmund.de/storages/cni-etit/r/Research/Publications/2025/Arendt_2025_WFCS/Arendt_WFCS2025_AuthorsVersion.pdf |
| arXiv | 2110.05911(CTU), 2201.07067(CERBERUS FR 2022), 2203.12832(MARBLE), 2206.02245(ACHORD, 이미 보유), 2302.13230(CSIRO 후속), 2407.03091(Chovet), 2511.15529(Gao), 2211.14245(Koktas), 1607.08011(Adelantado), 2210.00867(DRACo-SLAM), 2507.23629(DRACo-SLAM2) |

이미 로컬에 있던 문헌은 CERBERUS Field Robotics 2024 판과 CSIRO Field Robotics 2022 판(`thesis/raw`), 이전 조사 폴더 `handoff/lit/pdf`의 Lee 2025, Choi 2026, DRACo 두 편이다.

## C. 찾지 못한 주제

- 로봇 또는 드론 군집에 LoRa나 802.11ah를 적용해 처리량과 손실을 측정한 연구. 일대일 링크 시험(Kane 2023)만 확보했다. UAV LoRa 현장 연구(예: arXiv 2604.06444, arXiv 2201.04472)가 검색에 나왔으나 열지 않았고 서지는 이번에 검증하지 않았다. 필요하면 이 두 편부터 열람 후보로 삼는다.
- 다중 로봇 ROS 2에서 로봇 수에 따라 로봇당 처리량이 줄어드는 직접 실측. 확보한 실험은 2~수 노드 규모이다.
- SubT 팀 중 Explorer(CMU)와 Coordinated Robotics의 통신 서술. 위 A의 특집 서문으로 논문 제목을 확인해야 한다. 제목을 추정하지 않았다.
- CoSTAR의 NeBula 본문(arXiv 2103.11470)과 addendum(arXiv 2504.13461)은 읽었으나 인용할 통신 수치가 없었다.
