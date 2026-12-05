"""S3 대표 에피소드의 마이크로스텝 재생 기록을 만든다(04 노트북 12.1~12.2절용).

평가 설정은 사전등록(``docs/research/proposal/20261202_s3_prereg.json``)의 동결된 평가 조건을 그대로 쓴다. 대표 에피소드는
결과를 보지 않고 정한 규칙(평가 지도 목록의 첫 지도, 에피소드 시드 0, 정책 R1)으로 고른다. 보류 집합 ``test_*``는 거부하고,
``val_v2``는 G3 판정 보고서가 있을 때만 실행한다(사전등록 1.4절: 평가 완료 전에는 ``val_v2`` 결과를 보지 않는다).

산출: ``<MA_SLAM_GEN3_OUT 또는 outputs/gen3>/<out>/manifest.json``(``s3_demo_manifest_v1``)과 ``playback/<조건>__<팔>.{json,npz}``.

사용:
    python scripts/gen3/make_s3_replay.py --out simulate_s3_eval_20261205
    python scripts/gen3/make_s3_replay.py --out simulate_s3_eval_20261205 --only rate1e4__H,rate1e4__CUR
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

#: 프로필 -> (평가 조건 접미사, 표시 이름, 재생할 팔)
PROFILES: Dict[str, Any] = {
    "rate1e4": ("r4", "용량 제한 사다리 (rate1e4)", ["CUR", "TCP", "H", "DDS", "E2E", "RP", "RS", "HB", "HR", "HD"]),
    "sub_ghz_lowrate": ("sg", "용량 제한 현실 프로필 (sub_ghz_lowrate)", ["CUR", "TCP", "H"]),
    "loss30": ("l30", "손실 사다리 (loss30)", ["CUR", "E2E", "H"]),
    "wifi5_office": ("w5", "보통 Wi-Fi 프로필 (wifi5_office)", ["CUR", "H"]),
}
ARM_LABELS = {"H": "H(H10)", "CUR": "CUR(현행)", "TCP": "TCP(TCP08)", "DDS": "DDS(DDS00)", "E2E": "E2E(E2E01)",
              "RP": "RP(이웃 중계+우선)", "RS": "RS(이웃 중계+영역 요약)", "HB": "HB(설계 A 끔)",
              "HR": "HR(중계 고정)", "HD": "HD(직접 고정)"}
MODEL_NAME = "R1"
N_ROBOTS = 16
MAX_DECISIONS = 1200
SEED = 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True, help="outputs/gen3 아래 폴더 이름(예: simulate_s3_eval_20261205)")
    ap.add_argument("--only", default="", help="재생할 키만(쉼표 구분, 예: rate1e4__H,loss30__E2E)")
    ap.add_argument("--map-id", default=None, help="기본: 평가 계획의 첫 지도")
    a = ap.parse_args(argv)

    from sim2d_gen3.nbtools import common as nbc, simulate as nbs, studies as nbst

    prereg = nbst.load_s3_prereg(ROOT)
    if not prereg:
        print("사전등록 파일이 없다.")
        return 2
    plan = prereg["phase2_freeze"]["plans"]["eval"]
    split = str(plan["split"])
    if split.startswith("test"):
        print(f"거부: 보류 집합 {split}은 재생하지 않는다.")
        return 3
    if split.startswith("val") and nbst.find_s3_eval_decision(ROOT).get("decision") is None:
        print("거부: G3 판정 보고서가 없다. 평가가 끝나고 판정을 만든 뒤에 val_v2를 재생한다(사전등록 1.4절).")
        return 3
    map_id = a.map_id or plan["maps"][0]
    custom = plan["custom_conditions"]
    out_dir = nbc.output_dir(a.out, root=ROOT)
    pb_dir = out_dir / "playback"
    model = nbs.resolve_model(MODEL_NAME, [], out_dir)

    only = {s.strip() for s in a.only.split(",") if s.strip()}
    entries: List[Dict[str, Any]] = []
    conditions: List[Dict[str, Any]] = []
    done: List[str] = []
    for profile, (suffix, plabel, arms) in PROFILES.items():
        conditions.append({"profile": profile, "profile_label": plabel, "arms": arms})
        for arm in arms:
            stem = f"{profile}__{arm}"
            name = f"s3e_{arm}_{suffix}"
            if name not in custom:
                print(f"건너뜀: 평가 조건 {name}이 사전등록에 없다.")
                continue
            if custom[name]["profile"] != profile:
                raise SystemExit(f"{name}의 프로필 {custom[name]['profile']}이 {profile}과 다르다.")
            entries.append({"profile": profile, "profile_label": plabel, "arm": arm, "arm_label": ARM_LABELS[arm],
                            "display_label": f"{ARM_LABELS[arm]} [{profile}]", "file_stem": stem, "condition": name})
            if only and stem not in only:
                continue
            episode = nbs.episode_config(map_id=map_id, split=split, seed=SEED, n_robots=N_ROBOTS, condition=name,
                                         max_decisions=MAX_DECISIONS, custom_conditions={name: custom[name]},
                                         frame_every=1)
            if nbs.load_record(pb_dir / stem) is not None:
                print(f"[{stem}] 이미 있음(다시 만들지 않는다).")
                done.append(stem)
                continue
            report = nbs.playback_preflight(ROOT, pb_dir, episode)
            t0 = time.time()
            rec = nbs.run_playback(ROOT, model, episode, preflight_report=report)
            nbs.save_record(pb_dir / stem, rec)
            res = rec["meta"]["result"]
            print(f"[{stem}] d95={res.get('d95')} censored={res.get('censored')} {time.time() - t0:.0f}s", flush=True)
            done.append(stem)

    manifest = {
        "format": "s3_demo_manifest_v1", "split": split, "map_id": map_id, "seed": SEED, "n_robots": N_ROBOTS,
        "max_decisions": MAX_DECISIONS, "frame_every": 1, "policy": model["policy"], "rules": model["rules"],
        "arm_source_sha256": (prereg.get("phase2_freeze") or {}).get("arm_source_sha256"),
        "selection_rule": "평가 계획의 첫 지도, 에피소드 시드 0, 정책 R1(결과를 보기 전에 정한 규칙)",
        "conditions": conditions,
        "entries": [e for e in entries if (pb_dir / (e["file_stem"] + ".json")).is_file()],
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"manifest: {out_dir / 'manifest.json'} (entries {len(manifest['entries'])}, this run {len(done)})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
