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

## Follow-up check (ad43954)

Verdict: PASS. No MAJOR is open. Re-audit findings at ad43954: 12 CLOSED, 0 PARTIAL, 1 OPEN (N8, NOTE, by design). New findings in the fixes: MAJOR 0, MINOR 2, NOTE 3.

### How the check was done

- Date: 2026-12-16. Commits after `cd1813d`:
  - `822312c`: code (`g5_decide.py`, `benchmark_s5_queue.py`, `benchmark_s5_tune.py` and the three S5 tool test files).
  - `5d02d02`: this report, prereg change_log v0.2.3 and the md section 14 row.
  - `ad43954`: Gen.3.9 notes.
- The code diffs `cd1813d..ad43954` were read in full, plus the current code around every changed call site. Commit messages and the Gen.3.9 notes were not taken as evidence of behaviour.
- Same rules as before: read-only, PowerShell, CPU only, no WSL, nothing under `~/maslam_out`, no S4 evaluation result, no sealed split, no simulation, benchmark or regression run, nothing committed.
- Tests (CPU only, same environment variables as above): `test_s5_judge.py`, `test_s5_queue.py`, `test_s5_tune.py`, `test_s5_regress.py`, `test_s5_kang.py`, `test_s5_iknap.py`, `test_s5_f1.py` and `test_s5_common_hooks.py` gave 149 passed (142 s).
- `g5_decide.py freeze-check` at HEAD returned `ok: true`, no problems, `reference_source: git`. The masked hash `35a28d3bbbb8…` equals the hash at the rules commit `dc7559a`.
- **change_log v0.2.3 changes no rule field.**
  - The JSON diff `cd1813d..ad43954` only adds the v0.2.3 entry (JSON :1339-1343) under `change_log`, which is a masked path (:1149).
  - The md diff only adds the section 14 row (md :314).
  - The freeze-check result above confirms this.
- **Probe on the real HEAD prereg.** A scratch script, outside the repository, worked on byte copies of the HEAD prereg JSON in the session scratch folder. It used the queue's own writers in order:
  1. `write_phase2` with four pilot reports at phase 0.
  2. `cmd_regress --write` with a real `regress_gen39.compare_records` summary. On empty record sets that summary is FAIL-REGRESS; the probe also used a synthetic PASS summary.
  3. `cmd_freeze_values --stage tune --write`.
  4. `selected_record` written exactly as `cmd_select --write` writes it (:1332). The input was a FAIL-INFEAS result, then a SELECTED result.
  5. The futility fields exactly as `cmd_futility --write` builds them (:1410-1413).

  Then it ran `judge_records`, `judge()` and the `judge` CLI without an output root.
  - Light stand-ins replaced only `plans_for`, `expectations`, `Q3.frozen_stage` and `freeze_rule_values`. The stop branch reads only presence and non-null of `plans.tune` and `expect.tune`, and the F1 rule values are masked.
  - The S4 record given to the judge was synthetic, with MB, MO, DC and SH SELECTED.
  - The tool's `settings_layout` loads the S4 prereg JSON in-process, as the tests do. Its contents were not printed or inspected.

### Re-audit findings at ad43954

