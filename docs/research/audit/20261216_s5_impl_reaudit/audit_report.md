Verdict: FAIL. One MAJOR is open: the judge's verdict for a tuning stop is wrong or cannot be produced. New findings: MAJOR 1, MINOR 3, NOTE 9. First-audit findings: 20 CLOSED, 0 PARTIAL, 2 OPEN (both NOTE).

# S5 implementation re-audit (Gen.3.9)

- Date: 2026-12-16
- Repository: `projects/MA-SLAM-Goal-Selection`, branch `2d-simul-project`, HEAD `cd1813d706951ca8afb3328bb15f3d03ac95c554`.
- Baseline: the first audit `docs/research/audit/20261215_s5_impl_audit/audit_report.md` (against `f642a17`, FAIL with MAJOR 3, MINOR 11, NOTE 8). Chair interpretations: `0689cbf` (prereg change_log v0.2.2) and `a3d5b6c` (Gen.3.9).
- Rules commit: `dc7559a75dcef7e2e8c8439be66ac5f0262f7835`.

## How the audit was done

- The work was read-only. No simulation, benchmark, regression run or WSL access. Nothing under `~/maslam_out`, no S4 evaluation result and no sealed split (test_id, test_family, test_external, test_arena) was opened. The S4 tuning record was not opened directly: where its DC and SH status matters, the evidence is the passing test `tests/gen3/test_s5_judge.py:571-573`.
- Read in full:
  - `scripts/gen3/analysis/g5_decide.py` (1174 lines)
  - `scripts/gen3/benchmark_s5_queue.py` (1748 lines)
- Read in part, for the relevant lines:
  - `scripts/gen3/benchmark_s5_tune.py`, `scripts/gen3/regress_gen39.py` and `scripts/gen3/eval_suite.py`
  - `sim2d_gen3/share_baselines/iknap.py`
  - `scripts/gen3/analysis/g3_decide.py:525-561`
  - the S3 queue helpers
  - the prereg JSON and md
  - the tuning plan JSON
  - Gen.3.9
  - the tests listed below
- Commit messages and the Gen.3.9 notes were not taken as evidence of behaviour. Gen.3.9 is cited only where the finding itself was about a missing declaration (m9, m10, n6).
- Two read-only command runs:
  - `g5_decide.py freeze-check` at HEAD returned `ok: true`. The masked hash `35a28d3b…` equals the hash at the rules commit.
  - An in-memory probe of `judge_records` (scratch script outside the repository; see R-M1).
- `git diff --stat dc7559a cd1813d` over the rule documents shows:
  - The fidelity spec is unchanged.
  - The prereg md changes only in the section 12 record row and the section 14 v0.2.2 row.
  - The prereg JSON changes 9 lines, all in masked paths (`change_log`, `phase2_freeze.rules_commit`). The freeze-check result above confirms this.

### Tests run (CPU only; `PYTHONDONTWRITEBYTECODE=1`, `NUMBA_NUM_THREADS=1`, `OMP_NUM_THREADS=1`, `CUDA_VISIBLE_DEVICES=`)

| Files | Result |
|---|---|
| `tests/gen3/test_s5_judge.py`, `test_s5_tune.py`, `test_s5_queue.py`, `test_s5_regress.py` | 62 passed (122 s) |
| `tests/gen3/test_s5_kang.py`, `test_s5_iknap.py`, `test_s5_f1.py`, `test_s5_common_hooks.py` | 79 passed (27 s) |

## First-audit findings at cd1813d

