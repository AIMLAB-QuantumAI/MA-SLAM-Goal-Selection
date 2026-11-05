"""Build bibliography/Obsidian entry points from the reviewed new notes."""
from pathlib import Path
import json,re,hashlib
P=Path('C:/AIMLAB/projects/MA-SLAM-Goal-Selection'); D=P/'docs/documents'; T=P/'thesis'; A=P/'archive/papers'
rows=json.loads((A/'literature_manifest_20261022.json').read_text(encoding='utf-8'))
verified={
'P01':('2005','IEEE Transactions on Robotics, 21(3); content inspected in author manuscript','https://www.ipb.uni-bonn.de/people/cyrill-stachniss/index.html'),
'P02':('2019 preprint; 2020 final-publication metadata','arXiv:1905.12191v1; Autonomous Robots 44:647–671 (author metadata only)','https://linkslab.engr.uconn.edu/wp-content/uploads/sites/246/2020/09/CARE_Presentation.pdf'),
'P03':('2025','IEEE Transactions on Robotics 41:3385–3401; DOI 10.1109/TRO.2025.3567478',None),
'P04':('2022','arXiv:2206.02245v1; final venue unconfirmed','https://arxiv.org/abs/2206.02245'),
'P05':('2024; inspected v3 dated 2025-10-21','arXiv:2409.04730v3; final venue unconfirmed',None),
'P06':('2026','arXiv:2604.10433v1; final venue unconfirmed','https://arxiv.org/abs/2604.10433'),
'P07':('2024; inspected v2 dated 2025-12-04','arXiv:2412.19876v2; final venue unconfirmed',None),
'P08':('2026','arXiv:2603.07699v1; final venue unconfirmed',None),
'P09':('2024','arXiv:2403.13093v1; final venue unconfirmed','https://arxiv.org/abs/2403.13093'),
'P10':('2023','IEEE Robotics and Automation Letters 8(1):272–279; DOI 10.1109/LRA.2022.3224667',None),
'P11':('2026','IEEE Internet of Things Journal 13(17):39641–39655; DOI 10.1109/JIOT.2026.3708006','https://ira.lib.polyu.edu.hk/handle/10397/121084'),
'P12':('2017','University of Southampton, PhD thesis; selected chapters reviewed','https://eprints.soton.ac.uk/422425/1/Final_submission_Thesis_2017.pdf')}
for r in rows:
    ident=r['id']; note=next(T.glob(ident+'_*.md')); txt=note.read_text(encoding='utf-8')
    author=re.search(r'^- 저자: (.+)$',txt,re.M).group(1)
    author=re.split(r' \(PDF|\. PDF|\. University',author)[0].rstrip('.')
    r['index_metadata_original']={k:r.get(k) for k in ['authors','year','venue','doi']}
    r['verified_authors']=author
    r['citation_year'],r['citation_source'],primary=verified[ident]
    found=re.search(r'^- 출처 URL: (.+)$',txt,re.M)
    r['primary_metadata_url']=primary or (found.group(1).strip() if found else r.get('url',''))
    r['note']=str(note)
    r['review_scope']='selected chapters: front matter, contributions, ch8, conclusion' if ident=='P12' else 'full PDF text'
    r['verification']='source read, not independently reproduced'
    pdf=Path(r['project_pdf']);r['bytes']=pdf.stat().st_size
    r['sha256']=hashlib.sha256(pdf.read_bytes()).hexdigest()
    r['collection_date']='2026-10-22'
