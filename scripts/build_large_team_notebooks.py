"""Author 06/07 as sectioned, default-off large-team experiment workbooks."""
import ast
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]


class Book:
    def __init__(self,number,title):
        self.number=number; self.cells=[]
        self.md(f'# {title}\n\n01–05의 설정·기록·짝 비교·성분 진단을 참고한 대규모 실험 준비 노트북이다. 기존 타일 반복을 주 학습 자료로 사용하지 않는다. **학습과 실제 평가 episode는 실행하지 않은 상태**로 제공한다. 모든 실행 스위치는 기본 OFF다.')
    def md(self,text): self.cells.append(dict(cell_type='markdown',metadata={},source=text.splitlines(keepends=True)))
    def code(self,text):
        ast.parse(text)
        self.cells.append(dict(cell_type='code',metadata={},source=text.splitlines(keepends=True),outputs=[],execution_count=None))
    def section(self,n,title,body): self.md(f'## {n}. {title}\n\n{body}')
    def sub(self,n,title,body,code=None):
        self.md(f'### {n}. {title}\n\n{body}')
        if code is not None:self.code(code)
    def save(self,name):
        p=ROOT/'notebooks'/name
        n=json.loads(p.read_text(encoding='utf-8'))
        for i,c in enumerate(self.cells):c['id']=f'large-{self.number}-{i:03d}'
        n['cells']=self.cells
        n['metadata']['large_team_design']=dict(version='2026-10-23',team_sizes=[4,8,16,32,64,128],training_executed_at_creation=False)
        p.write_text(json.dumps(n,ensure_ascii=False,indent=1)+'\n',encoding='utf-8')
        print(name,'cells',len(self.cells))


SETUP='''from pathlib import Path
import os, sys, json, math, hashlib, subprocess, importlib.util
os.environ.setdefault("NUMBA_NUM_THREADS", "2")
roots=[q for p in (Path.cwd(),*Path.cwd().parents) for q in (p,p/"projects"/"MA-SLAM-Goal-Selection")]
PROJECT_ROOT=next(p.resolve() for p in roots if (p/"train.py").is_file() and (p/"sim2d").is_dir())
if str(PROJECT_ROOT) not in sys.path: sys.path.insert(0,str(PROJECT_ROOT))
try:
    from IPython.display import display, Markdown
except ImportError:
    display=print
    Markdown=str
def table(rows,keys=None,limit=24):
    if not rows: print("실제 자료가 없다."); return
    keys=list(keys or rows[0].keys())
    def fmt(v): return f"{v:.3f}" if isinstance(v,float) else str(v).replace("|","/")
    lines=[" | ".join(keys)," | ".join(["---"]*len(keys))]
    lines += [" | ".join(fmt(r.get(k,"")) for k in keys) for r in rows[:limit]]
    display(Markdown("\\n".join(lines)))
print(PROJECT_ROOT, sys.executable)
'''


