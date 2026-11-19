# 링크 모형 파라미터 시트 (작업 F, 2026-11-18)

- 목적: `docs/research/stage0_gen2_plan_20261118.md` 4절의 표준 모형 기반 합성 링크(로그 거리 경로 손실, 벽 감쇠, 로그 정규 그늘 페이딩, SNR 기반 속도 선택, 프레임 오류율, 경합)에 쓸 파라미터의 근거를 정리한다.
- 확인 방식: 2026-11-18에 아래 5절의 주소를 직접 열어 텍스트를 읽었다. PDF는 내려받아 PyMuPDF로 텍스트를 추출해 인용했다. 열지 못했거나 검색 요약으로만 본 것은 "확인하지 못함"으로 표시했다.
- **값을 지어내지 않았다.** 근거가 있는 값은 출처를 달았고, 근거가 없는 값은 모두 "임의 선택"이라고 표시했다. 임의 선택 값은 문헌 값이 아니므로 결과 해석에서 근거로 쓰면 안 된다.
- 이 시트의 모든 프로필은 **측정으로 보정되지 않은 합성 값**이다(4절 참고).

## 1. 파라미터 표

확인 수준: "원문 확인" = 해당 문서를 열어 문장이나 표를 읽음. "원문 확인(2차)" = 열어 본 논문이 다른 문헌 값을 인용한 것. "확인하지 못함" = 열지 못했거나 검색 요약에만 있음.