| ID | Status | Evidence |
|---|---|---|
| R-M1 (MAJOR) | CLOSED | <ul><li>`stop_codes` reads `phase2_freeze.regress.state`, `selected.status` and `futility_status` (`g5_decide.py:699-715`, `FUTILITY_STOPS` :820).</li><li>At a stop, `judge_records` skips `phase2_problems` and the plan hash (:847-848) but keeps the masked-hash check (:858-859). `stop_problems` checks only the records that exist at that point (:718-755). The comparison set comes from the S4 status (:865; `comparison_set` :192, :199). The result is always FAIL (:875-877; `_verdict` :497-499).</li><li>`judge()` and the CLI take the stop path without a queue or an output root (:1006-1007, :1252).</li><li>Writers:<ul><li>`select --write` writes `{status, arm_source_sha256, reason}` at phase 1, once (`benchmark_s5_queue.py:1274-1280, 1327-1333`).</li><li>`futility --write` writes FAIL-FUTILE or FAIL-DATA at phase 1, once (:1405-1415).</li><li>`regress --write` writes at phase 0, once (:1430-1433).</li></ul></li><li>Probe, with the records these writers leave, gives the md 8.6 format (:169-173, :190) with the 8.7 codes:<ul><li>`G5: FAIL (비교 집합 MB MO DC SH KF KT IK; FAIL-REGRESS) [개발 세트(val_v2) 새 시드 비교]`, at phase 0</li><li>the same line with `FAIL-INFEAS`, `FAIL-FUTILE` and futility `FAIL-DATA`, at phase 1</li><li>the same lines for G5F and from the CLI</li><li>with S4 not selecting DC: `G5: FAIL (비교 집합 MB MO SH KF KT IK, DC 제외: 조정 실행 불가; FAIL-INFEAS) …`</li></ul></li><li>No spurious FAIL-FREEZE appears.</li><li>Tests: `test_s5_queue.py:1361` (tool-written stop records; the real S4 status is asserted at :1369), `test_s5_judge.py:1484, 1550`.</li></ul> |
| R-m1 (MINOR) | CLOSED | <ul><li>`check_regress` (:630-648) runs in the tuning freeze (:881). It requires state PASS, `shadow_base` true, episodes 300 + 300 and `ref_commit` `9367e9dd…`, which equals `git rev-parse 9367e9d`.</li><li>`regress_record` (:651-671) reads the keys that `compare_records` writes (`regress_gen39.py:418-427`).</li><li>Probe:<ul><li>refused: FAIL, no shadow, 258 + 300, another reference commit</li><li>refused: PARTIAL</li><li>accepted: PASS</li></ul></li><li>The record keeps the summary file hash (`compare_sha256`) and the two source digests. The summary carries no per-record-file hashes.</li><li>Test: `test_s5_queue.py:1137`.</li><li>See F-m1 and F-m2 for gaps in the new gate.</li></ul> |
| R-m2 (MINOR) | CLOSED | <ul><li>Both suggested fixes are in:<ul><li>`report --write` works only at phase 0 (:1517-1519).</li><li>The tuning freeze writes `pilot_reports_sha256` (:886): canonical JSON with sorted keys (:614-617, :335-337).</li><li>The evaluation freeze compares it (:620-627, :895) before `eval_run_spec` reads pilot (b) for the downscale (:897).</li></ul></li><li>Pilot (d) is a pre-freeze pilot (md :65), and `check_pilots` requires all four reports at the tuning freeze (:596-605). The phase-0 restriction therefore blocks no scheduled pilot.</li><li>Probe:<ul><li>`report --write` at phase 1 is refused.</li><li>An edited `pilot_reports.b.ik_s_by_period` is refused.</li><li>The unchanged reports pass.</li></ul></li><li>Test: `test_s5_queue.py:1164`.</li></ul> |
| R-m3 (MINOR) | CLOSED | <ul><li>A mismatch with the frozen table returns `DataProblem` (`g5_decide.py:302-304, 357`). `judge_records` maps it to FAIL-DATA (:982). Test: `test_s5_judge.py:1397`.</li><li>Remaining detail: a row whose `fault_spec.s_f` differs from the frozen `s_f` is still FAIL-VALUE (:343-344). The frozen plan carries `--fault-s-f`, and a plan mismatch is FAIL-FREEZE, so this needs a harness that ignores its plan. The gate state is FAIL either way.</li></ul> |
| N1 | CLOSED (recorded) | change_log v0.2.3 (7) (JSON :1343; md :314): the S5 report cites v0.2.2 (1) next to the futility result. |
| N2 | CLOSED (recorded) | v0.2.3 (6) and Gen.3.9.md:63: the plan rewrite and the `PLAN_SHA256` change are declared. |
| N3 | CLOSED (recorded) | v0.2.3 (5) and Gen.3.9.md:61: the pooled value in `f1.s_f_rule.s_f` is a record, and `s_f_per_condition` is evaluated. |
| N4 | CLOSED | <ul><li>`evaluation_plan_hash` (`g5_decide.py:665-672`) uses the same serialisation as the queue's `eval_plan_hash`: sorted keys, `,`/`:` separators, `ensure_ascii` false, `default=str` and UTF-8 SHA-256 (`benchmark_s5_queue.py:335-337, 588-592`).</li><li>`plan_hash_problems` (:675-693) runs in the judge (:848) and in the evaluation-freeze write check (`benchmark_s5_queue.py:966`).</li><li>Probe:<ul><li>The two hashes are equal on non-ASCII ids with mixed value types.</li><li>An edited `plan_sha256` is reported.</li><li>A missing `eval_run` is reported.</li></ul></li></ul> |
| N5 | CLOSED | <ul><li>The evaluation freeze requires `s4_queue_end_time`, `s4_results_first_opened` and `sealed_decision_recorded` (:100, :682-687, :896).</li><li>It records the seed check in `phase2_freeze.seed_check` (:919-930).</li><li>The judge now requires `eval_run` through `plan_hash_problems` (`g5_decide.py:683-684`).</li><li>Test: `test_s5_queue.py:1202`.</li></ul> |
| N6 | CLOSED | <ul><li>`check_rules_commit` (:674-679) runs for both freezes (:923) and refuses on any problem, including git failure.</li><li>The unreachable `except` branch is gone (diff of `cmd_freeze_values`).</li></ul> |
| N7 | CLOSED | `s_f_rule` asserts exactly 12 values per target condition (`benchmark_s5_tune.py:578, 604-606`). |
| N8 | OPEN (NOTE, by design) | <ul><li>`eval_suite.py` is unchanged in `cd1813d..ad43954`.</li><li>The three-condition restriction is still enforced by the queue and the judge.</li></ul> |
| N9 | CLOSED | <ul><li>`r_entry_table` requires `raw_sha256` and validates it (`benchmark_s5_tune.py:454, 460, 625`).</li><li>Test: `test_s5_tune.py:344`.</li></ul> |