def common(b,case):
    b.section(1,'작업 환경과 실행 보호','01의 환경 점검과 명시적 실행 스위치를 계승한다. 다른 학습을 중단하거나 재사용하지 않는다.')
    b.sub('1.1','프로젝트와 커널','프로젝트 경로와 현재 Python을 확인하며 디렉토리를 바꾸지 않는다.',SETUP)
    b.sub('1.2','의존성과 2D/3D 경계','numpy·matplotlib·torch·gymnasium·numba를 확인한다. 자동 설치나 Isaac 실행을 수행하지 않는다.',
'''required=["numpy","matplotlib","torch","gymnasium","numba"]
missing=[name for name in required if importlib.util.find_spec(name) is None]
if missing: raise RuntimeError(f"프로젝트 커널에서 필요한 패키지를 확인한다: {missing}")
print("dependencies available; root 2D grid, ideal SLAM; Isaac/PhysX와 별도 실험")''')
    b.sub('1.3','기본 OFF 스위치','실행·준비·snapshot·평가·원본 test 그림은 각각 별도 스위치다.',
'''PREPARE_RUN=False
RUN_TRAINING=False
RUN_SNAPSHOT=False
RUN_EVALUATION=False
SHOW_HELDOUT_PREVIEW=False
CONFIRM_LAUNCH=""
GPU_ID="0"
USE_CUDA_FOR_TRAINING=False  # 사용자 수동 선택; frozen evaluation은 CPU다
PLANNER_THREADS=2
MEMORY_LIMIT_GIB=4.0
RUN_DIR=None
EVALUATION_DIR=None''')
    b.section(2,'연구 축과 팀 규모','면적 증가, 팀 수 증가, 통신·작업 기여를 하나의 효과로 합치지 않는다.')
    b.sub('2.1','4/8/16/32/64/128대','모든 프로필을 준비하며 기본 선택은 128대다. CASE와 TRACK을 바꾸면 후속 셀을 다시 실행한다.',
f'''from sim2d.scale_suite import (training_options,select_map_options,preflight_scale,prepare_scale_run,
                                 estimate_working_set,build_campaign,sample_static_positions,read_metrics,CASES)
from sim2d.industrial_maps import TEAM_SIZES,PROFILES
NUM_AGENTS=128
CASE="{case}"
TRACK="density_matched"  # density_matched | fixed_world
TRAINING_SEEDS=(7,13,29)
TRAINING_SEED=7
AGENT_DECISION_BUDGET=2097152
STATIC_SEED=20000
FAMILY="factory"
assert NUM_AGENTS in TEAM_SIZES and CASE in CASES''')
    b.sub('2.2','동일 세계와 면적 조정 트랙','fixed_world는 모든 N에서 256×192m의 같은 building ID 집합을 쓴다. density_matched는 N별 맵을 쓰되 실제 자유 면적/N을 보고한다. 정확히 일정한 밀도라고 가정하지 않는다.',
'''table([dict(agents=n,width_m=PROFILES[n]["width_m"],height_m=PROFILES[n]["height_m"],
            raster=f"{round(PROFILES[n]['height_m']/.4)}x{round(PROFILES[n]['width_m']/.4)}") for n in TEAM_SIZES])''')
    b.sub('2.3','학습 budget과 seed 단위','agent decisions=N×team decisions다. 같은 update 수를 같은 학습량이라고 부르지 않는다. map/building seed, 학습 seed, 평가 seed를 분리한다.',
'''budget_rows=[]
for n in TEAM_SIZES:
    o=training_options(n,CASE,seed=TRAINING_SEED,agent_budget=AGENT_DECISION_BUDGET)
    budget_rows.append(dict(agents=n,rollout=o["rollout_steps"],updates=o["total_updates"],
                            team_decisions=o["total_updates"]*o["rollout_steps"],
                            agent_decisions=n*o["total_updates"]*o["rollout_steps"]))
table(budget_rows)''')
    b.sub('2.4','01–05에서 계승한 것','01의 규모·보호·캠페인, 02의 실제 로그·경로·장애 분석, 03의 3D 경계, 04의 공통 조건·짝 비교·완전성, 05의 성분·작업·oracle 구분을 사용한다. 과거 결과를 새 맵 성능으로 옮기지 않는다.')
    b.section(3,'맵 라이브러리와 원본 분할','새 합성 학습 자료와 기존 산업형 simulator 맵의 외부 평가 파생본을 구별한다.')
    b.sub('3.1','맵 루트와 경로 교체','다른 디스크는 MA_SLAM_LARGE_MAP_ROOT 또는 MAP_ROOT로 지정한다. 새 맵은 NPZ와 물리 해상도가 기록된 catalog 계약으로 제공한다.',
'''MAP_ROOT=Path(os.environ.get("MA_SLAM_LARGE_MAP_ROOT",str(PROJECT_ROOT/"assets/map/scale_suite_v1_20261023"))).expanduser().resolve()
CATALOG_PATH=MAP_ROOT/"catalog.json"
if not CATALOG_PATH.is_file(): raise FileNotFoundError("catalog.json이 있는 대규모 map bundle을 MAP_ROOT로 지정한다.")
CATALOG=json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
RECORDS=CATALOG["records"]
print("catalog sha256:",hashlib.sha256(CATALOG_PATH.read_bytes()).hexdigest())''')
    b.sub('3.2','구조·크기·출처 대장','합성 96개는 전역 비균일 BSP·문·독립 장애물에서 생성했다. Arena 파생 3개는 site measurement가 아니라 simulator building이다.',
'''from collections import Counter
print("dataset:",dict(Counter(r["dataset"] for r in RECORDS)))
print("split:",dict(Counter(r["split"] for r in RECORDS)))
area_rows=[]
for n in TEAM_SIZES:
    rr=[r for r in RECORDS if r.get("agents_profile")==n and r["split"]=="train"]
    area_rows.append(dict(agents=n,maps=len(rr),min_free_m2=min(r["free_area_m2"] for r in rr),
                          min_m2_per_robot=min(r["free_area_m2"] for r in rr)/n,
                          rooms_min=min(r["rooms"] for r in rr),rooms_max=max(r["rooms"] for r in rr)))
table(area_rows)''')
    b.sub('3.3','건물·family·seed 분할','같은 family/building seed의 다른 규모는 같은 split이다. train 11000–11002, validation 21000, test-ID 31000, campus family 41000을 구분한다.',
'''groups={}
for r in RECORDS:
    groups.setdefault((r["dataset"],r["group"]),set()).add(r["split"])
assert all(len(v)==1 for v in groups.values())
print("building-group split overlap: none")
MAP_OPTIONS=select_map_options(MAP_ROOT,NUM_AGENTS,TRACK)
# 직접 교체 예: MAP_OPTIONS의 train_ids/validation_ids를 None으로 하고 train_paths/validation_paths를 지정한다.
# 외부 standalone NPZ는 {path,group,resolution_m_per_cell,resolution_status} 메타데이터도 제공한다.
print("selected train/validation:",len(MAP_OPTIONS["train_ids"]),len(MAP_OPTIONS["validation_ids"]))''')
    b.sub('3.4','외부 평가와 보수적 축소','Arena 0.1m source를 factor 4로 보수적으로 묶었다. occupied/unknown이 하나라도 있으면 coarse cell을 막고 벽을 뚫지 않는다. 통로 손실·연결성을 기록하며 원본 336개는 보존한다.',
'''OOD_ROWS=[r for r in RECORDS if r["split"]=="test_industrial_sim"]
table([dict(id=r["id"],shape=r["shape_hw"],source_free_m2=r["source_free_area_m2"],
            coarse_free_m2=r["free_area_m2"],reachable=r["target_reachable_fraction"],
            m2_per_robot=r["free_area_m2"]/NUM_AGENTS) for r in OOD_ROWS])''')
    b.section(4,'선택한 맵의 기하 검증','환경 reset·step 전에 source geometry와 단위를 확인한다. held-out 그림은 기본 노출하지 않는다.')
    b.sub('4.1','지도 ID와 무결성','map_tiles 대신 catalog ID 또는 파일 경로를 선택한다. shape와 source SHA-256을 검사한다.',
'''import numpy as np
import matplotlib.pyplot as plt
from sim2d.external_maps import load_external_map
chosen=[r for r in RECORDS if r["id"] in MAP_OPTIONS["train_ids"] and r.get("family")==FAMILY][0]
loaded=load_external_map(MAP_ROOT/chosen["prepared_file"],expected_sha256=chosen["prepared_sha256"],
                         metadata=chosen,spawn_clearance_cells=MAP_OPTIONS["spawn_clearance_cells"])
RESOLUTION=loaded.metadata["resolution_m_per_cell"]
H,W=loaded.gt_map.shape
print(chosen["id"],(H,W),"m/cell",RESOLUTION)''')
    b.sub('4.2','물리 면적·평가 mask·도달성','free area와 평가 대상은 다른 개념이다. source mask 전체 분모와 시작 성분의 이론적 도달률을 함께 확인한다.',
'''table([dict(field="free area m2",value=int((loaded.gt_map==0).sum())*RESOLUTION**2),
       dict(field="evaluation cells",value=int(loaded.evaluation_mask.sum())),
       dict(field="target reachable fraction",value=loaded.metadata["target_reachable_fraction"]),
       dict(field="safe start cells",value=int(loaded.spawn_mask.sum()))])''')
    b.sub('4.3','전체 지도와 세부 구역','원본 raster를 그린다. x/y는 metre, row는 아래로 증가한다. 확대는 표시 범위만 바꾸며 데이터를 resize하지 않는다.',
'''fig,axes=plt.subplots(1,2,figsize=(15,6))
for ax in axes: ax.imshow(loaded.gt_map==0,cmap="gray",origin="upper",extent=(0,W*RESOLUTION,H*RESOLUTION,0))
axes[0].set_title(chosen["id"])
axes[1].set_xlim(W*RESOLUTION*.25,W*RESOLUTION*.5)
axes[1].set_ylim(H*RESOLUTION*.5,H*RESOLUTION*.25)
axes[1].set_title("Detail; same raster, no data resize")
for ax in axes: ax.set_xlabel("x [m]"); ax.set_ylabel("y down [m]")
plt.tight_layout(); plt.show()''')
    b.sub('4.4','팀별 구조 아틀라스','각 팀 프로필의 train 건물 하나씩을 원본 raster로 요약한다. 패널마다 표시 배율이 다르며 실제 물리 크기는 2.2 표를 따른다.',
'''fig,axes=plt.subplots(3,6,figsize=(20,9))
for row,family in enumerate(("office","factory","logistics")):
    for col,n in enumerate(TEAM_SIZES):
        r=next(r for r in RECORDS if r.get("family")==family and r.get("agents_profile")==n and r.get("generator_seed")==11000)
        with np.load(MAP_ROOT/r["prepared_file"]) as data: g=data["gt_map"]
        axes[row,col].imshow(g==0,cmap="gray",interpolation="nearest")
        axes[row,col].set_title(f"{family} N={n}: {r['rooms']} zones",fontsize=8)
        axes[row,col].axis("off")
plt.tight_layout(); plt.show()''')
    b.section(5,'에이전트 배치와 혼잡','01의 지도/에이전트 분리 미리보기를 확장한다. 아래 배치는 static fixture이며 실제 rollout이 아니다.')
    b.sub('5.1','시작 위치와 별도 seed','random 또는 clustered를 지정한다. 시작 clearance만 검사하며 유한 반경 경로 통과를 보장하지 않는다.',
'''SPAWN_MODE="random"
positions=sample_static_positions(loaded,NUM_AGENTS,STATIC_SEED,SPAWN_MODE)
assert len(set(map(tuple,positions)))==NUM_AGENTS
print("static distinct starts:",len(positions))''')
    b.sub('5.2','4–128대 배치 비교','선택한 같은 대형 맵에서 N만 바꿔 혼잡을 본다. density_matched의 다른 world 비교와 구분한다.',
'''fig,axes=plt.subplots(2,3,figsize=(16,9))
for ax,n in zip(axes.ravel(),TEAM_SIZES):
    xy=sample_static_positions(loaded,n,STATIC_SEED,SPAWN_MODE)
    ax.imshow(loaded.gt_map==0,cmap="gray")
    ax.scatter(xy[:,0],xy[:,1],s=8,c="tab:orange")
    ax.set_title(f"N={n}; free area/robot={(loaded.gt_map==0).sum()*RESOLUTION**2/n:.1f} m2")
    ax.axis("off")
plt.tight_layout(); plt.show()''')
    b.sub('5.3','초기 통신 graph와 연결 성분','이진 graph만 계산한다. 센싱이나 환경 step을 수행하지 않는다.',
'''from sim2d.comm import comm_graph
from sim2d.research_environments import map_environment_kwargs
from train import PPOConfig,_env_configs
PPO_OPTIONS=training_options(NUM_AGENTS,CASE,seed=TRAINING_SEED,agent_budget=AGENT_DECISION_BUDGET)
PPO_OPTIONS["cuda"]=USE_CUDA_FOR_TRAINING
PPO_OPTIONS["spawn_mode"]=SPAWN_MODE
_,_,comm=_env_configs(PPOConfig(**PPO_OPTIONS),warn=False)
comm=map_environment_kwargs(dict(comm_config=comm),loaded.metadata,PPO_OPTIONS["comm_range_m"])["comm_config"]
graph=comm_graph(positions,np.zeros(NUM_AGENTS,np.int8),comm,loaded.gt_map)
print("static components:",graph.num_components,"largest fraction:",graph.largest_fraction)
fig,ax=plt.subplots(figsize=(10,7)); ax.imshow(loaded.gt_map==0,cmap="gray")
ax.scatter(positions[:,0],positions[:,1],c=graph.component_id,cmap="tab20",s=15)
for i,j in np.argwhere(np.triu(graph.adjacency,1)): ax.plot(positions[[i,j],0],positions[[i,j],1],c="cyan",alpha=.25,lw=.5)
ax.set_title("Static contact graph; not an episode result"); plt.show()''')
    b.section(6,'센싱·이동·통신의 물리 설정','이전 06/07의 cell-only 센싱을 확장해 map resolution별 물리 범위를 명시한다.')
    b.sub('6.1','범위의 metre/cell 환산','센싱은 ceil, 이동 상한은 floor로 quantize한다. 요청 거리와 실현 cell 거리를 함께 기록한다.',
'''PHYSICAL=map_environment_kwargs(dict(comm_config=comm),loaded.metadata,PPO_OPTIONS["comm_range_m"],
                                  sensor_range_m=PPO_OPTIONS["sensor_range_m"],travel_distance_m=PPO_OPTIONS["travel_distance_m"])
table([dict(quantity="sensor",requested_m=PPO_OPTIONS["sensor_range_m"],cells=PHYSICAL["lidar_radius"]),
       dict(quantity="travel cap",requested_m=PPO_OPTIONS["travel_distance_m"],cells=PHYSICAL["max_travel_per_decision"]),
       dict(quantity="radio",requested_m=PPO_OPTIONS["comm_range_m"],cells=comm.comm_range)])''')
    b.sub('6.2','local 관측·KNN·배열 계약','N과 world shape가 바뀌어도 정책 입력은 N×5×33×33, mask는 N×1089다. ground truth·평가 mask·전체 task 좌표는 정책 채널이 아니다.',
'''table([dict(agents=n,observation=f"({n},5,33,33)",action_mask=f"({n},1089)",knn_k=8) for n in TEAM_SIZES])
assert 2*PHYSICAL["lidar_radius"]+1 <= PPO_OPTIONS["local_window"]''')
    b.sub('6.3','실행 모델과 미검증 부분','grid 점 로봇·ideal SLAM이다. 센싱 sweep와 결정당 이동 상한은 거리이고 초 단위 동역학·실제 RF는 아니다. 03의 Isaac 실행을 자동 호출하지 않는다.')


