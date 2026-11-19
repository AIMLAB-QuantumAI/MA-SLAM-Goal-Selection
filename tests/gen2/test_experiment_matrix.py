"""sim2d_gen2.experiment.matrix, describe, cli."""
import json
from pathlib import Path

import pytest

from sim2d_gen2.experiment import (ArmMatrix, ExperimentSpec, apply_preset, build_matrix, describe, describe_matrix,
                                   get_preset, list_presets, stage1_matrix)
from sim2d_gen2.experiment import cli

ROOT = Path(__file__).resolve().parents[2]


def B0():
    return get_preset("b0_nominal")


def test_one_at_a_time_counts_and_dedup():
    m = build_matrix(B0(), {"method.preset": ["m2a_guidance_channels", "m3_privileged_critic"],
                            "team.n_robots": [8, 16, 32]})
    # 기준 1 + 프리셋 2 + 팀 크기 2(16은 기준과 같아 제외)
    assert len(m) == 5
    assert m.labels[0] == "base"
    assert [d[0] for d in m.dropped_duplicates] == ["n_robots=16"]
    assert len(set(m.sha_list())) == len(m)
    # 프리셋 적용은 기준의 다른 설정(팀 크기)을 유지한다
    m32 = build_matrix(B0().with_(**{"team.n_robots": 32}), {"method.preset": ["m3_privileged_critic"]})
    assert m32.specs[1].team.n_robots == 32 and m32.specs[1].method.critic == "privileged_critic"


def test_full_factorial_counts():
    m = build_matrix(B0(), {"method.preset": ["b0_nominal", "m2a_guidance_channels", "m3_privileged_critic"],
                            "team.n_robots": [8, 16, 32]}, mode="full_factorial")
    assert len(m) == 9 and not m.dropped_duplicates
    assert len(set(m.sha_list())) == 9
    tp = build_matrix(B0(), {"link.train_profiles": [["wifi5_office"], ["wifi5_office", "wifi24_office"]],
                             "team.n_robots": [16]}, mode="full_factorial")
    assert len(tp) == 2 and len(tp.dropped_duplicates) == 0
    dup = build_matrix(B0(), {"team.n_robots": [16, 16]}, mode="full_factorial")
    assert len(dup) == 1 and len(dup.dropped_duplicates) == 1


def test_explicit_mode_and_labels():
    m = build_matrix(B0(), [{"method.preset": "b0_nominal", "_label": "B0"},
                            {"method.preset": "b0_nominal", "_label": "B0-again"},
                            {"method.preset": "r1_local_window", "_label": "R1"},
                            {"team.n_robots": 8}], mode="explicit")
    assert m.labels == ["B0", "R1", "n_robots=8"]
    assert m.dropped_duplicates == [("B0-again", "B0")]
    with pytest.raises(TypeError):
        build_matrix(B0(), {"team.n_robots": [8]}, mode="explicit")
    with pytest.raises(ValueError):
        build_matrix(B0(), {"team.n_robots": [8]}, mode="nope")
    with pytest.raises(TypeError):
        build_matrix(B0(), {"team.n_robots": 8})


def test_apply_preset_keeps_base_evaluation_settings():
    base = B0().with_(**{"eval.horizon": 900, "course.max_maps": 10})
    s = apply_preset(base, "m7a_degradation_training")
    assert s.eval.horizon == 900 and s.course.max_maps == 10
    assert s.method.training_distribution == ("link_randomizer", "message_dropout")
    assert s.link.train_randomize_spread == 0.2 and s.preset_name == "m7a_degradation_training"


def test_matrix_validate_and_f8_through_factors():
    m = build_matrix(B0(), {"method.preset": ["m7a_degradation_training"]})
    assert "F8" in m.validate().ids("error")
    m = build_matrix(B0(), {"method.preset": ["m7a_degradation_training", "b0_degradation_matched"]})
    assert m.validate().ok


def test_save_load_round_trip(tmp_path):
    m = stage1_matrix()
    path = m.save(tmp_path / "out")
    assert path == tmp_path / "out" / "matrix.json"
    files = sorted(p.name for p in (tmp_path / "out" / "arms").iterdir())
    assert len(files) == len(m)
    back = ArmMatrix.load(tmp_path / "out")
    assert back.labels == m.labels and back.sha_list() == m.sha_list()
    one = ExperimentSpec.load(tmp_path / "out" / "arms" / files[0])
    assert one.spec_sha256() in m.sha_list()
    # 해시를 바꾼 저장본은 거부
    data = json.loads(path.read_text(encoding="utf-8"))
    data["arms"][0]["spec"]["team"]["n_robots"] = 3
    with pytest.raises(ValueError):
        ArmMatrix.from_dict(data)


def test_tables_and_descriptions():
    m = build_matrix(B0(), {"method.preset": ["m2a_guidance_channels"], "team.n_robots": [32]})
    t = m.to_table(as_pandas=False)
    assert "m2a_guidance_channels" in t and "spec_sha256" in t
    d = describe_matrix(m)
    assert "team.n_robots" in d and "method.observation" in d
    assert "eval.horizon" not in d                              # 같은 것은 표에 넣지 않는다
    assert "team.n_robots" not in m.common() and "eval.horizon" in m.common()
    text = describe(get_preset("m2a_guidance_channels"))
    for word in ("로봇", "16대", "코스", "학습 링크", "평가 링크", "방법", "정보 등급", "공정성 점검"):
        assert word in text
    assert describe(B0(), markdown=True).startswith("| 항목 | 내용 |")
    assert len(list_presets()) >= 20


# ---------------------------------------------------------------------------------------------- CLI
def test_cli_commands(tmp_path, capsys):
    assert cli.main(["list-presets"]) == 0
    assert "b0_nominal" in capsys.readouterr().out
    assert cli.main(["show", "b0_nominal", "--set", "team.n_robots=32"]) == 0
    assert "32대" in capsys.readouterr().out
    assert cli.main(["show", "b0_nominal", "--json", "--set", "link.train_profiles=[\"wifi5_office\"]"]) == 0
    assert json.loads(capsys.readouterr().out)["link"]["train_profiles"] == ["wifi5_office"]
    spec_path = B0().save(tmp_path / "spec.json")
    assert cli.main(["validate", str(spec_path)]) == 0
    bad = B0().with_(**{"course.eval_sets": ["test_id"]}).save(tmp_path / "bad.json")
    assert cli.main(["validate", str(bad)]) == 1
    capsys.readouterr()
    factors = tmp_path / "factors.json"
    factors.write_text(json.dumps({"method.preset": ["m7a_degradation_training", "b0_degradation_matched"]}),
                       encoding="utf-8")
    out = tmp_path / "matrix_out"
    assert cli.main(["matrix", str(factors), "--out", str(out)]) == 0
    assert (out / "matrix.json").is_file()
    assert cli.main(["validate", str(out / "matrix.json")]) == 0
    assert cli.main(["check-registry"]) == 0
    assert "planned" in capsys.readouterr().out
    with pytest.raises(SystemExit):
        cli.main(["matrix", str(factors)])                       # --out 필수