| ID | Status | Evidence at cd1813d |
|---|---|---|
| M1 (C3 stall values missing for KF, KT, IK, IK-B) | CLOSED | <ul><li>The plan JSON carries `window` 3, `stall_floor_s` 10.0 and `stall_kappa` 2.0 in `fixed_options` (KF :104-108, KT :302-307 with `retry_s` 20, IK :483-487, IKB :683-687) and in the top-level `c3_stall` (:62-66).</li><li>`check_plan` refuses a plan without these values (`benchmark_s5_tune.py:273-280`).</li><li>The policy `.opt` values are tested for all 54 candidates, IK-B, P5 and H37 (`test_s5_tune.py:372-420`).</li><li>The tuning and evaluation conditions carry the values (`test_s5_queue.py:287-291, 362`).</li><li>This matches prereg JSON :219 and spec 2.2 C3.</li></ul> |
| M2 (futility normalisation) | CLOSED | <ul><li>Chair interpretation (1) in prereg JSON change_log v0.2.2 (:1335-1339) fixes the statistic as z = min(D95,1200) / the condition mean of 12 CUR min(D95,1200).</li><li>`_z` (`g5_decide.py:927-930`) uses `benchmark_s4_tune.z_values`, and both rules use it (:933-965).</li><li>A test with per-map CUR from 40 to 400 separates the two readings and checks the 1200 cap (`test_s5_judge.py:763-796`).</li><li>Residual: the frozen rule text still says "same-episode" (new NOTE N1).</li></ul> |
| M3 (default comparison set, first line, general statement) | CLOSED | <ul><li>`comparison_set` derives S and the excluded arms from `arms.DC/SH.include` and cross-checks the S4 record (`g5_decide.py:170-198`).</li><li>A caller-supplied S or excluded list that differs is FAIL-FREEZE (:537-542).</li><li>`general_statement_allowed` is false whenever an arm is excluded (:489).</li><li>The old test that fixed the wrong behaviour is replaced: `test_s5_judge.py:503-539` and :541-592 assert `ex[0]` with "DC SH 제외" and `general_statement_allowed is False`.</li></ul> |
| m1 (rules commit read from a masked field) | CLOSED | <ul><li>`RULES_COMMIT` is a constant (`g5_decide.py:50`).</li><li>The reference is always `loader(RULES_COMMIT)`. An injected reference is refused unless `allow_injected` (:1089-1124).</li><li>A differing `phase2_freeze.rules_commit.commit` is a problem (:1100-1102).</li><li>The CLI has no reference-file option (:1157-1158).</li></ul> |
| m2 (C3 statements not filtered) | CLOSED | <ul><li>`c3_statements` keeps only arms that are eligible (censoring at most 0.25 in both target F1 cells, per policy) and only when G5F passes (`g5_decide.py:446-462`).</li><li>Test: `test_s5_judge.py:595-624`.</li></ul> |
| m3 (empty-input validation) | CLOSED | <ul><li>A blocked gate without a code gets FAIL-DATA (`g5_decide.py:615-621`).</li><li>Policy sets are limited to (R1, R1+AB) or (R1+AB) (:74, :201-207, :544-547).</li><li>Futility inputs are checked for 84 keys and the included arms, giving FAIL-DATA, not a KeyError (:985-1018, :1028-1032).</li><li>Tests: `test_s5_judge.py:627-656, 799-841`.</li></ul> |
| m4 (F1 row checks) | CLOSED | <ul><li>A row's `fault_spec.s_f` and `s_f_table` must equal the frozen values (`g5_decide.py:329-339`).</li><li>Robot indices must be in [0, N) (:326).</li><li>The schedule must equal `f1.schedule_table.entries` (:340-346).</li><li>`carried` is kept in the judge row (:360-361).</li><li>Tests: `test_s5_judge.py:1347-1367`.</li></ul> |
| m5 (no run stage) | CLOSED | <ul><li>Runner: `cmd_run` (`benchmark_s5_queue.py:1584-1598`), `verify_queue` with the eval seed check by default (:1529-1546), `plan_shards` with the eval seed check (:1497-1498).</li><li>Child: `child_main` adds `--faults f1 --fault-s-f` only for F1 plans (:435-442, :1635-1641).</li><li>Judge: `judge` reads rows only after `queue_state.ended` (`g5_decide.py:881-899`), using `g3_decide.read_records`. That compares each shard's plan file with the frozen plan (`g3_decide.py:546`).</li><li>Evaluation-map check against S4: `g5_decide.py:772-778`. Sealed-name checks: :747-748, :840, :855.</li><li>Recompute of the evaluation plan hash before the run: `benchmark_s5_queue.py:954-958` (see NOTE N4 for the judge side).</li></ul> |
| m6 (regression 558 versus 600, prefix commit) | CLOSED | <ul><li>`compare_records` requires a full 40-character reference commit and a matching base-record commit (`regress_gen39.py:355-362`).</li><li>The two sides must state the same `shadow_base` (:344-350). `shadow_base` False is a problem unless `--allow-no-shadow-base`, and even then it can never PASS (:351-354, :459-461, :487).</li><li>Episode counts are 300 + 300 when shadow (:369-373).</li><li>The 600 decision is recorded in change_log v0.2.2 (3) and Gen.3.9:59.</li><li>Tests pass (`test_s5_regress.py`).</li></ul> |
| m7 (s_f rounding) | CLOSED | <ul><li>Half-up with `Fraction`: `_round_s_f` (`benchmark_s5_tune.py:586-590`), used for the pooled and per-condition values (:603, :610).</li><li>Chair interpretation (2) in change_log v0.2.2.</li><li>Test with values where the two conventions differ (22.5, 2.5, 16.5): `test_s5_tune.py:338-352`.</li></ul> |
| m8 (raw-row SHA-256 in pilot reports) | CLOSED | <ul><li>The (c) and (d) reports refuse a missing or malformed `rows_sha256` (`benchmark_s5_tune.py:619-623, 626-637, 649-664`).</li><li>The (a) and (b) reports carry it (`benchmark_s5_queue.py:1380-1387`).</li><li>Test: `test_s5_tune.py:456-479`.</li><li>Residual: see NOTE N9.</li></ul> |
| m9 (fault_schedule-only override) | CLOSED | Declared as an interpretation with its consequence (`Gen.3.9.md:57`). The first audit had already found that measured values are unaffected. |
| m10 (KT U_i wording) | CLOSED | Gen.3.9 now states the code's union over all `can_send_map` members (`Gen.3.9.md:55`). |
| m11 (weak tests) | CLOSED | <ul><li>Futility test with per-map CUR: `test_s5_judge.py:763-796`.</li><li>C3 value test: `test_s5_tune.py:372-420`.</li><li>KF and KT enter R through the real `stall` and `exhausted` settlement paths, without injecting events: `test_s5_kang.py:453-539`.</li></ul> |
| n1 (IK unit cap constant) | CLOSED | <ul><li>The option `ik_dp_max_units` (4096 or 1024, default 4096) exists: `iknap.py:32-37, 156, 196, 338`.</li><li>Test: `test_s5_iknap.py:625`.</li><li>Residual: the plan JSON and the `PLAN_SHA256` constant must still be rewritten (new NOTE N2).</li></ul> |
| n2 (KT `retry_s` fixed at 20) | CLOSED | Declared interpretation, no change needed. Plan JSON :302-307. |
| n3 (checkpoint union across conditions) | CLOSED | By design. The judge reads only its own `s_f + 10` (`g5_decide.py:349-352`). |
| n4 (`ik_lookahead` not fixed in the plan) | OPEN (NOTE) | <ul><li>Still absent from the plan JSON: the only `ik_*` keys are `ik_periods` and `ik_dp_max_units` (:57-61).</li><li>Still absent from `fixed_options` (:483-487).</li><li>The schema default is used (`iknap.py:32`).</li><li>Whether the frozen effective-settings expectation records it: unverified.</li></ul> |
| n5 (0-based s_f versus 1-based D95) | CLOSED | As specified, no change needed. |
| n6 (`test_benchmark_s4.py` changed) | CLOSED | The exception is declared at `Gen.3.9.md:60`. |
| n7 (no tolerance on futility boundaries) | CLOSED | `at_least` with `TOL` 1e-12 in both rules (`g5_decide.py:52, 944, 964`). Test: `test_s5_judge.py:844-889`. |
| n8 (masked hash covers only the JSON) | OPEN (NOTE, by design) | <ul><li>Unchanged; this is the prereg section 11 design.</li><li>For this re-audit, `git diff dc7559a cd1813d` shows the md changed only in the section 12 record row and the v0.2.2 row, and the fidelity spec did not change.</li></ul> |