| # | 파라미터 | 값 또는 범위 | 출처 (제목, 저자 또는 기관, 연도, 주소) | 원문에서 읽은 문장 (쪽 또는 절) | 확인 수준 |
|---|---|---|---|---|---|
| 1a | 실내 경로 손실 식 | `L_total = 20 log10 f + N log10 d + Lf(n) - 28` dB (f는 MHz, d는 m, d > 1 m). 즉 지수 n = N/10 | Rec. ITU-R P.1238-3, "Propagation data and prediction methods for the planning of indoor radiocommunication systems and radio local area networks in the frequency range 900 MHz to 100 GHz", ITU-R, 2003. https://www.itu.int/dms_pubrec/itu-r/rec/p/R-REC-P.1238-3-200304-S!!PDF-E.pdf | "The basic model has the following form: Ltotal = 20 log10 f + N log10 d + Lf (n) – 28 dB" (3.1절, 식 1) | 원문 확인 (개정 3판, 2003. 최신 개정판은 열지 못함) |
| 1b | 거리 손실 계수 N (사무실) | 900 MHz: 33, 1.2-1.3 GHz: 32, 1.8-2 GHz: 30, 4 GHz: 28, 5.2 GHz: 31. 2.4 GHz 값은 표에 없음 | 위와 같음 | "Power loss coefficients, N" 표 2 (3.1절). 같은 절에 "The distance power loss coefficients given below include an implicit allowance for transmission through walls and over and through obstacles" | 원문 확인 |
| 1c | 거리 손실 계수 보조 서술 | 시선 경로 N 약 20, 넓은 개방 공간 약 20, 복도 약 18, 벽을 통과하는 닫힌 사무실 경로 약 40, 제1 프레넬 영역 경계 거리 이후 약 20에서 약 40으로 증가 | 위와 같음 | "Paths with a line-of-sight (LoS) component ... distance power loss coefficient of around 20." "Large open rooms also have a distance power loss coefficient of around 20" "...increase the power distance coefficient to about 40 for a typical environment." (3.1절 끝, 5쪽에서 6쪽) | 원문 확인 |
| 1d | 사무실 NLoS 실측 N | 바쁜 사무실 N_T 약 26.7에서 32.9, 개방 사무 공간 N_T 약 17.3에서 19.2 (2.4 GHz 채널 1, 7, 11) | "Realistic Indoor Path Loss Modeling for Regular WiFi Operations in India", Hemant Kumar Rath 외(저자 전체 목록은 추출 텍스트에서 확인하지 못함), 2017. https://arxiv.org/pdf/1707.05554 | 표 IV(N_T 값)와 본문 "for Channel 1: NT = 19.2, for Channel 7: NT = 18 and Channel 11: NT = 17.3" (V절, 개방 공간) | 원문 확인(실측 논문, 단 이 논문의 N_T는 자체 모형 식의 계수라 ITU 식과 정의가 다를 수 있음) |
| 1e | 1 m 기준 손실 PL0 | 1a의 식에서 d = 1 m이면 `20 log10 f(MHz) - 28`. 2437 MHz: 39.7 dB, 5180 MHz: 46.3 dB, 868 MHz: 30.8 dB (산술 결과) | 1a와 같음(식에서 유도). 자유 공간 1 m 손실이 `20 log10 f(MHz) - 27.55`임은 일반 지식이며 열어 본 자료로 확인하지 못함 | (1a 문장 참고) | 식은 원문 확인, 산술은 계산 |
| 1f | 로그 거리 경로 손실의 일반형 | `PL(d) = PL0 + 10 n log10(d/d0) + X_sigma`, X_sigma는 영평균 가우스 확률변수이며 시간 상관을 가짐 | "A Measurement Based Shadow Fading Model for Vehicle-to-Vehicle Network Simulations", T. Abbas, K. Sjöberg, J. Karedal, F. Tufvesson, 2012. https://arxiv.org/pdf/1203.3370 | "PL(d) = PL0 + 10n log10 (d/d0) + Xσ ... Xσ is zero-mean Gaussian distributed random variable with standard deviation σ and with some time correlation" (식 4 부근) | 원문 확인(실외 차량 통신 논문, 식의 형태만 차용) |
| 2a | 벽 감쇠, 실측 1건 | 2.45 GHz, 두께 25 cm 시멘트 모르타르 벽: 벽 1개당 17.78 dB(맞춤값). 벽 1, 2, 3개의 측정 경로 손실 18.62, 35.86, 52.87 dB. 이 논문의 맞춤 거리 지수 n = 3 | "Practical Simplified Indoor Multiwall Path-Loss Model", Taewon Kang, Jiwon Seo, ICCAS 2020. https://arxiv.org/pdf/2009.11794 | "the empirical value for Lw of the cement mortar wall with 25 cm thickness was obtained as 17.78 dB/wall" "The experimental value of the path-loss exponent, in (3), was obtained as 3." (3.2절, 표 1) | 원문 확인 |
| 2b | 벽 감쇠, 사무실 장애물 | 나무 장애물 2.67, 콘크리트 벽 2.73, 유리 4.5, 기둥(0.6 m x 0.6 m) 6 (표에 단위가 "dBm"으로 적혀 있음. 오타로 보이나 확인하지 못함) | 1d와 같은 논문 | 표 III "ATTENUATION FOR DIFFERENT OBSTACLES: Wooden obstacle 2.67, Concrete wall 2.73, Glass 4.5, Pillar 6". 같은 논문은 이 값이 [14], [16]에서 왔고 자기 실험으로 확인했다고 서술 | 원문 확인(2차). 2a와 6배 이상 차이가 나며, 값이 서로 다른 모형(N_T에 벽 손실이 일부 포함 등)에 속하는지는 확인하지 못함 |
| 2c | 벽 감쇠, COST 231 다중 벽 모형의 종류별 값 | 확인하지 못함 | COST 231 최종 보고서는 열지 못함. 식의 형태 `L = L0 + 10 n log10 d + sum(L_i)`는 2a의 논문이 [29]를 인용해 서술 | "the COST231 multiwall model is represented as follows [29]. L_cost = L0 + 10 log(d) + sum L_i" (2절, 식 2) | 식은 원문 확인(2차), 벽 종류별 dB 값은 **확인하지 못함** |
| 2d | 층간 손실(참고용, 이 연구는 단일 층) | 사무실 900 MHz 9 dB(1개 층), 1.8-2 GHz 15 + 4(n-1) dB, 5.2 GHz 16 dB(1개 층) | 1a와 같음 | 표 3 | 원문 확인 |
| 3a | 로그 정규 그늘 페이딩 표준편차 | 사무실 1.8-2 GHz: 10 dB, 5.2 GHz: 12 dB. 주거 1.8-2 GHz: 8 dB. 2.4 GHz와 900 MHz 값은 표에 없음 | 1a와 같음 | "The indoor shadow fading statistics are log-normal and standard deviation values (dB) are given in Table 4." 표 4: Office 1.8-2 GHz 10, 5.2 GHz 12 | 원문 확인 |
| 3b | 그늘 페이딩의 상관 모형 | Gudmundson 형태: `r(Δd) = exp(-|Δd|/d_c)`, d_c는 자기상관이 1/e가 되는 거리 | 3a의 Abbas 외 논문(1f). 이 논문이 M. Gudmundson, Electronics Letters 27(23), 1991을 인용 | "rx(∆d) = e^(-|∆d|/dc)" "In the Gudmundson model, dc is defined as the value of ∆d at which the value of the auto-correlation function rx(∆d) is equal to 1/e." (III절, 식 8) | 식은 원문 확인(2차, Gudmundson 원문은 열지 못함) |
| 3c | 상관 거리 d_c의 실측값 | 실외 차량 통신(5.6 GHz): 도시 LOS 4.25 m, OLOS 4.5 m, 고속도로 LOS 23.3 m, OLOS 32.5 m. **실내 값은 확인하지 못함** | 3b와 같음 | 표 III "DECORRELATION DISTANCES dc FOR HIGHWAY AND URBAN SCENARIOS" | 원문 확인(실외 값이며 실내 적용은 가정) |
| 3d | 같은 위치에서의 실측 오차 분포 | 위치별 평균 대비 오차가 평균 0.5 dB, 표준편차 3.58 dB의 가우스 분포 | 1d와 같은 논문 | "the histogram of the error matches to Gaussian distribution with 0.5 dB as mean and 3.58 as the standard deviation" (III절, 그림 3) | 원문 확인(위치별 평균에 대한 시간 변동이라 3a의 그늘 표준편차와 정의가 다름. 보조 자료로만 씀) |
| 4a | 열 잡음 밀도와 수신기 잡음 전력 | `-174 dBm/Hz`, 잡음 바닥 = `-174 + 10 log10(B) + NF`. 감도 = `-174 + 10 log10(B) + NF_RX + SNR_min`. 예: 1 MHz에서 -114 dBm | "TSEK38 Radio Frequency Transceiver Design 2019, Lecture 6 handouts", Ted Johansson, Linköping University, 2019. https://studieinfo.liu.se/download/coursedocument/8bacd557-eab5-4853-8078-56e0272694e1/TSEK38_2019_L6_handouts.pdf | "Sensitivity = Smin[dB] = 10log(PS,min) = -174 + 10log(B) + NFRX + SNRmin (4.2.4)" 와 "BT: -174+10log(1 MHz) = -114 dBm" (강의 슬라이드, 쪽 번호는 추출 텍스트에서 확인하지 못함) | 원문 확인 |
| 4b | 잡음 지수 NF 전형값 | 802.11ah 중계 연구의 가정: AP와 중계기 3 dB, 단말 5 dB. Wi-Fi 칩의 NF는 확인하지 못함 | "Range Extension in IEEE 802.11ah Systems Through Relaying", E. Kocan, B. Domazetovic, M. Pejanovic-Djurisic, Wireless Personal Communications, 2017 (DOI 10.1007/s11277-017-4334-9). https://arxiv.org/pdf/1812.06731 | "Noise figures of AP and RS are equal to 3dB, while for ST it is equal to 5dB." (5.1절) | 원문 확인(해당 논문의 시뮬레이션 가정값이며 측정값이 아님). Wi-Fi 20 MHz 칩의 NF는 **확인하지 못함** |
| 5a | IEEE 802.11ac 20 MHz 최소 수신 감도 (MCS 0-9) | -82, -79, -77, -74, -70, -66, -65, -64, -59, -57 dBm. 대역폭이 두 배가 될 때마다 3 dB 증가. 시험 조건은 PER 10%, PSDU 4096 바이트 | MathWorks WLAN Toolbox 문서 "802.11ac Receiver Minimum Input Sensitivity Test". 이 문서가 IEEE Std 802.11-2020 표 21-25를 인용. https://www.mathworks.com/help/wlan/ug/802-11ac-receiver-minimum-input-sensitivity-test.html | `rxMinSensitivityTable = [-82 -79 -77 -74 -70 -66 -65 -64 -59 -57]; % dBm` 주석 "Receiver minimum input level sensitivity for 20 MHz, Table 21-25." "a defined maximum packet error rate (PER) of 10%." | 원문 확인(2차: 제조사 문서의 코드 주석이며 IEEE 표준 원문은 열지 못함) |
| 5b | IEEE 802.11n 20 MHz 최소 감도 | 확인하지 못함. 아래 5c는 한 칩의 전형값 | IEEE 802.11n 표준은 열지 못함 | | **확인하지 못함** |
| 5c | 한 Wi-Fi 칩(ATWILC3000A)의 802.11n 20 MHz 전형 감도 | MCS0 -89, MCS1 -87, MCS2 -84, MCS3 -81.5, MCS4 -78, MCS5 -74, MCS6 -72, MCS7 -70 dBm (제조사 데이터시트의 Typ. 열) | "9.4.1 IEEE 802.11 Receiver Performance, Table 9-4", Microchip, ATWILC3000A 문서. https://onlinedocs.microchip.com/oxy/GUID-04DF72D6-FAA7-410A-A90B-E7F4B7F3D676-en-US-2/GUID-EA53B129-6FBC-49B5-B0F9-0C763D3DA312.html | 표 9-4, 802.11n (BW = 20 MHz) 행, Typ. 열만 값이 있고 Min.과 Max.는 "-" | 원문 확인(칩 한 종류의 전형값이며 이 연구의 NUC 무선 칩과는 다름). 표준 최소값(5a)보다 5-6 dB 좋다 |
| 5d | IEEE 802.11n 20 MHz 1 스트림 PHY 속도 | MCS0-7: 6.5, 13, 19.5, 26, 39, 52, 58.5, 65 Mbit/s (800 ns 보호 구간) | Extreme Networks, WiNG 5.9.6 문서, "802.11n MCS rates". https://documentation.extremenetworks.com/WiNG/5.9.6/WCSRG/GUID-D3C20B39-BE9E-4F6F-9775-EBED5973A461.shtml | 표 "20 MHz no SGI (Mbps)" 열 | 원문 확인(제조사 문서) |
| 5e | 802.11ac 20 MHz MCS8의 속도 | 확인하지 못함(78 Mbit/s로 기억하나 열어 본 자료에 없음). 이 시트의 표는 MCS0-7만 쓴다 | | | **확인하지 못함** |
| 5f | Wi-Fi 송신 전력 전형값 | 실측 사무실 연구의 AP 설정 15 dBm (2.4 GHz). 같은 논문의 5 GHz 설정값은 없음. LoCoBot NUC 칩의 송신 전력은 확인하지 못함 | 1d와 같은 논문 | 표 II "Transmission Power 15 dBm", "Frequency Band 2.4 - 2.5 GHz", "Bandwidth 22 MHz" | 원문 확인(한 연구의 설정값. 규제 한도가 아님). NUC 칩 값은 **확인하지 못함** |
| 5g | 이 프로젝트 로봇의 무선 칩 | Intel Wireless-AC 9560 계열로 추정(802.11a/b/g/n/ac, 2.4와 5 GHz, 2x2, 물리 계층 최대 1.73 Gbps). **정확한 SKU 미확인** | 이 저장소 `docs/equipment/LoCoBot/SPEC_COMMUNICATION.md` 1절 | "정확한 SKU는 미확인이다." "안테나 개수·위치·이득은 어느 문서에도 없다(미확인)." | 로컬 문서 확인(문서 자체가 판매처 사양 기반 추정이라고 밝힘) |
| 6a | 802.11ah(서브 GHz) 속도, 1 MHz 폭, 1 스트림 | MCS0 0.30, MCS1 0.60, MCS2 0.90, MCS3 1.2, MCS4 1.8, MCS5 2.4, MCS6 2.7, MCS7 3.0, MCS8 3.6, MCS9 4.0, MCS10(2회 반복) 0.15 Mbit/s | Kocan 외 (4b와 같음), 표 1 | "MCS0 BPSK 1/2 0.30 ... *MCS10 BPSK 1/2 0.15 *includes 2x repetition mode to increase the range" | 원문 확인 |
| 6b | 802.11ah 최소 감도 | MCS10(1 MHz): -98 dBm, MCS0(1 MHz): -95 dBm, MCS0(2 MHz): -92 dBm, 최고 -58 dBm(256QAM 5/6, 16 MHz). **MCS1-9의 1 MHz 감도는 확인하지 못함** | Kocan 외 (4b와 같음), 2절 | "MDS ... going from -98dBm for the BPSK with 1/2 code rate and repetition coding at 1MHz channel bandwidth (i.e. for MCS10), up to -58dBm for the 256QAM ... at channel bandwidth of 16MHz" "MCS0, with MDS being equal to -95dBm at the 1MHz channel bandwidth, and -92dBm at the 2MHz" | 원문 확인(2차: 논문이 [13]을 인용) |
| 6c | 802.11ah 송신 전력과 경로 손실 | 유럽 규제 가정: AP 10 dBm, 단말 0 dBm(논문 가정). 실내 TGah 모형: 자유 공간 기울기 2, 분기점 이후 기울기 3.5, 분기점 5 m(모델 C) 또는 10 m(모델 D). 거시 배치 `PL = 8 + 37.6 log10 d`는 옥외 | "Throughput and Range Characterization of IEEE 802.11ah", ar5iv 판 arXiv:1604.08625 (저자와 연도는 열어 본 텍스트에서 확인하지 못함). https://ar5iv.arxiv.org/html/1604.08625 와 Kocan 외 5.1절 | "MCS10 ... 1MHz channel bandwidth, 1 spatial stream, long guard interval and 150Kbps of bit rate" 표 IV: 감도 -98 dBm, Ptx 1000 mW. TGah 실내: 분기점 이후 `35 log10(d/d_BP)` | 원문 확인(2차). 이 열람은 요약 도구를 거쳤으며 원문 문장을 직접 대조하지 못한 항목이 있다 |
| 6d | IEEE 802.15.4 계열 속도와 감도 | 2450 MHz O-QPSK 250 kb/s: 감도 -85 dBm 이하. 868 MHz BPSK 20 kb/s, 915 MHz 40 kb/s: -92 dBm 이하. 시험 조건: PSDU 20 옥텟, PER < 1% | "IEEE 802.15.4b draft: Wireless MAC and PHY specifications for LR-WPANs, revision b, PHY clause", IEEE 802.15 작업반, 2003-2005 초안. https://www.ieee802.org/15/pub/05/15-05-0101-01-004b-4b-phy-clause-draft.pdf | "a compliant device shall be capable of achieving a sensitivity of -92 dBm or better." (6.6.3.4절) "-85 dBm or better" (6.5.3.3절) "Receiver sensitivity: Threshold input signal power that yields a specified PER ... PSDU length = 20 octets. PER < 1%." (표 3) | 원문 확인(초안이며 최종 표준 본문과 같은지는 확인하지 못함) |
| 7a | 비트 오류율과 프레임 오류율의 관계 | BPSK: `BER = Q(sqrt(2 Eb/N0))`. 오류가 독립이고 균일하다고 가정하면 `PER = 1 - (1 - BER)^L` (L은 비트 수) | Kocan 외 (4b와 같음), 식 13, 14 | "BER = Q(sqrt(2Eb/N0))" "If it is assumed that errors within the packets are independent and that they occur with an equal probability, the following relation between BER and the packet error rate (PER) applies: PER = 1 - (1 - BER)^L" (4절) | 원문 확인 |
| 7b | 로지스틱 함수로 PER 곡선을 근사한 근거 | 확인하지 못함. 검색 결과에 최종 블록 길이 PER를 로지스틱으로 근사한 프리프린트(arXiv 2608.21564)가 보였으나 열지 않았다 | | | **확인하지 못함** |
| 7c | 감도 지점에서의 PER | 802.11ac 감도 정의가 PER 10%(5a), 802.15.4 감도 정의가 PER 1%(6d) | 5a, 6d와 같음 | 5a, 6d 참고 | 원문 확인 |
| 8a | CSMA/CA 경합의 포화 처리율 모형 | 802.11 DCF의 포화 처리율 모형이 Bianchi에 의해 제안됨. 포화 가정에서 전송 확률 τ와 조건부 충돌 확률 p의 연립 방정식을 풀어 처리율 S를 얻음. 유한 재시도 R 이후 프레임 폐기 | "Remarks on IEEE 802.11 DCF Performance Analysis", G. Bianchi, I. Tinnirello, IEEE Communications Letters 9(8), 2005. https://www.eecis.udel.edu/~cshen/Power/Papers/01496609.pdf | "A simple, but accurate, analytical model to evaluate the IEEE 802.11 Distributed Coordination Function (DCF) saturation throughput performance was proposed in [1]" "a maximum value R representing the maximum number of retries after which a frame is dropped" (I절, 모형 절) | 원문 확인(후속 서한). 활성 노드 수에 따른 처리율 감소 수치는 이 문서에서 읽지 못했다 |
| 8b | Bianchi 2000 원논문 | 열지 못함 | G. Bianchi, "Performance Analysis of the IEEE 802.11 Distributed Coordination Function," IEEE JSAC 18(3), 2000. https://s2.smu.edu/~camp/courses/ee8378/materials/bianchi2000.pdf | 접속 시 HTTP 403 | **확인하지 못함** (서지 정보는 검색 결과에서 본 것이며 원문 미열람) |
| 9a | 마이크로스텝 산술의 입력 | 칸 0.4 m(계획서 3절). Create 3 최고 속도 0.460 m/s는 2차 출처 값(문서가 채택을 결정함). 공식 PDF 원문은 문서도 확인하지 못했다고 적음 | 이 저장소 `docs/equipment/LoCoBot/SPEC_MOBILE_BASE_CREATE3.md` 1절 | "최고 속도 | 0.460 m/s (세이프티 완전 해제 시) | 웹 자료 | 2차 출처" | 로컬 문서 확인(문서 자체가 2차 출처라고 밝힘) |
| 9b | LoCoBot 로봇 간 링크 | Wi-Fi 한 종류(NUC), 로봇 간 링크의 주 경로. 베이스 내부 링크는 유선이라 모형에서 제외. **실측 자료는 저장소에 없음** | `SPEC_COMMUNICATION.md` 1, 2, 5절 | "링크 품질(RSSI, 패킷 손실, 처리량)을 실측한 자료는 이 저장소에 없다." | 로컬 문서 확인 |