### New findings in the fixes

| ID | Severity | Finding (one line) |
|---|---|---|
| F-m1 | MINOR | The regression gate does not bind the PASS record to the code that the tuning freeze hashes |
| F-m2 | MINOR | `regress --write` records an incomplete or empty comparison as a permanent FAIL-REGRESS stop |
| F-N1 | NOTE | The stop path does not compare the current code with the frozen source hashes |
| F-N2 | NOTE | A hand-edited stop record on a phase-2 prereg replaces the evaluation verdict without FAIL-FREEZE |
| F-N3 | NOTE | `futility --write` records FAIL-DATA for input-completeness problems as well as for the CUR identity check |

**F-m1 (MINOR): the regression gate is not tied to the frozen code.**

- `check_regress` checks only `state`, `shadow_base`, the episode counts and `ref_commit` (`benchmark_s5_queue.py:630-648`).
- `regress_record` keeps `new_commit`. It drops `new_uncommitted` and `has_uncommitted_changes`, and it drops the per-file `sources` that the summary carries (`regress_gen39.py:418-419, 426-427`; `benchmark_s5_queue.py:661-671`).
- The tuning freeze records `Q3.code_hashes()` (:879-889) but never compares them with the regression's new side.
- `compare_records` does not fail on a dirty new tree.
- Probe: a PASS summary with `new_commit` `000…0` and `has_uncommitted_changes` true was accepted by `check_regress`.
- Consequence: a regression of other code, or of an uncommitted tree, satisfies the md 8.6:182 gate. Prereg md 8.6:182 means the regression of the code that will be tuned and evaluated. Under the planned order (regression on the audited commit, then pilots, then the tuning freeze, with no policy change in between) no verdict changes.
- Fix:
  - Refuse a record whose new side was dirty.
  - At the tuning freeze, compare the regression's per-file `sources.new` hashes with the current files in the source-hash scope. A commit-equality check would not work, because the `regress --write` and pilot commits come later.

**F-m2 (MINOR): an incomplete comparison becomes a permanent FAIL-REGRESS.**

- Without `--allow-partial`, `compare_records` returns FAIL-REGRESS for missing episodes, an empty comparison or setup errors such as a wrong commit or environment (`regress_gen39.py:355-380, 399-402`).
- `regress_record` accepts any FAIL-REGRESS (`benchmark_s5_queue.py:655-657`).
- `regress --write` writes once at phase 0 (:1430-1433).
- From then on:
  - every G5 and G5F first line is FAIL-REGRESS (`g5_decide.py:708-709`);
  - the tuning freeze refuses (:881);
  - a second write is refused.
- Probe: `compare_records([], [])` (0 + 0 episodes) was written, the judge printed the FAIL-REGRESS lines, and the second write was refused.
- Prereg md 8.6:182 defines FAIL-REGRESS as a difference in the regression sample. A comparison run before all shards are recorded is an operator error, but the tool turns it into the study verdict. Under normal operation (compare after all records exist) no verdict changes.
- Fix: write FAIL-REGRESS only for a complete comparison with a difference, and refuse otherwise. A complete comparison means:
  - `incomplete` is empty;
  - both sides have 300 episodes;
  - `episodes.compared` is 300;
  - the reference commit and `shadow_base` are correct;
  - `mismatches` or episode-level problems are present.

**F-N1 (NOTE): the stop path does not check the source hashes.**