## New findings

| ID | Severity | Finding (one line) |
|---|---|---|
| R-M1 | MAJOR | The judge's verdict for a tuning stop is wrong (FAIL-INFEAS) or cannot be produced (FAIL-FUTILE, futility FAIL-DATA, FAIL-REGRESS) |
| R-m1 | MINOR | No tool gate ties tuning to a passing 600-episode regression record |
| R-m2 | MINOR | Pilot reports can be replaced after the tuning freeze, which changes the evaluation downscale inputs |
| R-m3 | MINOR | A fault schedule that differs across arms is reported as FAIL-VALUE, while the prereg says FAIL-DATA |
| N1 | NOTE | The frozen futility rule text still says "same-episode CUR D95"; only change_log v0.2.2 records the implemented statistic |
| N2 | NOTE | Choosing cap 1024 or the period fallback after pilot (b) still needs a plan rewrite and a `PLAN_SHA256` code edit |
| N3 | NOTE | In the per-condition case, `f1.s_f_rule.s_f` holds the pooled value |
| N4 | NOTE | The judge only checks that `evaluation_plan_sha256` is non-null; it does not recompute it |
| N5 | NOTE | The narrowed null check leaves governance record fields unchecked by any tool |
| N6 | NOTE | The tuning freeze does not run the masked-hash check; the git-failure branch of the eval freeze cannot be reached |
| N7 | NOTE | `s_f_rule` does not assert 12 values per condition |
| N8 | NOTE | `eval_suite` itself accepts `--faults f1` for any condition when a single `s_f` is given |
| N9 | NOTE | `r_entry_table` still takes `raw_sha256` as optional |

