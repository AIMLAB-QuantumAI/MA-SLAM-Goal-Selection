"""F2(2026-11-19) 감사 A9 후속: 실제 학습기 중단/재개와 M2c 단계 실행의 재개(CPU 스모크, 2~3 업데이트, 결과 해석 금지).

* 코어 학습기: 1 업데이트 뒤 멈추고 재개한 결과가 끊지 않고 3 업데이트 한 결과와 같은 가중치인지.
* manifest(X4a-04): 재개 사이에 평가 조건 정의가 바뀌면 기본 거부, ``allow_manifest_mismatch``면 통과하고 차이를 기록.
* M2c 단계 실행: E2를 멈춘 뒤 재개, E1 이름·없는 이름의 재개는 명확한 오류(bc_runner는 재개 미지원).
"""
from __future__ import annotations

import json

import pytest
import torch

from sim2d_gen2.experiment.levels import get_condition, register_condition
from sim2d_gen2.experiment.manifest import ManifestMismatchError
from sim2d_gen2.learn import state_io
from sim2d_gen2.learn.smoke import smoke_spec

torch.set_num_threads(1)


def _status(out):
    return json.loads((out["logs_dir"] / "status.json").read_text(encoding="utf-8"))


def test_core_trainer_stop_resume_matches_uninterrupted(tmp_path):
    from sim2d_gen2.learn.trainer import train_gen2
    spec = smoke_spec("b0_nominal", n_robots=2, updates=3)
    full = train_gen2(spec, out_root=str(tmp_path), run_name="full", console=False)
    part = train_gen2(spec, out_root=str(tmp_path), run_name="part", console=False, stop_after_updates=1)
    assert part["status"]["state"] == "STOPPED" and part["status"]["update"] == 1
    st = state_io.load(part["model_dir"] / "state.pt")
    assert st["run_manifest"]["manifest_sha256"] == part["status"]["run_manifest_sha256"]
    done = train_gen2(spec, out_root=str(tmp_path), run_name="part", console=False, resume=True)
    assert done["status"]["state"] == "COMPLETED" and done["status"]["update"] == 3
    a = state_io.load(full["status"]["last_checkpoint"])["model_state_dict"]
    b = state_io.load(done["status"]["last_checkpoint"])["model_state_dict"]
    for k in a:
        assert torch.equal(a[k], b[k]), k
    assert (part["logs_dir"] / "run_manifest.json").is_file()
    ck = state_io.load(done["status"]["last_checkpoint"])
    assert ck["run_manifest"]["manifest_sha256"] == done["status"]["run_manifest_sha256"]
    assert ck["budget_plan"]["ppo_updates"] == 3


def test_resume_rejects_changed_condition_unless_allowed(tmp_path):
    from sim2d_gen2.learn.trainer import train_gen2
    spec = smoke_spec("b0_nominal", n_robots=2, updates=2)
    train_gen2(spec, out_root=str(tmp_path), run_name="r", console=False, stop_after_updates=1)
    old = get_condition("nominal")
    register_condition("nominal", "wifi24_office", "unreliable", replace=True, deep=False)
    try:
        with pytest.raises(ManifestMismatchError, match="link.conditions.nominal"):
            train_gen2(spec, out_root=str(tmp_path), run_name="r", console=False, resume=True)
        out = train_gen2(spec, out_root=str(tmp_path), run_name="r", console=False, resume=True,
                         allow_manifest_mismatch=True)
    finally:
        register_condition("nominal", old.profile, old.protocol, old.encoding, old.info_structure, old.notes,
                           replace=True, deep=False)
    st = _status(out)
    assert st["state"] == "COMPLETED" and st["run_manifest_mismatch"] == ["link.conditions.nominal"]


def test_staged_m2c_resume_and_clear_errors(tmp_path):
    from sim2d_gen2.learn.run import run_stages
    spec = smoke_spec("m2c_bc_warmstart", n_robots=2, updates=2)
    with pytest.raises(ValueError, match="재개할 E2 상태가 없다"):
        run_stages(spec, out_root=str(tmp_path), run_name="never", resume=True, console=False)
    out = run_stages(spec, out_root=str(tmp_path), run_name="arm", console=False, stop_after_updates=1)
    assert out["status"]["state"] == "STOPPED"
    derived = json.loads((out["model_dir"] / "spec.json").read_text(encoding="utf-8"))
    e1_used = out["e1"]["status"]["env_decisions_bc"]
    assert derived["learn"]["prior_stage_decisions"] == e1_used == 8            # 스모크 BC: 1회 x 8결정
    with pytest.raises(ValueError, match="E1"):
        run_stages(spec, out_root=str(tmp_path), run_name="arm_e1", resume=True, console=False)
    done = run_stages(spec, out_root=str(tmp_path), run_name="arm", resume=True, console=False)
    assert done["status"]["state"] == "COMPLETED" and done["status"]["update"] == 2
    cap = json.loads((done["logs_dir"] / "capacity.json").read_text(encoding="utf-8"))
    assert cap["budget"]["bc_env_decisions"] == 8 and cap["budget"]["budget_kind"] == "bc_plus_ppo"
    assert cap["actor_params"] <= cap["trainable_params"] and cap["params_scope"] == "actor_plus_train_critic"
    rows = [json.loads(x) for x in (done["logs_dir"] / "metrics.jsonl").read_text(encoding="utf-8").splitlines()]
    train_rows = [r for r in rows if r["mode"] == "train"]
    assert train_rows[-1]["env_decisions_total"] == 8 + 2 * 8


def test_bc_runner_refuses_to_restart_an_existing_e1(tmp_path):
    from sim2d_gen2.learn.modules.bc_runner import run_bc
    spec = smoke_spec("m2c_bc_only", n_robots=2, updates=1)
    first = run_bc(spec, out_root=str(tmp_path), run_name="e1", console=False)
    assert first["status"]["state"] == "COMPLETED" and first["status"]["env_decisions_bc"] == 8
    with pytest.raises(FileExistsError, match="does not resume"):
        run_bc(spec, out_root=str(tmp_path), run_name="e1", console=False)