def preparation(b,section):
    b.section(section,'사전 검사와 실행 폴더','source identity와 GPU/CPU 메모리 계획을 검토한 뒤에만 수동으로 준비한다.')
    b.sub(f'{section}.1','입력·분할·물리 설정 확인','read-only preflight는 optimizer나 환경 reset을 호출하지 않는다.',
'''cfg_preview,map_plan,rollout_memory,working_memory=preflight_scale(PPO_OPTIONS,MAP_OPTIONS,
                                        limit_gib=MEMORY_LIMIT_GIB,threads=PLANNER_THREADS)
table([dict(variant=cfg_preview.env_variant,agents=cfg_preview.num_agents,train_maps=len(map_plan["train"]),
            validation_maps=len(map_plan["validation"]),estimated_peak_gib=working_memory["estimated_peak_gib"])])''')
    b.sub(f'{section}.2','메모리 예산과 native 큰 맵 위험','환경 두 개·belief/cache·PPO stack·계획기 scratch를 포함한 보수적 추정이다. 실제 peak/FPS가 아니며, 4GiB는 사용자 설정값이다.',
'''memory_rows=[]
for n in TEAM_SIZES:
    opt=training_options(n,CASE)
    shape=(round(PROFILES[n]["height_m"]/.4),round(PROFILES[n]["width_m"]/.4)) if TRACK=="density_matched" else (480,640)
    e=estimate_working_set(shape,n,opt["env_variant"],opt["rollout_steps"],limit_gib=MEMORY_LIMIT_GIB,threads=PLANNER_THREADS)
    memory_rows.append(dict(agents=n,shape=shape,peak_gib=e["estimated_peak_gib"],within_limit=e["within_limit"]))
table(memory_rows)
print("unreduced 2500x2500 / 128 agents:",estimate_working_set((2500,2500),128,"component",16))''')
    b.sub(f'{section}.3','새 설정 저장과 체크포인트 보호','기존 best/last 파일을 재사용하지 않는다. 준비 시 새 UUID 폴더와 source/map/package identity를 만든다.',
'''OUTPUT_ROOT=PROJECT_ROOT/"runs"/"external_maps"
if PREPARE_RUN:
    RUN_DIR=prepare_scale_run(PPO_OPTIONS,MAP_OPTIONS,OUTPUT_ROOT,track=TRACK,
                              limit_gib=MEMORY_LIMIT_GIB,threads=PLANNER_THREADS)
    print("prepared:",RUN_DIR)
else: print("PREPARE_RUN=False: 실행 폴더를 생성하지 않는다.")''')
    b.sub(f'{section}.4','단일 초기 상태의 선택적 확인','다른 학습이 끝난 뒤 필요할 때만 한 번 reset한다. episode를 실행하는 셀이 아니다.',
'''if RUN_SNAPSHOT:
    if RUN_DIR is None: raise RuntimeError("먼저 새 실행 폴더를 준비한다.")
    from sim2d.external_training import validate_prepared_run
    from train import make_env
    env=make_env(validate_prepared_run(RUN_DIR),evaluation=True)
    obs,info=env.reset(seed=STATIC_SEED)
    print(obs.shape,info["action_mask"].shape,{k:info[k] for k in ["coverage","num_components","tasks_total"] if k in info})
    env.close()
else: print("RUN_SNAPSHOT=False: 실제 환경을 reset하지 않는다.")''')