### R-M1 (MAJOR): tuning-stop verdicts are wrong or cannot be produced

This decides the verdict. The prereg makes FAIL-INFEAS, FAIL-FUTILE and FAIL-REGRESS stop codes that the G5 and G5F first lines must report. The format is in md 8.6:169-190 and the codes are in md 8.7:194-198. The judge supports stop states explicitly:

- `STOP_STATES` (`g5_decide.py:715`)
- the stop branch of `judge_records` (:757-766)
- `judge` (:889-892)
- tests `test_s5_judge.py:1318-1324, 1414-1419`

The records that the tools actually write do not lead to a correct stop verdict:

1. **FAIL-INFEAS gives a wrong first line.**
   - `select --write` writes `phase2_freeze.selected = {"status": "FAIL-INFEAS", ...}` and refuses unless the prereg is in phase 1 (`benchmark_s5_queue.py:1235-1237`). An infeasible selection can never reach the evaluation freeze (:505-506).
   - The stop branch therefore always runs on a phase-1 prereg. It still calls `phase2_problems` (`g5_decide.py:740`).
   - At phase 1 that function always reports problems:
     - "phase is 1, not 2" (:643-644)
     - `evaluation_plan_sha256` null and `futility_deltas` null (prereg JSON :1350, :1353; filled only at the evaluation freeze or the futility write)
   - The comparison set is derived from `arms.DC.include` and `arms.SH.include` (:752-754). These are still the `fill_before_freeze` text (prereg JSON :179, :192) until `eval_rule_values` fills them at the evaluation freeze (`benchmark_s5_queue.py:744-762`).
   - Result: every real FAIL-INFEAS stop is printed with a spurious FAIL-FREEZE, and DC and SH are declared excluded for "조정 실행 불가" even when S4 selected them. The real S4 record has both SELECTED (`test_s5_judge.py:571-573`).
   - In-memory probe on the HEAD prereg with phase 1 and `selected.status` FAIL-INFEAS (S4 record with DC and SH SELECTED). `judge_records` printed:
     - `G5: FAIL (비교 집합 MB MO KF KT IK, DC SH 제외: 조정 실행 불가; FAIL-FREEZE FAIL-INFEAS) [개발 세트(val_v2) 새 시드 비교]`, and the same for G5F
     - errors starting with "prereg phase is 1, not 2", "...evaluation_plan_sha256 is null", "...futility_deltas is null" and "arms.DC.include ... is not filled"
     - The probe prereg had no tuning freeze, so it also listed missing tune-freeze fields. The three problems above remain after a real tuning freeze.
   - Per md 8.6:181 and section 11, FAIL-FREEZE means a freeze mismatch, and in one case a new registration. The prereg's correct line would be `G5: FAIL (비교 집합 MB MO DC SH KF KT IK; FAIL-INFEAS) ...` (md 8.7:197).
   - The tests do not catch this. They insert the stop status into a fully frozen phase-2 prereg (`test_s5_judge.py:1318-1322`), and :1323-1324 asserts that FAIL-FREEZE is added when the phase is not 2.