### 1.1 표를 읽을 때 주의할 점

- ITU의 N은 로그에 곱해지는 계수이므로 지수 n = N/10이다(N = 30이면 n = 3.0). ITU의 N은 "벽과 장애물 통과 허용량을 암묵적으로 포함"한다고 원문이 적고 있다. 따라서 **ITU 사무실 N(28-33)과 칸별 벽 감쇠를 함께 쓰면 벽 손실이 이중으로 계산된다.** 칸별 벽 감쇠를 명시적으로 넣는 모형에서는 벽을 뺀 기본 지수가 필요하며, ITU 표에서 그에 가까운 값은 시선 또는 개방 공간의 N 약 20(n = 2.0)이다(1c). 이 선택은 아래 3절에서 쓴다.
- 1d의 N_T(26.7-32.9)는 해당 논문이 장애물 수를 별도 항으로 두고 맞춘 값이므로, 같은 논문에서 개방 공간 N_T가 17.3-19.2로 내려가는 것이 ITU의 개방 공간 약 20과 일치한다.
- ITU 원문은 제1 프레넬 영역 경계 거리 이후 N이 약 20에서 약 40으로 바뀔 수 있다고 적는다(1c). 이 시트의 프로필은 단일 기울기만 쓰므로 개방 공간 지도(창고형)에서 긴 거리의 손실을 낮게 계산할 수 있다.
- 2a(17.78 dB)와 2b(2.73 dB)는 같은 "콘크리트류 벽"인데 6배 이상 다르다. 두께, 재질, 모형 정의가 다르기 때문으로 추정하지만 확인하지 못했다. 이 시트는 칸 하나짜리 0.4 m 벽에 대해 **2.7-17.8 dB를 문헌에서 확인한 범위**로 두고 프로필 값은 그 안에서 임의로 골랐다.