(A/'literature_manifest_20261022.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf-8')
access=[dict(id='M01',title='Beamforming Design for Integrated Sensing, Over-the-Air Computation, and Communication in Internet of Robotic Things',authors=['Kai Dong','Sergiy A. Vorobyov','Hao Yu','Tarik Taleb'],year=2024,venue='IEEE Internet of Things Journal 11(20):32478–32489',doi='10.1109/JIOT.2024.3433390',primary_url='https://oulurepo.oulu.fi/handle/10024/51591',status='metadata_only',reason='institutional page readable in web tool; direct HTTPS download returned HTTP 403; full text not reviewed; not proof of paywall',attempt_date='2026-10-22')]
(A/'access_limited_bibliography_20261022.json').write_text(json.dumps(access,ensure_ascii=False,indent=2),encoding='utf-8')
fm='---\ntitle: "IoT-J 문헌 조사 및 검증 서지 목록"\ndate: 2026-10-22\ntags:\n  - ma-slam\n  - literature-review\n  - journal/iotj\n---\n'
parts=[fm,'# 문헌 조사 및 검증 서지 목록','## 조사 범위와 선정 규칙',
'이번 조사는 2026-10-22의 집중 범위 조사다. 체계적 문헌고찰이나 모든 DB의 전수 검색을 뜻하지 않는다. 중앙 `C:/AIMLAB/archive/papers`와 `find_paper.py` 색인을 먼저 검색했고, 웹 검색 후 저널 공식 페이지·arXiv·저자 연구실·대학 저장소의 1차 자료로 확인했다. IEEE Xplore·Google Scholar·Semantic Scholar 전체를 직접 검색했다고 주장하지 않는다.',
'최근 문헌은 2021–2026년을 우선한다. 제한 통신 탐사, 부분 고장, 데이터 전달, 목표 배정, 비용 있는 동기화와 직접 관련된 문헌을 선정했다. 기존 아이디어와 중복되는지를 확인하기 위해 P01(2005), P02(2019 프리프린트/2020 최종 서지), P12(2017 학위논문)를 예외로 포함했다. P12는 관련 장만 검토했다.',
'확보한 원문은 12편이다. 11편은 기존 중앙 원문을 SHA-256이 같은 사본으로 수집했고, P11 1편을 공개 기관 저장소에서 새로 내려받았다. 전문 텍스트 검토 11편, 부분 장 검토 1편이며 추가 M01 1편은 서지정보만 확인했다. 미검토 M01의 초록을 결과 근거로 사용하지 않는다.',
'파일명은 기존 중앙 원문의 제목 기반 이름을 유지하고, 새 P11도 제목 기반으로 저장했다. 논문별 PDF·쪽수·크기·해시·원출처·분석 노트는 [[projects/MA-SLAM-Goal-Selection/archive/papers/literature_manifest_20261022.json|수집 대장]]에서 확인한다. 전역 색인 및 sync_all.py는 신규 저장 위치 제한 때문에 수정·실행하지 않았다.',
'## 사용한 검색 표현과 출처',
'로컬 검색: `multi robot exploration communication failure`. 웹 탐색 표현은 `multi-robot exploration communication`, `Internet of Things Journal multi-robot`, `PRoID IR2 exploration`, `CARE Cooperative Autonomy`, `R-FAC Resilient Value Function`, `Coordinated Multi-Robot Exploration 2005` 및 DOI/제목 기반 확인이다. 관련성이 없는 검색 결과는 제외했다. 영어 중심이며 비영어 자료, 모든 최신 최종 판본, 2026년 후속작 전체를 포괄하지 않는다.',
'## 논문별 서지정보와 원문',
'연도는 프리프린트 최초 등록일·검토 판본일·최종 게재연도를 구분한다. 아래 원문 분석은 연구자의 보고 내용을 요약한 것이며 실험을 재현한 결과가 아니다.']
for r in rows:
    ident=r['id'];rel=Path(r['note']).relative_to(Path('C:/AIMLAB')).with_suffix('').as_posix()
    pdf=Path(r['project_pdf']).relative_to(Path('C:/AIMLAB')).as_posix()
    parts.extend([f"### {ident}. {r['title'].replace(' - ', ': ',1)}",f"- 저자: {r['verified_authors']}",f"- 연도: {r['citation_year']}",f"- 출처: {r['citation_source']}",f"- 서지 확인: [1차 출처]({r['primary_metadata_url']})" if r['primary_metadata_url'] else '- 서지 확인: 로컬 PDF 표제 및 본문',f"- 원문: [[{pdf}|PDF]], {r['pages']}쪽, {r['bytes']:,} bytes; [[{rel}|논문별 분석]]",f"- 검토 범위: {'관련 장 한정' if ident=='P12' else 'PDF 전문 텍스트'}; 정량값의 표·쪽수와 한계는 개별 노트에 기록한다."])