2. **FAIL-FUTILE and futility FAIL-DATA cannot be reported.**
   - `futility --write` stores the result only in `phase2_freeze.futility_status` (`benchmark_s5_queue.py:1315`) and leaves `selected.status` SELECTED. It refuses to write FAIL-DATA at all (:1311-1312).
   - The judge never reads `futility_status`. The string does not occur in `g5_decide.py`; the stop check reads only `selected.status` (:759-760, :889-890).
   - With no evaluation queue, `judge` raises "the evaluation queue has not ended" (:895-896).
   - The evaluation freeze does block correctly (`benchmark_s5_queue.py:800-801`). But the G5/G5F verdict for this outcome needs a hand edit of `selected.status`, and that edit at phase 1 again gives the wrong line from item 1.
3. **FAIL-REGRESS has no writer.** No tool records a regression state in the prereg: there is no "regress" in `benchmark_s5_queue.py`, and `regress_gen39.py:401-402` only returns the state.

Why MAJOR: tuning stops are expected outcomes under normal operation (prereg 8.7, governance order JSON :1098). For FAIL-INFEAS the tool deterministically prints a verdict line whose codes and comparison set contradict the prereg. For FAIL-FUTILE it prints no verdict. The PASS/FAIL state is right and no evaluation would start, so no data or freeze is affected.

Suggested fix (small, judge and queue only):

- In the stop branch, check only the fields that exist at a tuning stop:
  - phase 1 or 2
  - the masked-hash check
  - `status`, `rules_commit`, `selected`, `tuning_plan_sha256`, `source_hashes`, `plans.tune` and `expect.tune`
  - Do not require `evaluation_plan_sha256`, `futility_deltas` (for FAIL-INFEAS), or the include flags that are filled at the evaluation freeze.
- Derive S and the excluded arms in the stop branch from `s4_inclusion` (the prereg `include_rule`, JSON :172, :185).
- Make FAIL-FUTILE reachable. Either the judge reads `phase2_freeze.futility_status` (FAIL-FUTILE and FAIL-DATA), or `futility --write` also sets `selected.status` and `reason`. Give FAIL-REGRESS a recorded state the same way.
- Add a test that builds the stop prereg exactly as `select --write` and `futility --write` leave it at phase 1, and asserts the prereg first lines.

### R-m1 (MINOR): no gate between the regression result and tuning