## 2. 마이크로스텝 시간 제안

| 항목 | 값 | 구분 |
|---|---|---|
| 칸 크기 | 0.4 m | 계획서 3절의 선언 해상도 |
| 최고 속도 | 0.460 m/s | Create 3 문서(2차 출처, 9a) |
| 칸당 최소 이동 시간 | 0.4 m / 0.460 m/s = 0.870 s | 산술 |
| **제안 `micro_step_s`** | **1.0 s** | 제안(아래 가정) |

근거와 가정:

1. 한 마이크로스텝에 한 칸(0.4 m) 이동하는 것이 기존 환경의 이동 단위라는 점은 이 시트에서 코드를 읽어 확인하지 않았다. 환경 쪽 확인은 작업 C 담당이다.
2. 최고 속도로 칸당 0.870 s가 걸린다. 가속, 감속, 회전, 경로 추종 지연은 이 산술에 포함하지 않았다(가정). 이를 흡수하려고 0.870 s를 위로 반올림해 **1.0 s**를 제안한다. 이는 평균 이동 속도를 0.4 m/s(최고 속도의 87%)로 둔다는 뜻이며, 이 평균 속도는 근거 없는 가정이다.
3. 보수적인 대안으로 평균 속도를 최고 속도의 절반(0.23 m/s)으로 두면 칸당 약 1.74 s이다. 어느 쪽이든 로봇이 한 마이크로스텝에 두 칸 이상 가지 않도록 하는 상한 조건만 지키면 되며, `micro_step_s`는 프로필 필드가 아니라 환경 설정 값으로 두고 결과에 기록하기를 권한다.
4. 그늘 페이딩의 상관(아래 3절의 `shadow_rho`)은 시간이 아니라 이동 거리에 대한 함수이므로 마이크로스텝 길이에 직접 의존하지 않는다. 한 칸 이동당 상관 계수는 `exp(-0.4 / d_c)`이다.
5. Create 3의 실제 최고 속도가 문서값(0.460 m/s)과 다르면 위 산술만 바꾸면 된다. 안전 기능을 켠 상태의 속도 상한은 이 시트에서 확인하지 못했다.