parts.extend(['## 접근 제한 및 서지정보만 확인한 문헌',
'M01. Kai Dong, Sergiy A. Vorobyov, Hao Yu, Tarik Taleb, “Beamforming Design for Integrated Sensing, Over-the-Air Computation, and Communication in Internet of Robotic Things,” IEEE Internet of Things Journal, 11(20), 32478–32489, 2024. DOI: 10.1109/JIOT.2024.3433390. [기관 서지정보](https://oulurepo.oulu.fi/handle/10024/51591). 공개 페이지는 확인했지만 직접 수집 요청이 HTTP 403으로 실패했다. 접근 제한 원인이 유료 장벽인지 서버 정책인지는 미확인이다. 원문 결과·알고리즘은 미검토이며 PDF 수집 수에 포함하지 않는다.',
'## 연구 포지셔닝과 읽기 순서',
'최소 경로는 P06 PRoID-Safe → P05 IR2 → P12 학위논문 8장 → P11 BiRL이다. 먼저 가장 가까운 relay·재접속·고장 노드 재활용·IoT-J 계층 탐사와 겹치는 범위를 제거한다. 이어 P02 CARE와 P03 R-FAC로 고장·재배정 기준선을 설계하고, P04 ACHORD로 실제 전송 큐·지연·배치 비용의 수준을 확인한다. P07·P08·P09·P10은 무선 관측·임시 host·통신 교란·학습형 탐사 대안을 비교하는 데 쓴다. P01은 frontier 효용과 중복 억제의 기본 계보다.',
'“실패를 다룬다”, “연결 성분 안에서 지도를 공유한다”, “정지 relay를 쓴다”, “목표 선택에 RL을 쓴다”는 단독 기여가 되기 어렵다. 새 주장에는 같은 정보와 비용에서 작업 중복 감소·전달 완료·회수 지연을 함께 검증하는 근거가 필요하다. 수집한 문헌에서 직접 확인하지 못한 기능을 그 분야 전체에 존재하지 않는다고 단정하지 않는다.'])
(D/'iotj_proposal'/'literature_review_iotj_20261022.md').write_text('\n\n'.join(parts)+'\n',encoding='utf-8')
hub=['---\ntitle: "MA-SLAM IoT-J 문헌 허브"\ndate: 2026-10-22\ntags:\n  - ma-slam\n  - moc\n  - journal/iotj\n---\n','# MA-SLAM IoT-J 문헌 허브',
'이 폴더는 `C:/AIMLAB` Obsidian 볼트 안에 직접 저장되어 있다. 별도 볼트·심볼릭 링크·외부 폴더 등록은 필요하지 않다. 루트 `.obsidian/app.json`의 제외 목록에는 새 thesis 및 archive/papers, docs/documents 경로가 없다. 원문과 요약을 위키링크로 연결했다.',
'[[projects/MA-SLAM-Goal-Selection/docs/documents/handoff/SESSION_CONTEXT_IOTJ_20261022|향후 세션 진입 문서]] · [[projects/MA-SLAM-Goal-Selection/docs/documents/iotj_proposal/research_proposal_iotj_20261022|연구 제안서]] · [[projects/MA-SLAM-Goal-Selection/docs/documents/iotj_proposal/literature_review_iotj_20261022|검증 서지 및 검색 범위]]',
'## 논문 목록']
for r in rows:
    rel=Path(r['note']).relative_to(Path('C:/AIMLAB')).with_suffix('').as_posix()
    hub.append(f"- [[{rel}|{r['id']} {r['title']}]]")
hub.extend(['## Dataview 자동 목록','Dataview가 켜진 기존 볼트에서 이 폴더의 paper_id가 있는 노트를 자동 집계한다. 실제 Obsidian 화면 렌더링은 이번 작업에서 확인하지 않았다.',
'```dataview\nTABLE paper_id AS ID, status AS 검토상태, date AS 작성일\nFROM "projects/MA-SLAM-Goal-Selection/thesis"\nWHERE paper_id\nSORT paper_id ASC\n```',
'## 참조 가능성과 세션 자동 주입의 구분',
'파일은 다음 세션에서도 보관·검색·링크 참조할 수 있다. 그러나 모든 LLM 채팅에 자동으로 이 내용을 주입하는 설정은 만들지 않았다. 기존 루트 AGENTS.md나 앱·볼트 설정 변경은 이번 지정 산출물 범위에 포함하지 않는다. 새 세션에서 위 진입 문서를 지정하면 최신 근거와 미확인 사항을 함께 읽을 수 있다. Dataview 자동 집계와 LLM 자동 문맥 로딩은 서로 다른 기능이다.'])
(T/'00_IoTJ_Literature_Hub_20261022.md').write_text('\n\n'.join(hub)+'\n',encoding='utf-8')
print('Bibliography',len(rows),'PDFs; metadata only',len(access))