- Prereg md 8.6:182 says FAIL-REGRESS means tuning and evaluation do not start; the order is JSON :1095.
- `regress_gen39.py` enforces the 600-episode, full-commit and shadow requirements on its own output (`regress_gen39.py:331-404`). Nothing connects that output to the queue:
  - `check_stage` (`benchmark_s5_queue.py:934-958`), `freeze_values("tune")` (:788-796) and `cmd_run` (:1584-1598) never look for a regression result.
  - The prereg has no field for it (`phase2_freeze` skeleton JSON :1341-1358).
- Under normal operation the operator runs the regression first, so no verdict changes. The order is procedural only.
- Fix: the tuning freeze records the regression summary (state, reference commit, `shadow_base`, episode totals, record hashes) under `phase2_freeze`, and refuses unless it is PASS with `shadow_base` true and 300 + 300 episodes.

### R-m2 (MINOR): pilot reports can be replaced after the tuning freeze

- `report --write --replace` overwrites any pilot report at any phase (`benchmark_s5_queue.py:1399-1404`). Only the help text limits `--replace` to pilot (b).
- The prereg makes the pilots pre-freeze (md 6:101; governance JSON :1096).
- The evaluation freeze reads `pilot_reports.b.ik_s_by_period` for the automatic downscale (:515-519), which decides the policy set and whether IK-B is included. That value is not re-checked after the tuning freeze: `check_pilots` runs only at the tuning freeze and compares only `effective` (:586-598).
- A replaced report (c) is caught by `check_f1_frozen` (:729-741). A replaced report (b) is not caught.
- Fix: refuse `report --write` unless the prereg is at phase 0. Alternatively, record the pilot-report hashes at the tuning freeze and compare them at the evaluation freeze.

### R-m3 (MINOR): cross-arm schedule difference reported as FAIL-VALUE

- Prereg JSON `f1.arm_schedule_check` (:262) and md 4:75 say that a `fault_schedule` difference across arms for the same (map, seed, condition) stops with FAIL-DATA.
- The judge first rejects any row whose schedule differs from `f1.schedule_table.entries` as FAIL-VALUE (`g5_decide.py:340-346`, :863-866). The cross-arm FAIL-DATA check (:589, :594-596) therefore only ever sees schedules that already agree.
- The test fixes FAIL-VALUE for this input (`test_s5_judge.py:1361-1367`). The gate state is FAIL either way, but the code in the first line differs from the prereg.
- Fix: report a frozen-table mismatch as FAIL-DATA, or record the code choice as a chair interpretation.

### Notes

- **N1.** The futility rule text in the rule fields still reads "z = D95 divided by the same-episode CUR D95" (prereg JSON :886; md 8.7:195), and rule (i) at :879 is ambiguous. The implemented statistic (condition-mean normalisation, `g5_decide.py:927-965`) is recorded only as chair interpretation (1) in change_log v0.2.2 (JSON :1338). This is acceptable under prereg section 11 because no rule field changed (freeze-check passes). A reader of the rule fields alone would get the other statistic. Fix: cite the v0.2.2 interpretation next to the futility result in the S5 report.
- **N2.** If pilot (b) chooses cap 1024 or the period fallback, `check_pilots` refuses the tuning freeze until the plan JSON is rewritten (`benchmark_s5_queue.py:596-598`). `load_plan` refuses any plan whose hash differs from the constant `PLAN_SHA256` (`benchmark_s5_tune.py:47, 238-247`), so that constant must be edited too. Change_log v0.2.2 (4) and Gen.3.9:54 say "no code change". The policy code does not change, but this tool constant does. The tool is outside the source-hash scope and the change is mechanical.
- **N3.** In the per-condition case, `f1_rule_values` writes the pooled value into `f1.s_f_rule.s_f` and the table into `s_f_per_condition` (`benchmark_s5_queue.py:696-698`). The judge (`g5_decide.py:280-286`) and the queue (`benchmark_s5_queue.py:720-723`) both prefer the table, so behaviour is consistent. A reader of the JSON could mistake the pooled value for the evaluated one.
- **N4.** The judge only null-checks `evaluation_plan_sha256` (`g5_decide.py:94-95, 648-650`). The recomputation happens in the queue before the run (`benchmark_s5_queue.py:954-958`). Each shard's plan file is compared with the frozen plan when rows are read (`g3_decide.py:546`; `g5_decide.py:840-847`). A later coordinated edit of `plans.eval` and the hash would not be seen by the judge. Prereg md 8.6:181 lists the plan hash under FAIL-FREEZE.
- **N5.** `phase2_problems` now null-checks only `PHASE2_FIELDS` (`g5_decide.py:94-95, 638-651`). No tool requires the following fields, which the prereg asks to record:
  - `sealed_decision_recorded`, `s4_results_first_opened` and `s4_queue_end_time` (md 12:281-286)
  - the seed-check result: the eval freeze prints it but does not record it (`benchmark_s5_queue.py:825`)
  - `eval_run`, which only the queue requires (:945)

  None of them feeds a verdict. They are records the freeze audit must check by hand.