## 3. 프로필 제안표

공통 표기: **[문]** = 3절의 값이 위 1절의 문헌 값을 그대로 쓴 것(괄호에 항목 번호), **[계]** = 문헌 값에서 식으로 계산한 것, **[임]** = 임의 선택(문헌 근거 없음, 범위만 문헌 안), **[차]** = 문헌 값을 다른 환경(실외, 다른 대역)에서 차용한 것.

PER 곡선 형식(모든 프로필 공통, 제안): 선택된 속도의 SNR 마진 `m = SNR - SNR_th`(dB)에 대해
`PER_ref(m) = 1 / (1 + exp(per_slope * (m - m0)))`, `m0 = -ln(9) / per_slope`(마진 0 dB에서 PER 10%가 되도록 앵커). 이 앵커는 802.11 감도 정의가 PER 10%라는 사실(5a)에서 온 것이며 **[문]**, 로지스틱 형태와 기울기는 **[임]**(7b). 프레임 길이 L에 대한 보정은 `PER(L) = 1 - (1 - PER_ref)^(L / L_ref)`로 두며 독립 오류 가정은 7a에서 온 것이다 **[문]**. 기준 프레임 길이 `L_ref`는 감도 시험의 PSDU 길이(802.11ac는 4096 바이트(5a), 802.15.4는 20 옥텟(6d))를 따르는 것이 일관되나 최종 선택은 작업 A에 맡긴다 **[임]**.

SNR 문턱은 `최소 감도 - 잡음 바닥`으로 계산했다 **[계]**. 이 방식은 표준이 정한 최소 감도(실제 칩보다 5-6 dB 보수적, 5c와 5a 비교)를 쓰므로 **실제 장치보다 필요한 SNR이 큰 보수적 표**이다. 잡음 바닥은 `-174 + 10 log10(B) + NF`(4a)이다.

### 3.1 매개변수 (대역, 전력, 경로 손실, 그늘, 벽)

| 매개변수 | `wifi5_office` | `wifi24_office` | `sub_ghz_lowrate` | `cluttered_degraded` |
|---|---|---|---|---|
| 중심 주파수 `freq_mhz` | 5180 [임] (ITU의 5.2 GHz 대역 안에서 선택, 5a의 해당 채널 번호는 확인하지 못함) | 2437 [임] (2.4 GHz ISM 대역 가운데 채널) | 868 [차] (802.15.4와 802.11ah 서술에 나오는 유럽 대역, 6c, 6d) | 2437 [임] |
| 대역폭 `bandwidth_hz` | 20e6 [문] (5a의 20 MHz) | 20e6 [문] | 1e6 [문] (6a, 6b의 1 MHz) | 20e6 [문] |
| 송신 전력 `ptx_dbm` | 15 [차] (5f의 2.4 GHz 사무실 설정값을 5 GHz에 차용) | 15 [문] (5f) | 10 [문] (6c의 유럽 AP 가정) | 10 [임] (열악 프로필, 낮춤) |
| 잡음 지수 `nf_db` | 7 [임] (Wi-Fi 칩 NF는 확인하지 못함. 4b의 3-5 dB보다 높게 잡음) | 7 [임] | 5 [문] (4b의 단말 값) | 10 [임] |
| 잡음 바닥 `noise_dbm` | -93.99 [계] | -93.99 [계] | -109.00 [계] | -90.99 [계] |
| 1 m 기준 손실 `pl0_db` | 46.3 [계] (1e) | 39.7 [계] | 30.8 [계] | 39.7 [계] |
| 거리 지수 `path_loss_exp` | 2.0 [문] (ITU 개방 공간과 시선 N 약 20, 1c) | 2.0 [문] | 2.0 [문] | 3.0 [문] (2a의 맞춤 n = 3, 벽 명시 모형에서 얻은 값) |
| 벽 1개당 감쇠 `wall_loss_db` | 14 [임] (문헌 확인 범위 2.7-17.8 dB 안, 2a, 2b) | 10 [임] (같은 범위) | 7 [임] (같은 범위. 서브 GHz가 벽 손실이 작다는 것은 일반 지식이며 열어 본 자료로 확인하지 못함) | 18 [임] (문헌 확인 범위의 상단, 2a의 17.78) |
| 그늘 표준편차 `shadow_sigma_db` | 12 [문] (ITU 사무실 5.2 GHz, 3a) | 10 [차] (ITU 사무실 1.8-2 GHz 값을 2.4 GHz에 차용, 3a) | 10 [차] (같은 값을 868 MHz에 차용. 900 MHz 그늘 값은 표에 없음) | 12 [문] (3a의 문헌 최댓값) |
| 상관 거리 `shadow_decorr_m` | 4.5 [차] (3c의 실외 도시 OLOS 값) | 4.5 [차] | 4.5 [차] | 4.5 [차] |
| 한 칸당 상관 계수 `shadow_rho` | 0.915 [계] (`exp(-0.4/4.5)`) | 0.915 [계] | 0.915 [계] | 0.915 [계] |