def launch(b,n):
    b.section(n,'학습·캠페인 실행 보호','실제 작업은 기본 꺼져 있다. 캠페인 표를 만든다고 학습이 시작되지 않는다.')
    b.sub(f'{n}.1','선택한 조건의 명령 미리보기','task variant는 PPO가 goal을 덮어쓸 수 있어 학습을 거부한다. component/shared만 수동 시작 대상이다.',
'''command=[sys.executable,"-B",str(PROJECT_ROOT/"scripts/train_external_maps.py"),"--run-dir",str(RUN_DIR),"--train"]
print("preview only:",command)
print("learning supported:",PPO_OPTIONS["env_variant"]!="task_assignment")''')
    b.sub(f'{n}.2','명시적 학습 시작','다른 학습 종료 후 두 스위치를 직접 설정해야 한다. 자식 프로세스에만 GPU와 NumPy/Numba thread 환경을 전달한다.',
'''if RUN_TRAINING and CONFIRM_LAUNCH=="START_LARGE_TEAM_IPPO":
    if RUN_DIR is None: raise RuntimeError("먼저 준비한다.")
    from sim2d.external_training import validate_prepared_run
    from sim2d.research_environments import validate_training_contract
    validate_training_contract(validate_prepared_run(RUN_DIR))
    child_env=os.environ.copy()
    child_env.update(CUDA_VISIBLE_DEVICES=GPU_ID,NUMBA_NUM_THREADS=str(PLANNER_THREADS),OMP_NUM_THREADS=str(PLANNER_THREADS),PYTHONDONTWRITEBYTECODE="1")
    subprocess.run(command,cwd=RUN_DIR,env=child_env,check=True)
else: print("학습 차단 상태다.")''')
    b.sub(f'{n}.3','전체 규모·학습 seed·track 계획','PLANNED_NOT_RUN은 실행 증거가 아니다. 자동 병렬 실행을 하지 않으며 준비/학습은 선택한 조건 하나씩 진행한다.',
'''CAMPAIGN=build_campaign(cases=[CASE],seeds=TRAINING_SEEDS,tracks=["density_matched","fixed_world"])
print("planned runs:",len(CAMPAIGN),"maximum parallel launches: 1")
table(CAMPAIGN,limit=12)''')