- **N6.** The tuning freeze (phase 0 to 1) does not run `freeze_check`. A rule change before tuning would be caught only at the evaluation freeze (`benchmark_s5_queue.py:824-832`) or by the judge (`g5_decide.py:750-751`), after tuning has used it. Separately, the `except (OSError, subprocess.SubprocessError)` branch at :828-829 cannot be reached for git failures: `freeze_check` catches them itself and returns a problem (:1107-1111), so the freeze is refused. The refusal is the correct behaviour; the note in that branch is misleading.
- **N7.** `s_f_rule` reports `n_per_condition` but does not assert 12 per condition (`benchmark_s5_tune.py:593-612`). The input is protected by `unit_rows` requiring every unit (`benchmark_s5_queue.py:1321-1330`) and by the 84-key reuse check (`benchmark_s5_tune.py:667-679`).
- **N8.** With a single `--fault-s-f`, `plan_faults` builds an F1 spec for every profile (`eval_suite.py:597-603`). The three-condition restriction is enforced by the queue, where F1 cells come from `evaluation.faults.F1` (`benchmark_s5_queue.py:203-208`; prereg JSON :550-557). It is also enforced by the judge, through `spec_problems` (`g5_decide.py:242-246`) and the plan-cell check (:788-790).
- **N9.** `r_entry_table(records, raw_sha256=None)` still accepts a missing hash (`benchmark_s5_tune.py:454, 480`). The only caller always passes it (`benchmark_s5_queue.py:1382-1387`).

## Answers to the specific questions

- **Can a freeze write change a rule field outside `freeze_mask.masked_paths`?**
  - No. `prepare_phase2` accepts rule paths only from `FREEZE_PATHS` (`benchmark_s5_queue.py:79-82, 649-651`) that are also in the file's `masked_paths` (:652-655).
  - It allows other changes only under `phase2_freeze` and `phase` (:663-665).
  - `_set_path` cannot create keys (:611-617), and the canonical layout is required (:646-647).
  - Every `FREEZE_PATHS` entry and `phase` is masked (prereg JSON :1127-1150).
  - All other writers pass only `phase2_freeze` fields (:1237, :1315, :1404).
  - The eval write runs the judge's acceptance checks on the result before writing (:850-855, :865-879).
- **Do the written values match the prereg?**
  - Yes. `f1.s_f_rule.*`, `f1.schedule_table.numpy_version/entries` (150 keys `<map>|<seed>`, entries `[step, robot, kind]`, step null in the per-condition case), `arms.DC/SH.include` (bool, checked against the S4 status), `arms.MB/MO/DC/SH.setting` and `downscale.result` are written by `f1_rule_values` (:682-712) and `eval_rule_values` (:744-762).
  - At the evaluation freeze the F1 values are regenerated and compared (:729-741, :803).
  - See N3 for the pooled value.