주의: `shadow_decorr_m`의 실내 값은 열어 본 자료에 없다. 4.5 m는 실외 차량 통신(5.6 GHz) 측정값이므로, 실내에서 이 값이 맞다는 근거는 없다 **[차]**. 쌍(link) 단위 상관은 두 로봇이 모두 움직일 때 `d`를 두 로봇의 이동 거리 합으로 정의하는 것이 자연스러우나 문헌 근거는 확인하지 못했다.

### 3.2 속도표 `(SNR 문턱 dB, 속도 bit/s)`

속도는 모두 PHY 공칭 속도이며, MAC 효율(3.3)을 곱한 값이 실효 속도이다.

`wifi5_office`와 `wifi24_office`(동일 표): 802.11n/ac 20 MHz, 1 스트림, MCS0-7.

| MCS | SNR 문턱 [계] | 속도 bit/s [문] (5d) | 감도 dBm (근거) |
|---|---|---|---|
| 0 | 12.0 | 6.5e6 | -82 (5a, 802.11ac) |
| 1 | 15.0 | 13e6 | -79 |
| 2 | 17.0 | 19.5e6 | -77 |
| 3 | 20.0 | 26e6 | -74 |
| 4 | 24.0 | 39e6 | -70 |
| 5 | 28.0 | 52e6 | -66 |
| 6 | 29.0 | 58.5e6 | -65 |
| 7 | 30.0 | 65e6 | -64 |

- 감도는 802.11ac 표(5a)이다. `wifi24_office`는 802.11n을 쓰는 대역이지만 **802.11n의 표준 최소 감도는 확인하지 못했다**(5b). 두 프로필에 같은 표를 쓴 것은 단순화이며 **[임]**에 가깝다.
- 5 GHz와 2.4 GHz 프로필이 같은 속도표를 쓰므로 두 프로필의 차이는 주파수(PL0), 벽 손실, 송신 전력, 잡음 지수에서만 나온다.
- 속도 단위: 문헌은 Mbit/s로 적혀 있고 코드 입력은 bit/s이다(예: 6.5 Mbit/s = 6.5e6 bit/s).

`sub_ghz_lowrate`: 802.11ah 1 MHz 폭, 1 스트림, 감도가 확인된 두 속도만 쓴다.

| MCS | SNR 문턱 [계] | 속도 bit/s [문] (6a) | 감도 dBm (근거) |
|---|---|---|---|
| 10 (2회 반복) | 11.0 | 0.15e6 | -98 (6b) |
| 0 | 14.0 | 0.30e6 | -95 (6b) |

- MCS1-9의 1 MHz 감도를 확인하지 못해 표에 넣지 않았다. 속도를 더 넣으려면 감도 근거를 먼저 확보해야 한다.
- IEEE 802.15.4의 868 MHz BPSK 20 kb/s(감도 -92 dBm, PER < 1%, 6d)는 더 낮은 속도 선택지다. 이 시트에서는 802.11ah와 PER 정의(10% 대 1%)가 달라 한 표에 섞지 않았다. 필요하면 별도 프로필로 추가한다.

`cluttered_degraded`: `wifi24_office`와 같은 MCS 표를 쓰되 NF를 10 dB로 올렸으므로 SNR 문턱이 3 dB 낮아진다(잡음 바닥 -90.99 dBm). 이는 같은 감도 표에 더 높은 잡음 바닥이 대응하는 결과이며, 실제로는 NF가 높은 장치의 감도가 나빠지는 것이 정상이므로 **감도가 아니라 SNR 문턱을 고정해 NF만 바꾸는 방식이 더 일관된다.** 이 프로필에서는 SNR 문턱을 `wifi24_office`와 같은 값(12, 15, 17, 20, 24, 28, 29, 30 dB)으로 두는 것을 권한다 **[임]**. 위 수치(9.0-27.0 dB)는 같은 감도 표를 유지한 경우의 계산값이다.

| MCS | SNR 문턱 (권장, wifi24와 동일) [임] | 참고: 감도 고정 시 [계] | 속도 bit/s [문] |
|---|---|---|---|
| 0 | 12.0 | 9.0 | 6.5e6 |
| 1 | 15.0 | 12.0 | 13e6 |
| 2 | 17.0 | 14.0 | 19.5e6 |
| 3 | 20.0 | 17.0 | 26e6 |
| 4 | 24.0 | 21.0 | 39e6 |
| 5 | 28.0 | 25.0 | 52e6 |
| 6 | 29.0 | 26.0 | 58.5e6 |
| 7 | 30.0 | 27.0 | 65e6 |

### 3.3 오류율, 경합, 재시도

| 매개변수 | `wifi5_office` | `wifi24_office` | `sub_ghz_lowrate` | `cluttered_degraded` |
|---|---|---|---|---|
| 프레임 오류율 기울기 `per_slope` (1/dB) | 1.5 [임] | 1.5 [임] | 1.5 [임] | 1.0 [임] (더 완만한 곡선) |
| 마진 0 dB에서의 PER | 0.10 [문] (5a) | 0.10 [문] | 0.10 [차] (802.15.4는 0.01, 6d. 802.11ah의 PER 기준은 5절 자료에서 확인한 것이 "PER < 10%"이며 ar5iv 판 표 IV 주석에 근거, 6c) | 0.10 [문] |
| 반송파 감지 범위 `cs_range_m` | 아래 주 참고 | 아래 주 참고 | 아래 주 참고 | 아래 주 참고 |
| MAC 효율 `mac_efficiency` | 0.55 [임] | 0.55 [임] | 0.60 [임] | 0.45 [임] |
| 링크 재시도 한도 `max_link_retries` | 7 [임] | 7 [임] | 7 [임] | 7 [임] |