def evaluation(b,n):
    b.section(n,'고정 정책 평가와 짝 비교','04의 공통 조건·seed 비교와 05의 메커니즘 진단을 분리한다. 기본은 평가를 실행하지 않는다.')
    b.sub(f'{n}.1','평가 입력·checkpoint 계약','04의 archive 모델을 사용하더라도 local/aux/window/hidden 계약이 다르면 자동 호환으로 간주하지 않는다. N 전이는 가능하되 source checkpoint seed를 기록한다.',
'''FROZEN_CHECKPOINT=None  # 사용자가 보관된 불변 checkpoint의 절대 경로를 지정한다
EVALUATION_ROLE="validation"  # validation | test_id | test_family | test_industrial_sim
EVAL_SEED_BASE=20000
REPEATS_PER_MAP=20
print("paired key: map_id + map_sha256 + selection/spawn seed + N + track")
print("training seeds:",TRAINING_SEEDS,"evaluation seeds:",EVAL_SEED_BASE,"onward")''')
    b.sub(f'{n}.2','명시적 frozen-policy 평가','실행하면 준비 폴더 아래 새로운 evaluation UUID 폴더에 CPU 평가와 per-map JSONL을 저장한다. 기존 04 benchmark 캐시나 checkpoint를 쓰지 않는다.',
'''if RUN_EVALUATION:
    if RUN_DIR is None or FROZEN_CHECKPOINT is None: raise RuntimeError("준비 폴더와 checkpoint가 필요하다.")
    from sim2d.external_training import evaluate_prepared_run
    from sim2d.scale_suite import heldout_records
    eval_maps=None if EVALUATION_ROLE=="validation" else heldout_records(MAP_ROOT,NUM_AGENTS,TRACK,EVALUATION_ROLE)
    EVALUATION_DIR=evaluate_prepared_run(RUN_DIR,FROZEN_CHECKPOINT,seed_base=EVAL_SEED_BASE,
                                        repeats=REPEATS_PER_MAP,limit_gib=MEMORY_LIMIT_GIB,evaluation_maps=eval_maps)
    print(EVALUATION_DIR)
else: print("RUN_EVALUATION=False: episode를 실행하지 않는다.")''')
    b.sub(f'{n}.3','실제 episode 결과와 실패/censor 구분','완료된 실제 데이터가 있을 때만 읽는다. 미실행 조건의 값을 0으로 채우지 않는다.',
'''EPISODE_FILE=None  # 예: EVALUATION_DIR/"episodes.jsonl"
episodes=[]
if EPISODE_FILE is not None and Path(EPISODE_FILE).is_file():
    entries=[json.loads(line) for line in Path(EPISODE_FILE).read_text(encoding="utf-8").splitlines()]
    episodes=[row for row in entries if row.get("event")=="end"]
table(episodes,["map_id","coverage","steps","terminated","truncated","task_completion_fraction"])
if not episodes: print("성공률·완료시간·성능 향상을 추정하지 않는다.")''')
    b.sub(f'{n}.4','OOD와 통계적 독립 단위','building group과 학습 seed를 독립 단위로 구별한다. 평가 seed bootstrap만으로 학습 seed 불확실성을 대신하지 않는다. test-ID/family/Arena는 tuning용 validation과 합치지 않는다.',
'''table([dict(track="ID validation",source="same synthetic families, unseen buildings",use="tuning"),
       dict(track="test-ID",source="seed 31000",use="held-out"),
       dict(track="family holdout",source="campus 41000",use="held-out style; same generator lineage"),
       dict(track="industrial OOD",source="Arena NUS coarse",use="held-out simulator; not real RF/field evidence")])''')


