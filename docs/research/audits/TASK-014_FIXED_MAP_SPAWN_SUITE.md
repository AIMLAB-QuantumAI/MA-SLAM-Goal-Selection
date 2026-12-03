# TASK-014 Fixed-Map Spawn Suite Validation

- Status: `PASS`
- Suite: `isaac_marl/configs/active_exploration/fixed_map_spawn_suite_v1.json`
- Scenarios: `16` (`1` baseline, `5/5/5` compact/medium/dispersed)
- Static map/geometry validation: `PASS`
- Real vendor reset-only validation: `PASS` (18 fresh processes)
- Reproducibility: `PASS`
- Cross-scenario initial-fingerprint uniqueness: `16/16`
- Reachable component equality: `PASS`; `22268` cells, `222.68` m2, `a31a23c3cd52feba13e02de2dc76622f63ad7cdf6d13d39deb0873524fc1b067`

## Evidence separation

Static validation covers P2/YAML parsing, conservative resampling, clearance, pairwise separation, canonicalization, and largest-component membership. Real validation covers constructor-only reset, one get_obs capture, snapshot schemas/fingerprints, candidate availability, reachable-cache identity, cleanup, and vendor integrity.

## Scientific limitation

Full-episode behavior is unverified. No external step, assignment-policy comparison, model inference, training, statistical test, Isaac Sim, or PhysX execution occurred.

## Failures

- None