주:

- `per_slope` 1.0-1.5 /dB는 마진이 약 3 dB 늘면 PER이 10%에서 약 0.1%대로 내려가는 곡선이다. 실제 곡선의 기울기를 읽은 문헌 값이 없으므로 **[임]**이며, 감도(PER 10%)를 앵커로만 쓰고 기울기는 민감도 시험으로 바꿔 보아야 한다.
- `cs_range_m`: 문헌에서 값을 읽지 못했다. 반송파 감지 임계값(dBm)에서 평균 경로 손실로 환산하는 방식을 권한다. 예를 들어 감지 임계값을 가장 낮은 MCS의 감도와 같다고 두면, 이 시트의 파라미터에서 **벽이 없는 시선 거리**는 `wifi5_office` 약 343 m, `wifi24_office` 약 730 m, `cluttered_degraded` 약 55 m, `sub_ghz_lowrate` 약 7 km이다(`d = 10^((Ptx - 감도 - PL0 - 벽수 x 벽손실) / (10 n))`의 산술 결과). 이 값은 모두 벽이 없는 단순 산술이며 지도의 크기(약 64 m x 96 m, 계획서 3절의 160 x 240칸, 0.4 m/칸)보다 훨씬 길 수 있다. 감지 임계값 자체는 문헌에서 확인하지 못했으므로 **[임]**이다.
- 벽이 있으면 도달 거리가 크게 줄어든다. 같은 산술에서 `wifi5_office`는 벽 1개 68.5 m, 2개 13.7 m, 3개 2.7 m이고, `wifi24_office`는 벽 1개 230.8 m, 2개 73.0 m, 3개 23.1 m, `cluttered_degraded`는 벽 1개 13.9 m, 2개 3.5 m, 3개 0.9 m이다(그늘 페이딩과 속도 적응 제외). 즉 이 파라미터에서는 `cluttered_degraded`가 이름대로 벽에 매우 민감한 프로필이다.
- **`sub_ghz_lowrate`는 거리와 벽으로 거의 끊기지 않는다**(벽 3개에서도 약 650 m). 이 프로필의 열화는 거리가 아니라 낮은 속도(0.15-0.3 Mbit/s)와 경합에서 나온다. 거리 지수 2.0과 벽 7 dB 선택이 근거가 약하므로, 이 프로필로 "서브 GHz가 더 멀리 간다"를 주장하려면 먼저 지수와 벽 값의 근거를 보강해야 한다.
- `mac_efficiency`: PHY 속도 대비 응용 처리율 비율이며 문헌 값을 열어 보지 못했다. 0.45-0.60은 모두 **[임]**이다.
- `max_link_retries`: 802.11에는 재시도 한도가 있다는 점은 8a의 문서가 "maximum number of retries R"로 서술한다. 값 7은 확인하지 못했다.
- 경합(계획서 4.3절 2항): 활성 이웃 수 k에 대해 유효 속도를 `rate / (1 + k)`로 두는 단순 공기시간 분배는 **[임]**이다. 8a는 포화 처리율이 활성 노드 수에 따라 결정되는 모형이 있음을 서술할 뿐, 감소 비율 수치는 열어 본 문서에서 읽지 못했다(8b 미열람). 이 단순 모형이 Bianchi 모형의 처리율과 얼마나 다른지는 확인하지 못했다.

## 4. 한계와 측정 프로필로 교체하는 방법

### 4.1 한계

1. 이 프로필 네 개는 **표준 모형 기반 합성 값이며 측정으로 보정되지 않았다.** "실제 무선 환경"이 아니라 "표준 모형 기반 실제형 합성 링크"로만 부른다(계획서 4.1절).
2. 문헌에서 읽은 값도 다른 환경의 값이다. 예: 그늘 표준편차는 ITU 표의 값(2 GHz와 5.2 GHz)을 2.4 GHz와 868 MHz에 차용했고, 상관 거리는 실외 차량 통신 값을 썼다. 벽 감쇠는 문헌에서 2.7 dB와 17.8 dB가 같이 나와 범위만 확인했고, 프로필의 구체값은 임의 선택이다.
3. 이 시트의 SNR 문턱은 표준 최소 감도에서 계산한 보수적 값이다. 실제 칩의 감도는 5-6 dB 좋을 수 있다(5a와 5c 비교, 칩 한 종류 기준).
4. 확인하지 못한 항목: COST 231 벽 종류별 값(2c), 802.11n 표준 감도(5b), 802.11ac MCS8 속도(5e), Wi-Fi 칩의 잡음 지수와 송신 전력(4b, 5f), 802.11ah의 MCS1-9 감도(6b), PER 곡선의 로지스틱 근사 근거(7b), Bianchi 2000 원논문(8b), 실내 그늘 상관 거리(3c), 반송파 감지 임계값, MAC 효율, 재시도 한도 값.
5. 로봇의 실제 무선 칩 SKU(5g), 안테나 이득, 실내 링크 품질은 이 저장소에 없다(9b).
6. 모형이 단일 기울기만 쓰므로, ITU가 서술한 제1 프레넬 영역 경계 이후의 기울기 증가(1c)와 다중 경로 소규모 페이딩은 반영하지 않는다.
7. 열어 본 자료 중 일부(6c의 ar5iv 판 논문)는 웹 열람 도구의 요약을 거쳐 읽었으므로 원문 문장을 직접 대조하지 못했다. 이 시트에서 그 항목은 "원문 확인(2차)"로 표시했다.
8. 이 시트에는 이 연구를 특정하는 정보를 외부 검색어에 넣지 않았다.

### 4.2 측정 프로필로 교체하려면

`docs/equipment/LoCoBot/PROTOCOL_LINK_MEASUREMENT.md`의 절차로 다음을 얻어 같은 프로필 필드에 넣는다.