def build06():
    b=Book('06','06. 4–128대 대규모 외부 맵·IPPO 실험 준비')
    common(b,'shared_ideal')
    b.section(7,'PPO·보상·학습량','01의 하이퍼파라미터 확인을 agent-decision 기준으로 확장한다.')
    b.sub('7.1','확정 설정과 policy 입력','소스 알고리즘은 기존 IPPO다. 새 맵 성능이나 수렴을 검증한 것은 아니다.',
'''table([dict(parameter=k,value=v) for k,v in PPO_OPTIONS.items()],limit=60)''')
    b.sub('7.2','보상 크기와 팀 수','global frontier utility는 0이며 다른 보상은 기존 정의다. 팀 규모별 reward mass가 자동 불변이라고 가정하지 않는다. none/inv_n/inv_sqrt_n은 별도 통제 축으로 사전 고정한다.')
    b.sub('7.3','horizon과 이동 예산','1200 team decision은 pilot 상한이며 경험적 충분성을 보장하지 않는다. fixed_world에서 적은 로봇은 더 큰 면적/로봇 부담을 갖는다.',
'''print("episode distance cap per moving robot [m]:",PPO_OPTIONS["max_episode_steps"]*PPO_OPTIONS["travel_distance_m"])
print("selected team horizon:",PPO_OPTIONS["max_episode_steps"])''')
    preparation(b,8);launch(b,9)
    b.section(10,'학습 로그와 완료 상태','02·04처럼 실제 config와 metrics만 읽고, 미실행 계획을 학습 결과로 그리지 않는다.')
    b.sub('10.1','실행 대장 확인','준비 폴더 존재와 training lock, checkpoint 존재를 별도 상태로 본다.',
'''run_root=PROJECT_ROOT/"runs/external_maps"
run_rows=[]
if run_root.exists():
    for p in sorted(run_root.iterdir()):
        if (p/"external_run.json").is_file():
            m=json.loads((p/"external_run.json").read_text(encoding="utf-8"))
            run_rows.append(dict(run=p.name,variant=m.get("environment_variant"),started=(p/"TRAINING_STARTED.lock").exists(),
                                 checkpoint=(p/"checkpoints/best_masked_ippo_frontier.pth").is_file()))
table(run_rows)''')
    b.sub('10.2','실제 metrics 읽기','파일 경로를 지정하기 전에는 빈 결과다. 로그 producer와 source/map identity를 함께 확인한다.',
'''METRICS_PATH=None
metrics=read_metrics(METRICS_PATH)
print("actual metrics rows:",len(metrics))
table(metrics,limit=8)''')
    b.sub('10.3','학습·평가·PPO 진단 곡선','실제 파일이 있을 때만 그린다. loss/KL 그래프는 task 성능이나 일반화의 대체 증거가 아니다.',
'''if metrics:
    eval_rows=[r for r in metrics if r.get("mode")=="eval" and r.get("coverage")]
    if eval_rows:
        fig,ax=plt.subplots(figsize=(8,3)); ax.plot([int(r["update"]) for r in eval_rows],[float(r["coverage"]) for r in eval_rows])
        ax.set(xlabel="update",ylabel="validation coverage"); plt.show()
else: print("실제 학습 곡선이 없다.")''')
    evaluation(b,11)
    b.section(12,'시각화·전이·제출 근거','기하 그림과 실제 움직임 기록을 구별한다.')
    b.sub('12.1','정적 그림과 episode trace','지금 표시한 것은 map/배치/graph fixture다. 실제 trajectory·FPS·collision은 RUN_EVALUATION 또는 별도 승인된 episode 이후에만 보고한다.')
    b.sub('12.2','03의 Isaac 3D 연결 경계','2D 성능을 3D 물리 성능으로 보고하지 않는다. 원본 map의 USD·충돌체·동적 사람·실제 radio 대응은 별도 구현 및 검증이다.')
    b.sub('12.3','handoff와 미해결 항목','설계·source/group hash·실행 상태를 함께 보관한다. 참고 문서는 docs/documents/design/large_team_redesign_20261023.md다. 기존 01–05는 변경하지 않았다.')
    b.save('06_train_external_maps.ipynb')


