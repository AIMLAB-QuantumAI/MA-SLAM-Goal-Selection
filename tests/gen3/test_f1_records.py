"""F1 기록·통계 시험: 결과 행과 지표 요약의 링크 조건 기록(X309), 지도 통계의 NPZ 재계산(X313)."""
import importlib.util
import json
import re
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from sim2d_gen3 import map_suite
from sim2d_gen3 import metrics as M
from sim2d_gen3.link_profiles import get_profile, profile_hash, randomize
from sim2d_gen3.transport import ProtocolConfig

ROOT = Path(__file__).resolve().parents[2]
BUNDLE = ROOT / "assets" / "map" / "scale_suite_v2_20261118"


def _harness():
    spec = importlib.util.spec_from_file_location("eval_suite_f1", ROOT / "scripts" / "gen3" / "eval_suite.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ------------------------------------------------------------------------------------------- X309
def test_link_record_carries_every_required_field():
    rec = M.link_record(get_profile("loss30"), ProtocolConfig("e2e_message_arq", encoding="compact"), "I0")
    for key in M.LINK_RECORD_KEYS:
        assert key in rec
    assert rec["profile_name"] == "loss30" and rec["ladder"] == "loss30"
    assert rec["profile_hash"] == profile_hash(get_profile("loss30"))
    assert rec["measured"] is False
    assert rec["protocol"] == "e2e_message_arq" and rec["encoding"] == "compact" and rec["information_structure"] == "I0"
    assert rec["protocol_config"]["ack_timeout_s"] == ProtocolConfig("e2e_message_arq").ack_timeout_s
    assert rec["profile_params"]["fixed_frame_loss"] == 0.3
    json.dumps(rec, allow_nan=False)                                     # a JSON row can carry it as is
    r2 = M.link_record(randomize(get_profile("wifi5_office"), np.random.default_rng(0)), ProtocolConfig("unreliable"), "I0")
    assert r2["randomization_spread"] == 0.2 and r2["profile_hash"] != profile_hash(get_profile("wifi5_office"))


def _row(profile="wifi5_office", protocol="e2e_message_arq", seed=0, d95=10.0, with_record=True):
    row = {"map_id": "m0", "seed": seed, "training_seed": None, "d95": d95,
           "gen2": {"travel": {"distance_cells_total": 5.0, "distance_m_total": 2.0, "moves_total": 3},
                    "transport": {"app_bytes_generated": 10, "app_bytes_delivered": 8}, "mean_components": 1.0}}
    if with_record:
        row["link_record"] = M.link_record(get_profile(profile), ProtocolConfig(protocol), "I0")
    return row


def test_summaries_keep_the_condition_fields():
    rows = [_row(seed=s) for s in range(3)]
    for summary in (M.comm_summary(rows), M.travel_summary(rows)):
        lc = summary["link_conditions"]
        assert lc["mixed"] is False and lc["missing"] == 0 and lc["any_measured"] is False
        (cond,) = lc["conditions"]
        assert cond["rows"] == 3 and cond["profile_name"] == "wifi5_office"
        assert set(M.LINK_RECORD_KEYS) <= set(cond)
    mixed = rows + [_row(profile="loss30", seed=9), _row(seed=10, with_record=False)]
    lc = M.comm_summary(mixed)["link_conditions"]
    assert lc["mixed"] is True and lc["missing"] == 1 and len(lc["conditions"]) == 2
    out = M.paired_ratio_bootstrap([_row(seed=s, d95=8.0) for s in range(3)], rows, n_boot=20, seed=0)
    assert out["target_link_conditions"]["conditions"][0]["profile_hash"] == profile_hash(get_profile("wifi5_office"))
    assert out["baseline_link_conditions"]["mixed"] is False


def test_harness_rows_record_the_link_condition(tmp_path):
    h = _harness()
    assert h.RECORD_KEYS == ("link_record",) and "link_record" not in h.ROW_KEYS
    out = tmp_path / "rows.jsonl"
    args = h.make_parser().parse_args(["--split", "val_v2", "--policy", "r0_nearest", "--link-profile", "loss30",
                                       "--encoding", "compact", "--seeds", "20000", "--max-maps", "1", "--agents", "4",
                                       "--horizon", "2", "--out", str(out)])
    h.run(args)
    row = json.loads(out.read_text(encoding="utf-8").splitlines()[0])
    rec = row["link_record"]
    assert rec["profile_name"] == "loss30" and rec["profile_hash"] == profile_hash(get_profile("loss30"))
    assert rec["measured"] is False and rec["encoding"] == "compact" and rec["protocol"] == "e2e_message_arq"
    assert rec["information_structure"] == row["information_structure"] == "I0"
    assert M.travel_summary([row])["link_conditions"]["conditions"][0]["profile_name"] == "loss30"


# ------------------------------------------------------------------------------------------- X313 map statistics
def _readme_table():
    text = (BUNDLE / "README.md").read_text(encoding="utf-8")
    sets = {}
    for m in re.finditer(r"^\| (\w+) \| (\d+) \| ([0-9.]+) \[([0-9.]+), ([0-9.]+)\] \|", text, re.M):
        sets[m.group(1)] = (int(m.group(2)), float(m.group(3)), float(m.group(4)), float(m.group(5)))
    fams = {}
    for m in re.finditer(r"^\| (\w+)/(\w+) \| (\d+) \| ([0-9.]+) \|", text, re.M):
        fams[(m.group(1), m.group(2))] = (int(m.group(3)), float(m.group(4)))
    return sets, fams


def test_free_ratio_statistics_recomputed_from_every_npz():
    """Every NPZ of the bundle is read (read only, no episode). Free = gt_map == 0, ratio over the whole 160 x 240 grid.
    Compared with suite_stats.json exactly and with the README tables at their printed 3 decimals."""
    suite = map_suite.load_suite_catalog(BUNDLE)
    stats = json.loads((BUNDLE / "suite_stats.json").read_text(encoding="utf-8"))
    per_map = {r["id"]: r for r in stats["per_map"]}
    sets, fams = _readme_table()
    assert set(sets) == set(suite.sets)
    by_family = {}
    for name, ids in suite.sets.items():
        ratios = []
        for map_id in ids:
            rec = suite.records[map_id]
            with np.load(suite.root / rec["prepared_file"], allow_pickle=False) as z:
                gt = z["gt_map"]
            free = int(np.count_nonzero(gt == 0))
            ratio = free / gt.size
            assert per_map[map_id]["free_cells"] == free and per_map[map_id]["free_ratio"] == pytest.approx(ratio, abs=1e-12)
            ratios.append(ratio)
            by_family.setdefault((name, per_map[map_id]["family"]), []).append(ratio)
        a = np.asarray(ratios)
        st = stats["per_set"][name]["free_ratio"]
        assert st["n"] == a.size and st["mean"] == pytest.approx(a.mean(), abs=1e-12)
        assert st["min"] == pytest.approx(a.min(), abs=1e-12) and st["max"] == pytest.approx(a.max(), abs=1e-12)
        n, mean, lo, hi = sets[name]
        assert n == a.size
        assert (round(a.mean(), 3), round(a.min(), 3), round(a.max(), 3)) == (mean, lo, hi), name
    for key, (n, mean) in fams.items():
        vals = np.asarray(by_family[key])
        assert vals.size == n and round(vals.mean(), 3) == mean, key