| 프로필 필드 | 필요한 측정 | 도구와 절차(문서) |
|---|---|---|
| `path_loss_exp`, `pl0_db` | 시선이 열린 복도에서 2, 5, 10, 15, 20, 30 m의 RSSI | `measure_link.py sample`, 3절 |
| `wall_loss_db` | 같은 거리에서 벽 0, 1, 2, 3개의 RSSI 차(재질 기록) | 같은 문서 3절 |
| `shadow_sigma_db`, `shadow_decorr_m`, `shadow_rho` | 한 지점 고정 60초의 RSSI 표준편차, 그리고 **이동 중 링크**(문서는 이동 중 측정을 포함하지 않으며 별도 측정이 필요하다고 적음) | 같은 문서 2, 3절 |
| 속도표와 SNR 문턱 | 지점별 RSSI와 실제 선택된 MCS, TCP와 UDP 처리율 | `throughput`, 같은 문서 4절. 칩 SKU와 드라이버, 채널 폭 기록(5절) |
| `per_slope`와 마진 0 dB의 PER | 지점별 패킷 손실률과 RSSI(또는 SNR)의 대응 | `sample`의 ping 손실률, 같은 문서 2절 |
| `mac_efficiency`, 경합 | 노드 수를 바꿔 가며 동시 전송한 처리율 | 이 문서에는 해당 절차가 없어 추가 설계가 필요하다 |
| 네트워크 구성(인프라 대 메시) | 구성 선택과 NUC 무선 칩의 메시와 IBSS 지원 여부 확인 | 같은 문서 1절과 7절 |

측정이 끝나면 이 시트의 "문헌 값" 열을 "측정 값" 열로 바꾸고, 합성 프로필은 측정 프로필과 비교하는 기준으로 남긴다.

## 5. 열어 본 주소 목록

열린 날짜는 모두 2026-11-18이다.

| # | 제목 | 주소 | 쓴 곳 |
|---|---|---|---|
| 1 | Rec. ITU-R P.1238-3 (2003) | https://www.itu.int/dms_pubrec/itu-r/rec/p/R-REC-P.1238-3-200304-S!!PDF-E.pdf | 1a, 1b, 1c, 2d, 3a |
| 2 | Practical Simplified Indoor Multiwall Path-Loss Model (Kang, Seo, 2020) | https://arxiv.org/pdf/2009.11794 | 2a, 2c |
| 3 | Realistic Indoor Path Loss Modeling for Regular WiFi Operations in India (2017) | https://arxiv.org/pdf/1707.05554 | 1d, 2b, 3d, 5f |
| 4 | A Measurement Based Shadow Fading Model for V2V Network Simulations (Abbas 외, 2012) | https://arxiv.org/pdf/1203.3370 | 1f, 3b, 3c |
| 5 | TSEK38 Radio Frequency Transceiver Design, Lecture 6 handouts (Linköping, 2019) | https://studieinfo.liu.se/download/coursedocument/8bacd557-eab5-4853-8078-56e0272694e1/TSEK38_2019_L6_handouts.pdf | 4a |
| 6 | Range Extension in IEEE 802.11ah Systems Through Relaying (Kocan 외, 2017) | https://arxiv.org/pdf/1812.06731 | 4b, 6a, 6b, 6c, 7a |
| 7 | Throughput and Range Characterization of IEEE 802.11ah (ar5iv 판) | https://ar5iv.arxiv.org/html/1604.08625 | 6c |
| 8 | 802.11ac Receiver Minimum Input Sensitivity Test (MathWorks) | https://www.mathworks.com/help/wlan/ug/802-11ac-receiver-minimum-input-sensitivity-test.html | 5a, 7c |
| 9 | 9.4.1 IEEE 802.11 Receiver Performance (Microchip ATWILC3000A) | https://onlinedocs.microchip.com/oxy/GUID-04DF72D6-FAA7-410A-A90B-E7F4B7F3D676-en-US-2/GUID-EA53B129-6FBC-49B5-B0F9-0C763D3DA312.html | 5c |
| 10 | 802.11n MCS rates (Extreme Networks WiNG 5.9.6) | https://documentation.extremenetworks.com/WiNG/5.9.6/WCSRG/GUID-D3C20B39-BE9E-4F6F-9775-EBED5973A461.shtml | 5d |
| 11 | IEEE 802.15.4b PHY clause draft (IEEE 802.15, 2003-2005) | https://www.ieee802.org/15/pub/05/15-05-0101-01-004b-4b-phy-clause-draft.pdf | 6d |
| 12 | Remarks on IEEE 802.11 DCF Performance Analysis (Bianchi, Tinnirello, 2005) | https://www.eecis.udel.edu/~cshen/Power/Papers/01496609.pdf | 8a |
| 13 | 로컬 `docs/equipment/LoCoBot/SPEC_COMMUNICATION.md` | (로컬 파일) | 5g, 9b |
| 14 | 로컬 `docs/equipment/LoCoBot/SPEC_MOBILE_BASE_CREATE3.md` | (로컬 파일) | 9a, 2절 |
| 15 | 로컬 `docs/equipment/LoCoBot/PROTOCOL_LINK_MEASUREMENT.md` | (로컬 파일) | 4.2절 |

열려고 했으나 내용을 읽지 못한 주소(근거로 쓰지 않음):

| 제목 | 주소 | 결과 |
|---|---|---|
| Rec. ITU-R P.1238-12 | https://www.itu.int/dms_pubrec/itu-r/rec/p/R-REC-P.1238-12-201908-S!!PDF-E.pdf | HTTP 404. 최신 개정판의 N, 그늘 값은 확인하지 못함 |
| Bianchi 2000 원논문 | https://s2.smu.edu/~camp/courses/ee8378/materials/bianchi2000.pdf | HTTP 403 |
| Le (2004) 802.15.4 비교 자료 | https://web.eecs.umich.edu/~prabal/teaching/eecs598-w10/readings/Le04.pdf | 내려받았으나 이미지 기반 PDF라 텍스트를 읽지 못함. 근거로 쓰지 않음 |

검색만 하고 열지 않은 것: COST 231 최종 보고서와 벽 종류별 표, Gudmundson(1991) 원문, IEEE 802.11 표준 원문, 로지스틱 PER 근사를 다룬 arXiv 2608.21564. 이들은 위 표에서 "확인하지 못함"으로 처리했다.
