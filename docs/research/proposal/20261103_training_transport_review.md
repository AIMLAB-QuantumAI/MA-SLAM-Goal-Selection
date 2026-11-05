# TASK-132 training transport configuration review

## Verdict

**PASS** for the bounded TASK-131 configuration plumbing and provenance change. This review does not establish training, rollout, evaluation, physical execution, or scientific effectiveness readiness.

## Scope and pinned source

Reviewed `train.py`, `sim2d/external_training.py`, `tests/test_training_transport_config.py`, the TASK-131 primary log and its raw command output. SHA-256 at review:

| File | SHA-256 |
|---|---|
| `train.py` | `FE084608E98B15D90D82AA50158D4DF243FFD576C5B318273841F7B5333154B0` |
| `sim2d/external_training.py` | `884E7C9C2AD212F3C6852AEED4B482291F86B471FD5F88CD187A0C101B88BC72` |
| `tests/test_training_transport_config.py` | `188B504B5CC17EA3013151AAB88B6EAEFAA1FE3EDFA3B3CCFF1537D358AA997B` |

The shared worktree contains many unrelated existing edits. This review assessed only the explicit transport-configuration hunk and its tests. No runtime code was changed by the reviewer.

## Findings

### Acceptance checks

- `PPOConfig.delivery_mode` defaults to `instant`; `transport_json` defaults to `None`. The shared constructor path does not receive transport kwargs, as verified by `test_shared_factory_kwargs_unchanged`.
- CLI parsing wires `--env-variant`, `--delivery-mode`, and `--transport-json`. `resolve_transport_config` rejects unknown modes, ignored JSON, transport outside `env_variant=component`, and transport unless the resolved communication config has literal boolean `enabled=True`.
- Transport JSON must decode to an object with known keys and finite numeric values. Booleans and non-numeric values are rejected; integer-valued fields require JSON integers; negative seeds are rejected; `TransportConfig` enforces the field ranges. Both `validate_config` and direct `make_env` call transport validation before environment construction.
- Native component construction receives `delivery_mode` and effective `TransportConfig` only for explicit transport mode. The external-map wrapper receives the same kwargs and forwards them to `make_variant_env`; its map-specific factory spy test confirms the wrapper boundary.
- Prepared runs serialize the full `PPOConfig`, reconstruct it through JSON, and record the effective delivery mode, complete transport fields, and simulator-tick / bits-per-tick units. Instant mode records no transport config. The invalid-preparation test verifies rejection before the output directory is created.
- The existing `comm.enabled=False` meaning remains complete-graph connectivity in the legacy communication implementation. The new training entry point explicitly rejects transport mode when communication is disabled, so it does not redefine the lower-level contract.
- Component local-observation, KNN, grid, no-relay and `frontier_utility_coef=0` training constraints remain governed by the existing environment/training contract. No `NetworkProfile` conversion, topology conversion, or seconds interpretation was introduced.
- TASK-129 source capture remains recursive for project-owned `sim2d` Python and schema files. The bounded TASK-131 command includes both source-snapshot contract tests; TASK-131 did not change source-capture logic.

### Evidence limits

The reviewer performed static inspection only and did not import runtime code or execute tests. The implementation log records the final bounded command as `64 passed in 4.23s`, with exact output in `docs/research/logs/raw/TASK-131_training-transport-config_20261103-025140+0900/final-tests.txt`; that command covers the 20 current transport tests, parser and legacy behavior checks, component contract checks, and source snapshot checks. The constructor test does not reset or step an environment. Prepared-run tests use mock plans. Transport scheduling and episode behavior remain unverified.

## Final result

The patch and recorded bounded evidence meet the specified configuration-plumbing acceptance criteria. TASK-131 remains an implementation-level result only; a separate scientific/protocol gate is still required before any training or evaluation. Review log: `docs/research/logs/TASK-132_training-transport-review_20261103-025551+0900.md`.
