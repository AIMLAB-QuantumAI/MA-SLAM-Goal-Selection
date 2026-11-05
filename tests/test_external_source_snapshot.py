"""Source snapshot contracts; these fixtures never construct a map or start training."""
import json
from pathlib import Path

import pytest

from sim2d.external_maps import sha256
from sim2d.external_training import (
    _collect_source_paths,
    _validate_source_snapshot,
    launch_prepared_run,
    prepare_run,
)


def _write(root, relative, content="fixture\n"):
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def test_prepared_manifest_recurses_project_modules_and_schemas_deterministically(tmp_path, monkeypatch):
    included = [
        "train.py",
        "sim2d/core.py",
        "sim2d/network_emulation/trace.py",
        "sim2d/network_emulation/schema/network_profile.v1.schema.json",
        "planners/search/planner.py",
        "scripts/train_external_maps.py",
    ]
    for relative in included:
        _write(tmp_path, relative)
    for relative in [
        "sim2d/network_emulation/__pycache__/trace.py",
        "sim2d/network_emulation/.cache/generated.py",
        "sim2d/outputs/generated.py",
        "environment/sim2d/vendor.py",
        "sim2d/network_emulation/trace.pyc",
        "sim2d/network_emulation/schema/ignored.json",
    ]:
        _write(tmp_path, relative)

    paths = _collect_source_paths(tmp_path)

    assert paths == sorted(included)
    assert len(paths) == len(set(paths))
    assert _collect_source_paths(tmp_path) == paths

    import train
    import sim2d.external_training as external_training
    monkeypatch.setattr(external_training, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(external_training, "preflight", lambda *_args, **_kwargs:
                        (train.PPOConfig(), {"train": [], "validation": []}, None))
    run_dir = prepare_run({}, {}, output_root=tmp_path / "prepared_runs")
    identity = json.loads((run_dir / "external_run.json").read_text(encoding="utf-8"))
    assert list(identity["sources"]) == sorted(included)


def test_validation_checks_only_paths_recorded_in_legacy_manifest(tmp_path):
    recorded_path = _write(tmp_path, "train.py")
    newly_added_nested_path = _write(tmp_path, "sim2d/network_emulation/new_module.py")
    recorded = {"train.py": sha256(recorded_path)}
    newly_added_nested_path.write_text("changed after the old run was prepared\n", encoding="utf-8")

    _validate_source_snapshot(tmp_path, recorded)

    recorded_path.write_text("changed recorded root source\n", encoding="utf-8")
    with pytest.raises(ValueError, match="train.py: source changed after preparation"):
        _validate_source_snapshot(tmp_path, recorded)


def test_launch_rejects_mutated_nested_source_before_trainer_or_output(tmp_path, monkeypatch):
    import train
    import sim2d.external_training as external_training

    project_root = tmp_path / "project"
    source = _write(project_root, "sim2d/network_emulation/trace.py", "before\n")
    manifest = _write(tmp_path, "prepared/map_manifest.json", "{}\n")
    config = _write(tmp_path, "prepared/training_config.json", "{}\n")
    run_dir = manifest.parent
    identity = {
        "python": external_training.platform.python_version(),
        "packages": {"fixture-package": "fixture-version"},
        "map_manifest_sha256": sha256(manifest),
        "config_sha256": sha256(config),
        "sources": {"sim2d/network_emulation/trace.py": sha256(source)},
    }
    (run_dir / "external_run.json").write_text(json.dumps(identity), encoding="utf-8")
    monkeypatch.setattr(external_training, "PROJECT_ROOT", project_root)
    monkeypatch.setattr(external_training, "version", lambda _package: "fixture-version")
    source.write_text("after\n", encoding="utf-8")
    trainer_calls = []
    monkeypatch.setattr(train, "train", lambda _config: trainer_calls.append(True))

    with pytest.raises(ValueError, match="sim2d/network_emulation/trace.py: source changed after preparation"):
        launch_prepared_run(run_dir)

    assert trainer_calls == []
    assert not (run_dir / "TRAINING_STARTED.lock").exists()
    assert not (run_dir / "checkpoints").exists()