def build07():
    b=Book('07','07. 4–128대 성분 통신·작업 배정·장애 비교 준비')
    common(b,'component_range')
    b.section(7,'성분별 belief와 정보 경계','05의 성분별 지도·중계 상태·oracle를 독립적으로 확인한다.')
    b.sub('7.1','union/largest/best 정의','union은 shutdown을 제외한 belief 합집합, largest는 live node 수가 가장 많은 성분, best는 가장 넓은 정보를 가진 성분이다. 어느 것도 base station delivery가 아니다.')
    b.sub('7.2','정책·observer·중계 정보','정책 관측과 planning은 성분별 belief/KNN이다. source GT·evaluation mask·전체 작업 좌표는 observer 설정이다. multi-hop 성분 union은 즉시 공유되는 이상화다.')
    b.sub('7.3','단절·재접속·미전달 정보','서로 단절된 성분의 새 belief/완료 상태는 넘어가지 않는다. 재접속 때 합친다. ACTUATOR_FAILED는 센싱·저장·radio를 유지하므로 SHUTDOWN 대조가 radio-only 효과는 아니다.')
    b.section(8,'통신 조건과 matched case','거리·LOS·이상적 연결을 별도 조작으로 둔다. packet/byte/ACK/latency는 아직 없다.')
    b.sub('8.1','비교 CASE 목록','성분 통신 학습과 작업 평가를 같은 순위로 합치지 않는다.',
'''table([dict(case=k,variant=v["env_variant"],radio_m=v["comm_range_m"],
            learning_supported=v["env_variant"]!="task_assignment") for k,v in CASES.items()])''')
    b.sub('8.2','range·LOS 민감도 계획','기본 20m는 프로젝트 pilot 값이다. 10/20/40m 비교를 하려면 각 조건을 새 identity로 준비하고 같은 building·spawn seed·checkpoint를 짝짓는다.',
'''table([dict(radio_m=r,cells=r/RESOLUTION,model="binary distance; optional LOS") for r in (10.,20.,40.)])''')
    b.sub('8.3','정보-only oracle와 이동 랑데부 구분','sync_period=0, sync_split=False, allow_oracle_baseline=False가 기본이다. 과거 no-movement oracle 이득을 실제 통신/이동 이득으로 옮기지 않는다.')
    b.section(9,'작업 배치·배정·완료 목표','05의 task95 관찰을 별도 task endpoint로 명시한다. 고정 배정 variant는 평가용이다.')
    b.sub('9.1','팀 크기에 따른 task workload','기본 4 tasks/robot은 pilot 작업 밀도다. 작은 N의 ceil rounding과 실제 요구 완료율을 함께 기록한다.',
'''task_rows=[]
for n in TEAM_SIZES:
    count=4*n; required=math.ceil(.95*count)
    task_rows.append(dict(agents=n,tasks=count,target=.95,required=required,realized_target=required/count))
table(task_rows)''')
    b.sub('9.2','task seed·시작 제외·도달 mask','현재 선택 맵에서 정적 작업 fixture를 만든다. 이 좌표 목록은 정책 입력으로 주지 않는다.',
'''from sim2d.tasks import place_tasks_in_mask
from sim2d.maps import connected_components
labels,_=connected_components(loaded.gt_map)
task_mask=loaded.evaluation_mask & (labels==loaded.metadata["spawn_component"])
task_points=place_tasks_in_mask(task_mask,4*NUM_AGENTS,STATIC_SEED,positions,task_seed=23)
fig,ax=plt.subplots(figsize=(11,7)); ax.imshow(loaded.gt_map==0,cmap="gray")
ax.scatter(task_points[:,0],task_points[:,1],s=5,c="tab:red",marker="x",label="observer task fixture")
ax.scatter(positions[:,0],positions[:,1],s=14,c="cyan",label="starts")
ax.legend(); ax.set_title("STATIC task layout; not executed"); plt.show()''')
    b.sub('9.3','배정 OFF/ON 짝 대조','task_unassigned와 task_assignment는 같은 job·spawn·radio를 쓰고 assignment_enabled만 바꾼다. 할당은 성분 안 알려진 미완료 작업의 greedy 거리 + path repair다. CVRP·CBBA·commit protocol 재현이 아니다.',
'''task_pair=[training_options(NUM_AGENTS,c,seed=TRAINING_SEED,agent_budget=AGENT_DECISION_BUDGET)
           for c in ("task_unassigned","task_assignment")]
table([dict(case=c["run_name"],task_config=json.loads(c["task_json"])) for c in task_pair])''')
    b.sub('9.4','coverage 종료와 task95 종료','기존 default는 coverage다. 새 task 트랙은 termination_objective=tasks와 ceil(0.95×tasks)를 명시해 coverage 95%에서 조기 종료하지 않는다. horizon/fleet-lost 실패를 포함하고 기존 reward는 진단용으로만 남긴다.')
    b.section(10,'장애 주입과 인과 해석','고장 대상·시점·지도·seed를 맞추며 센싱/저장/radio 변화가 함께 있음을 기록한다.')
    b.sub('10.1','장애 없음·정지·구동 고장','아래 설정을 켜는 것은 학습 실행이 아니다. matched pair에서 같은 대상 인덱스를 사용한다.',
'''FAULT_MODE="none"  # none | shutdown | actuator_failed
FAULT_STEP=40
FAILED_COUNT=max(1,NUM_AGENTS//4)
fault_schedule=[[FAULT_STEP,i,FAULT_MODE] for i in range(FAILED_COUNT)] if FAULT_MODE!="none" else []
if fault_schedule:
    PPO_OPTIONS["fault_json"]=json.dumps({"enabled":True,"schedule":fault_schedule,"shutdown_rate":0.,"actuator_rate":0.})
print("planned fault targets:",list(range(FAILED_COUNT)),"schedule count:",len(fault_schedule))''')
    b.sub('10.2','노출량·연결성·미전달 지식','장애 robot count만으로 중계 기여를 설명하지 않는다. 고장 시점의 component·unique belief·전달 여부·추가 이동을 기전 지표로 수집할 계획이다. 현재 값은 미측정이다.')
    b.sub('10.3','radio-only 개입의 한계','현 API는 sensing/storage/radio의 독립 ON/OFF를 제공하지 않는다. 미구현 상태를 설정값처럼 꾸미지 않는다. 진짜 radio-only 대조는 후속 구현이다.')
    b.section(11,'component PPO와 task 평가 계약','정책이 고른 action과 실제 실행 action을 같은 것으로 취급할 조건을 분명히 한다.')
    b.sub('11.1','component 학습','고정 goal override가 없는 component는 IPPO 경로를 사용한다. global-union frontier utility 계수는 명시적으로 0이다. 나머지 shared reward를 local reward라고 부르지 않는다.')
    b.sub('11.2','task 고정 정책 평가','고정 배정이 policy goal을 바꾸므로 task variant는 PPO launch 전에 거부한다. task 완료를 직접 학습하려면 observation/action/reward/termination의 새 계약이 필요하다.')
    b.sub('11.3','관측·모델 전이','다른 N으로 전이해도 local window/KNN/aux/hidden contract를 유지한다. 학습 seed 하나의 여러 episode는 독립된 여러 학습 결과가 아니다.')
    preparation(b,12);launch(b,13);evaluation(b,14)
    b.section(15,'짝 비교·메커니즘·시각화 결과','새 실험 결과가 생긴 뒤에만 04·05 방식의 집계를 수행한다.')
    b.sub('15.1','완료시간과 미완료율','task endpoint는 task95, exploration endpoint는 coverage95로 분리한다. 실패 episode를 버리고 성공한 것만 평균하지 않는다. map/building과 training seed를 유지한다.')
    b.sub('15.2','중복 배정·stale knowledge·비용','wasted_assignments/decisions와 cross_component_same_task를 task 완료시간과 함께 읽는다. queue·bytes·latency를 측정하지 않았다면 실제 네트워크 효율이라고 부르지 않는다.')
    b.sub('15.3','그림과 원본 근거','정적 map/graph/task fixture와 실제 episode trace를 다른 표제로 보관한다. 단일 장면 GIF·과거 oracle 결과를 새 대형 맵의 일반화 증거로 옮기지 않는다. source와 설정은 docs/documents/design/large_team_redesign_20261023.md에 기록한다.')
    b.save('07_component_task_environments.ipynb')


if __name__=='__main__':
    build06();build07()
