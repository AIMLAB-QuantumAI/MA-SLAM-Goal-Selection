"""sim2d_gen3.nbtools.catalog, common.table(nowrap_first), design.html_table(nowrap_first) 단위 시험."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from sim2d_gen3.nbtools import catalog as nbcat
from sim2d_gen3.nbtools import common as nbc
from sim2d_gen3.nbtools import design as nbd


def test_common_table_nowrap_first_opt_in_and_default():
    rows = [{"항목": "역할 슬롯", "값": "04 benchmark"}]
    default_md = nbc.table(rows)
    assert "white-space: nowrap" not in default_md
    assert "| 항목 | 값 |" in default_md
    nowrap_md = nbc.table(rows, nowrap_first=True)
    assert '<span style="white-space: nowrap;">항목</span>' in nowrap_md
    assert '<span style="white-space: nowrap;">역할 슬롯</span>' in nowrap_md
    assert '<span style="white-space: nowrap;">04 benchmark</span>' not in nowrap_md


def test_design_html_table_nowrap_first_opt_in_and_default():
    rows = [{"등급": "통과", "내용": "이상 없음"}]
    default_html = nbd.html_table(rows, "등급")
    assert "white-space:nowrap" not in default_html
    nowrap_html = nbd.html_table(rows, "등급", nowrap_first=True)
    assert "<th style='text-align:left;white-space:nowrap'>등급</th>" in nowrap_html
    assert "<td style='text-align:left;white-space:nowrap'>통과</td>" in nowrap_html
    assert "<td style='text-align:left'>이상 없음</td>" in nowrap_html


def test_catalog_figures_handle_empty_inputs_safely():
    empty_ev = nbcat.EvalSet(rows={}, sources={}, units=[], condition="nominal", split="val_v2")
    for fig in (
        nbcat.training_curves_figure([]),
        nbcat.selection_curve_figure([]),
        nbcat.model_card_figure("missing|best.pt", empty_ev, []),
        nbcat.forest_figure([]),
        nbcat.family_heat_figure(empty_ev, []),
        nbcat.coverage_overlay_figure(empty_ev, []),
        nbcat.selection_vs_heldout_figure([]),
        nbcat.collision_overlap_figure([]),
        nbcat.pareto_efficiency_figure([]),
        nbcat.ranking_dashboard_figure([]),
    ):
        assert fig is not None


def test_catalog_end_to_end_on_synthetic_run_and_eval(tmp_path):
    nbc.setup_korean_font(10)
    learn_root = tmp_path / "learn_demo"
    run_name = "20261130_000000_240x160_16agents_gen3_b0_nominal_deadbeef_s7"
    mdir = learn_root / "model" / run_name
    ldir = learn_root / "logs" / run_name
    (ldir / "select").mkdir(parents=True)
    mdir.mkdir(parents=True)
    (mdir / "best.pt").write_bytes(b"best-weights")
    (mdir / "last.pt").write_bytes(b"last-weights")
    (mdir / "spec.json").write_text(
        json.dumps({"method": {"name": "b0", "info_class": "self"}, "train": {"total_decisions": 1000},
                    "course": {"train_set": "train_v2", "select_set": "val_v2"}, "p_spec_sha256": "abc123456789"}),
        encoding="utf-8",
    )
    (ldir / "status.json").write_text(
        json.dumps({"state": "COMPLETED", "seed": 7, "update": 10, "total_updates": 10,
                    "started_at": "2026-11-30T00:00:00", "finished_at": "2026-11-30T00:10:00",
                    "best": {"update": 5, "score": {"rmst_d95": 80.0}}, "run_manifest_sha256": "0123456789abcdef"}),
        encoding="utf-8",
    )
    (ldir / "capacity.json").write_text(
        json.dumps({"device": "cuda", "trainable_params": 12345, "throughput_decisions_per_s": 50.0,
                    "budget": {"total_env_decisions": 1000}}),
        encoding="utf-8",
    )
    (ldir / "run_manifest.json").write_text("{}", encoding="utf-8")
    (ldir / "metrics.jsonl").write_text(
        "\n".join(json.dumps({"mode": "train", "update": u, "reward": float(u), "coverage": 0.5 + 0.04 * u,
                              "entropy": 1.0 - 0.05 * u, "collisions": 2.0, "approx_kl": 0.01,
                              "policy_loss": -0.01, "value_loss": 0.2}) for u in range(1, 11)) + "\n",
        encoding="utf-8",
    )
    (ldir / "select" / "upd_5.jsonl").write_text(
        json.dumps({"map_id": "m__sel0", "d95": 80.0, "censored": False}) + "\n",
        encoding="utf-8",
    )

    eval_dir = tmp_path / "bench_demo" / "results" / "units"
    eval_dir.mkdir(parents=True)

    def write_unit(stem, model, policy, d95_map):
        (eval_dir / f"{stem}.meta.json").write_text(
            json.dumps({"unit": {"model": model, "condition": "nominal"}, "seconds": 1.5}),
            encoding="utf-8",
        )
        rows = [
            {"split": "val_v2", "policy": policy, "map_id": mid, "map_family": fam,
             "d95": d95, "censored": False, "coverage": 0.96, "coverage_trace": [0.5, 0.8, 0.96],
             "collisions_per_decision": 0.1, "horizon": 1200, "gen2": {"overlap_ratio": 0.2}}
            for mid, fam, d95 in d95_map
        ]
        (eval_dir / f"{stem}.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")

    maps = [("m__sel0", "office", 75.0), ("m__f0", "factory", 60.0), ("m__o0", "office", 70.0)]
    write_unit("u_r1", "R1", "R1", maps)
    write_unit("u_best", "b0", f"gen2:{mdir / 'best.pt'}", [(m, f, d * 1.1) for m, f, d in maps])

    assert nbcat.find_learn_roots(tmp_path) == [learn_root]
    assert nbcat.find_eval_folders(tmp_path) == [tmp_path / "bench_demo"]
    runs = nbcat.scan_runs([learn_root])
    assert len(runs) == 1 and runs[0].seed == 7 and not runs[0].best_is_last
    ev = nbcat.load_eval([tmp_path / "bench_demo"], condition="nominal", split="val_v2")
    assert nbcat.analysis_maps(ev, runs) == ["m__f0", "m__o0"]
    assert nbcat.selection_map_ids(ev, runs) == ["m__sel0"]

    summ = nbcat.summary_rows(ev, runs, n_boot=50, seed=0)
    assert len(nbcat.catalog_rows(runs, ev)) == 1
    assert len(nbcat.checkpoint_rows(runs)) == 2
    assert len(nbcat.completeness_rows(runs, ev)) == 1
    assert len(nbcat.card_rows(runs[0])) >= 10
    assert len(nbcat.interval_rows(runs[0], bins=2)) == 2
    assert len(nbcat.summary_table_rows(summ)) == 2
    assert nbcat.descriptive_notes(summ)

    shown = []
    rel = "catalog_16/figures/test_forest.png"
    assert nbcat.show_figure(tmp_path, rel, lambda: nbcat.forest_figure(summ), save=False, display=shown.append) == "shown"
    assert not (tmp_path / rel).exists()
    state = nbcat.show_figure(tmp_path, rel, lambda: nbcat.forest_figure(summ), save=True, display=shown.append)
    assert (tmp_path / rel).is_file() and state
    assert nbcat.show_figure(tmp_path, rel, lambda: nbcat.forest_figure(summ), save=False, display=shown.append) == "read"
