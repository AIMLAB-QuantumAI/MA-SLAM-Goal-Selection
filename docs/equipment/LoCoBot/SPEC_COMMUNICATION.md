# 통신 하드웨어와 소프트웨어 구성

LoCoBot 한 대가 다른 로봇과 주고받을 수 있는 통신 수단을 정리한다. 이 저장소의 `sim2d/comm.py`는 거리와 시선만으로 연결을
정하는 이진 그래프이므로, 실제 통신을 모델링할 때의 근거 자료로 쓴다. **링크 품질(RSSI, 패킷 손실, 처리량)을 실측한 자료는
이 저장소에 없다.** 아래 수치는 모두 제조사·판매처의 공칭값이며 실내 실측값이 아니다.

## 1. 로봇 간 링크는 NUC의 Wi-Fi가 맡는다

| 구성 | 통신 수단 | 근거 | 로봇 간 통신에 쓰이는가 |
|---|---|---|---|
| Intel NUC (온보드 컴퓨터) | Wi-Fi, Bluetooth 5.0, Gigabit Ethernet | [Trossen 사양](https://docs.trossenrobotics.com/interbotix_xslocobots_docs/specifications.html#intel-nuc-mini-pc) ([`SPEC_COMPUTER_POWER.md`](SPEC_COMPUTER_POWER.md) 1절) | **예. 로봇 간 링크의 주 경로이다.** |
| Create 3 (이동 베이스) | Wi-Fi, USB 호스트 이더넷, Bluetooth Low Energy | [iRobot Create 3 문서 요약](https://docs.openedgeplatform.intel.com/dev/edge-ai-suites/robotics-ai-suite/robotics/dev_guide/tutorials_amr/developer_kit/irobot-create3-robot.html) | 아니오. LoCoBot에서는 NUC와 USB 이더넷으로 연결된다(아래 2절). |

- **NUC의 무선 칩**: Trossen 문서에는 "Wifi"로만 적혀 있다. NUC8i3BEH 계열로 추정되는 기기의 판매처 사양은
  Intel Wireless-AC 9560(802.11a/b/g/n/ac, 2.4·5 GHz 이중 대역, 2x2, 물리 계층 최대 1.73 Gbps)과 Bluetooth 5.0이다
  ([Bechtle 데이터시트](https://media.bechtle.com/asrc/180712/1c4b3d4ee288fc9434f5175bf56070570/c3/-/c9cf2a770b504afe845eb63a4d394eb0/intel-nuc-8-i3-8109u-t-barebone-pc-data-sheet-1),
  [Intel 제품 요약](https://intel.com/content/dam/www/public/us/en/documents/product-briefs/nuc8i7behga-nuc8i5behfa-brief.pdf)은 자매 모델 기준).
  **정확한 SKU는 미확인이다.** 실물에서 `lspci`·`iw dev` 또는 `sudo dmidecode -t system`으로 확인해야 한다.
- 1.73 Gbps는 물리 계층 공칭값이며 실제 처리량이 아니다. 실내에서 벽과 다중 경로, 주변 AP 간섭으로 크게 낮아진다.
- 안테나 개수·위치·이득은 어느 문서에도 없다(미확인).

## 2. 컴퓨터와 베이스 사이의 내부 링크

- Create 3는 USB-C 포트를 이더넷으로 쓰며 기본 주소 `192.168.186.2/24`이고, NUC는 같은 서브넷의 고정 주소를 가진다
  ([Intel AMR 문서](https://docs.openedgeplatform.intel.com/dev/edge-ai-suites/robotics-ai-suite/robotics/dev_guide/tutorials_amr/developer_kit/irobot-create3-robot.html),
  [Trossen 문제 해결](https://github.com/TrossenRobotics/interbotix_xslocobots_docs/blob/main/docs/troubleshooting.rst)).
- ROS 2의 DDS 구현(RMW) 설정은 Create 3, NUC, 원격 컴퓨터에서 같아야 하며 시간 동기화(NTP)가 중요하다고 문서에 적혀 있다.
- 이 내부 링크는 유선이므로 로봇 간 통신 모델에는 포함하지 않는다.

## 3. 소프트웨어 구성

| 항목 | 내용 | 근거 |
|---|---|---|
| OS | Ubuntu 20.04 | [`SPEC_SYSTEM_OVERVIEW.md`](SPEC_SYSTEM_OVERVIEW.md) |
| ROS 1 | 여러 대를 네임스페이스로 구분해 한 ROS 세션에서 실행하는 `many_xslocobots.launch` 제공 | [Trossen ROS 1 문서](https://docs.trossenrobotics.com/interbotix_xslocobots_docs/ros1_packages/locobot_control.html) |
| ROS 2 | 지원 배포판은 Galactic(Ubuntu 20.04, 베이스는 Create 3). Humble 지침은 확인하지 못했다 | [Trossen ROS 2 문서](https://docs.trossenrobotics.com/interbotix_xslocobots_docs/ros_interface/ros2.html) |
| 이 저장소의 배포 쪽 | ROS Noetic(ROS 1)과 `m-explore` `map_merge`로 지도를 합친다 | [`deploy/README.md`](../../../deploy/README.md) |

- ROS 1은 마스터가 하나라서 로봇이 흩어져 링크가 끊기면 한 마스터에 의존하는 구조가 취약하다. 한 ROS 세션으로 여러 대를
  돌리는 Trossen의 기본 방식은 모든 로봇이 한 마스터에 연결되어 있다는 가정이다. 끊김을 견디는 구성(멀티마스터, ROS 2 DDS의
  탐색 서버 등)은 일반 지식에 기반한 후보이고 이 저장소에서 검증하지 않았다.

## 4. 전원과 통신 생존

- NUC·카메라·라이다는 MAXOAK K2 파워뱅크에서, Create 3 구동부는 자체 26 Wh 배터리에서 전원을 받는다
  ([`SPEC_COMPUTER_POWER.md`](SPEC_COMPUTER_POWER.md) 2절). 전원 계통이 분리되어 있으므로 **베이스 구동부가 고장 나도 NUC의
  Wi-Fi는 살아 있을 가능성이 높다.** 이는 "구동부 고장 로봇이 중계 노드로 남는다"는 시뮬레이터의 가정과 맞는다.
- 확인되지 않은 것: 베이스가 죽었을 때 NUC의 ROS 노드가 계속 도는지(베이스 노드 의존성), 파워뱅크 방전 시 동작, 완전 정지
  (`SHUTDOWN`)를 어떤 상태로 대응시킬지.

## 5. 시뮬레이터에 쓸 때의 한계

- 이 문서에서 근거가 있는 것은 "Wi-Fi 한 종류가 주 링크이고, 이중 대역 802.11ac 칩이며, 구동부와 전원이 분리되어 있다"까지이다.
- 도달 거리, 거리별 패킷 손실, 벽 감쇠, 지연, 실효 처리량은 근거 자료가 없다. 시뮬레이터에는 매개변수 모델로 넣고
  기본값은 가정으로 표시해야 하며, 실측 후 보정해야 한다.
- 실측에 필요한 최소 항목: 거리·벽 개수별 RSSI, 패킷 손실률, 왕복 지연, `iperf3` 처리량, ROS 토픽(지도 조각) 전송 지연, 5 GHz와
  2.4 GHz 각각.