- `judge()` passes no `source_problems` on the stop path (`g5_decide.py:1006-1007`). This is unchanged from `cd1813d` (:892).
- Probe: a FAIL-INFEAS prereg whose frozen harness hash differs from the code prints `…; FAIL-INFEAS` without FAIL-FREEZE.
- This is acceptable, because the stop records are validated when they are written:
  - `select` checks the source hashes (`benchmark_s5_queue.py:1299-1301`);
  - tuning rows are read against `plans.tune` and the frozen harness hash (:1142-1148, :1167), and the tuning queue checks `check_stage` (:1046-1048);
  - no evaluation code runs after a stop.
- The freeze audit should know that a stop verdict is not a code check.

**F-N2 (NOTE): a stop record on a phase-2 prereg is accepted.**

- `stop_problems` allows phase 1 or 2 (`g5_decide.py:737`). When a stop code is present, the judge skips `phase2_problems`, the plan hash and the rows (:847-848, :863-880).
- No tool path reaches this state:
  - `select` and `futility` write only at phase 1, once (`benchmark_s5_queue.py:1330, 1406-1409`);
  - `futility` requires SELECTED (:1380-1381);
  - the evaluation freeze requires futility PASS (:893-894);
  - `regress` writes only at phase 0 and the tuning freeze requires PASS (:881, :1431-1432).
- Because `phase2_freeze` is masked (JSON :1150), a hand edit is not caught by freeze-check.
- Probe: a phase-2 prereg with `futility_status` set to FAIL-DATA prints only `…; FAIL-DATA`.
- The result is always FAIL and never a false PASS.
- Related: the non-stop path does not itself require `futility_status == "PASS"` (`PHASE2_FIELDS` :94-95). Only the evaluation freeze does.
- Fix: in `stop_problems`, treat a stop record together with any evaluation-freeze field (phase 2, `plans.eval`, `evaluation_plan_sha256`) as FAIL-FREEZE. Add `futility_status == "PASS"` to the phase-2 checks.

**F-N3 (NOTE): the scope of futility FAIL-DATA.**

- `futility --write` records FAIL-DATA (`benchmark_s5_queue.py:1410-1411`) for every `futility_problems` reason (`g5_decide.py:1100-1133, 1143-1147`). Change_log v0.2.3 (1) names only the CUR identity check.
- Prereg md 8.6:185 also makes missing rows FAIL-DATA, so the code is consistent with the code table.
- The write is final (:1408-1409). A wrong S4 or S5 folder is refused with an exception before this point (:1344-1350, :1393-1394).
- No change is needed. `futility_problems` is recorded with the status, so the S5 report can say which check failed.

### Answers to the follow-up questions

- **Stop verdicts against md 8.6 and 8.7.** All four stops give the prereg first line, with only the stop code and with DC and SH placed by the S4 selection (R-M1 row). A real rule-field change under a stop is still reported: the probe set `statistics.alpha` to 0.1 and got `…; FAIL-FREEZE FAIL-INFEAS`. A non-regression stop without a tuning freeze (phase 0) also gives FAIL-FREEZE. An `include` that contradicts the S4 record is still a problem (`g5_decide.py:196-198`).
- **The regress record and its gate.** These work as specified (R-m1 row). The remaining gaps are F-m1 and F-m2.
- **The pilot-report hash.** The hash is deterministic over the loaded JSON on both sides. It is written at the tuning freeze and compared before the downscale input is read (R-m2 row). Like every `phase2_freeze` record it is masked, so a coordinated hand edit of both the reports and the hash is not detected. That is the same exposure as the other freeze records.
- **The judge's independent evaluation-plan hash.** It matches the queue's serialisation, and the probe values are equal. A recomputation failure is FAIL-FREEZE (N4 row).
- **Narrowed stop-branch checks.**
  - The stop branch cannot produce a PASS and never reads rows.
  - An evaluation verdict cannot pass without the evaluation freeze:
    - The non-stop branch keeps `phase2_problems` and now also `plan_hash_problems` (`g5_decide.py:848`).
    - `judge()` still requires the queue end record (:1008-1011).
    - The probe's phase-1 prereg after a futility PASS was refused by `judge()` and by the CLI without an output root.
  - The stop branch can leave a code mismatch unreported only as described in F-N1, which is by design. It can replace an evaluation verdict only through a hand edit (F-N2).

### Not verified in this check

- The tuning-freeze path was run with stand-ins for `plans_for`, `expectations`, `Q3.frozen_stage` and `freeze_rule_values`. The real shard plans, effective-settings expectations and F1 rule values were not built here. The tests cover them with their own stand-ins.
- No regression, pilot or tuning run was made. The regression summaries were the FAIL summary that `compare_records` returns for empty record sets and a synthetic PASS summary.
- The real S4 record's DC and SH status is still taken from the passing test (`test_s5_queue.py:1369`), not from reading the file.