- **Do `schedule_table_problems` and `f1_robots` agree with `eval_suite.f1_schedule` and the prereg?**
  - Yes:
    - The same digest string: `g5_decide.py:657` and `eval_suite.py:123, 521`.
    - The same 8-byte big-endian seed, `default_rng` and `choice(N, 3, replace=False)`.
    - The same kinds: `g5_decide.py:77` and `eval_suite.py:124`.
  - This matches prereg JSON :229-237. The judge implements it independently of the harness.
  - Map ids come from the S4 evaluation maps on both sides (`g5_decide.py:772`; `benchmark_s5_queue.py:706`), and N from `common.n_robots`.
- **Does the narrowed null check leave a gap?** Yes: `futility_status` is never checked (part of R-M1), plus the record fields in N5. Inside `PHASE2_FIELDS` the check is recursive, so a null in `selected`, `plans` or `expect` is still caught.
- **Does the `"none"` transport change a frozen hash, plan id or expectation?**
  - No. It is set only on the shard entry (`benchmark_s5_queue.py:424`). `Q3.shard_spec` and `build_plan` do not read it, so it affects neither `plan_id`, `plan_sha256` nor `eval_plan_hash`, which hashes shard name, plan id and plan hash (:575-579).
  - Setting keys are computed before the substitution (:350, :414).
  - The `tune_b` transport filter applies only to KF, KT and IK shards (:973-974, :1051-1052).
- **Futility (i) and (ii)** match the prereg cells and thresholds (sub_ghz_lowrate for (i); rate1e4 and sub_ghz_lowrate for (ii); mean at least 0; Delta at least 0.05 with `TOL`). They also match chair interpretation (1) (`g5_decide.py:927-1038`).
  - The 84-key CUR identity check gives FAIL-DATA (:907-924).
  - S4 tuning rows are used for MB, MO, DC and SH (:1033).
  - The evaluation freeze requires PASS (`benchmark_s5_queue.py:800-801`).
  - Gaps: the FAIL-FUTILE outcome cannot reach the judge (R-M1); the frozen text is stale (N1).
- **Stage counts** match the prereg.
  - Tuning: tune_a 11 + tune_b 51 (102 defined, one transport per method runs) + tune_c 1 = 63 runs, 63 × 84 = 5,292 episodes (`test_s5_queue.py:276-312`; prereg md 6:100, JSON :462-463).
  - Pilots: 1368 (38 shards), 70, 84 and 36 (`test_s5_queue.py:292-302`; JSON :490-521).
- **F1 restriction to rate1e4, loss30 and sub_ghz_lowrate** holds in the queue (`benchmark_s5_queue.py:203-208`), the judge (`g5_decide.py:63, 242-246, 788-790`) and the prereg (JSON :550-557). See N8 for the harness.
- **s_f rounding:** half-up with exact `Fraction` arithmetic. Q1 is the nearest rank, the third smallest of 12. Censored D95 counts as 1200. The single-value rule applies only when the pooled value is below Q1 in all three conditions (`benchmark_s5_tune.py:578-612`). This matches md 4:70-71 and JSON :238-246.
- **Regression tool:** 600 episodes, `--shadow-base` and a full 40-character reference commit are required for PASS (`regress_gen39.py:331-404, 483-487`). See R-m1 for the missing link to the queue.

## Not verified

- No regression, tuning, pilot or evaluation run was made, so bit-identity with `9367e9d` is not re-verified here.
- The end-to-end reuse of the pilot (c) CUR rows as the tuning CUR rows (`cmd_import_cur`, `benchmark_s5_queue.py:1409-`) was not traced beyond `reuse_cur_pilot_rows`.
- The S3 and S4 helpers `read_stage_rows`, `settings_problem`, `identity_problem`, `expected_queue` and the S4 `check_seeds` were not re-read in full. Their behaviour is taken from earlier audits and the passing tests.
- Whether the frozen effective-settings expectation records `ik_lookahead` (n4).
- The DC and SH status in the real S4 tuning record is taken from the passing test `test_s5_judge.py:571-573`, not from opening the file.
