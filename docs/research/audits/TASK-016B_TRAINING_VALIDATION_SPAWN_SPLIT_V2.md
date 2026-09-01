# TASK-016B Training/Validation Spawn Split V2 Validation

Status: **PASS**  
Verdict: `REPAIRED_SPLIT_VALIDATED`

## Result

`POHANG-SPAWN-TRAIN-VAL-V2` supersedes V1 by replacing exactly seven confirmed
reset-time candidate-starvation geometries. The other 293 scenario records are
byte-equivalent at the JSON-record level, and all compact records are unchanged.

## Counts

- Training / validation: 240 / 60
- Replaced / unchanged: 7 / 293
- Runtime attempts / rejected: 8 / 1
- Reused / fresh / repeat captures: 293 / 7 / 2
- Unique scenario hashes / primary fingerprints: 300 / 300

## Accepted replacements

| ID | Split | Stratum | Reserve rank | Replacement hash |
|---|---|---:|---:|---|
| TR102 | training | medium | 1 | `545c34cccff03ced591ef696e7c90964e3252d3326d6cb8806c2d1f5ba9cfd05` |
| TR108 | training | medium | 2 | `2d9a72c72019f0edbfe2b7cc866ebbb99b7ef803e204baedbb48723bcffdc95d` |
| TR150 | training | medium | 3 | `b5301ea9a270d5dcb2ee2793460225aabede86d4f554cb348649321e65b2b275` |
| TR196 | training | dispersed | 1 | `d6a74e3b690ce817c2e196c8e35f48109cbaeca3b93d2eee3e39928518fd3344` |
| TR224 | training | dispersed | 3 | `0603ffee567b678f73db05a87dad37950ded5bfd81a39912f28c4a39fbf7bfbc` |
| VA048 | model_selection_validation | dispersed | 4 | `8a4f69903ab19f0e901cf7b29e40f190ee10b7bd52c48e97895cb7df3d056855` |
| VA056 | model_selection_validation | dispersed | 5 | `82d1632087ce2ffb248f6c9c39195a4158c6c7caddf6babde8eb28fbb0716da4` |

## Validation gates

Every recorded gate in the companion JSON passed, including the 1.50 m held-out
minimum, 1.00 m registry minimum, exact stratum quotas, strict 293-capture reuse,
fresh candidate availability for every robot, repeat equality, and fingerprint
disjointness.

## Runtime boundary

Only bounded CUDA reset captures ran. No external step, policy episode, model
inference, evaluation episode, or training ran. No vendor behavior was modified.

## Scientific limitation

This repair validates reset-time geometry and candidate availability only. It does
not establish policy quality or episode-level performance. The original seven
starvation geometries remain preserved in TASK-016/TASK-016A evidence.

Companion JSON canonical SHA-256: `38322d2845b2c446298cd1b0b4c429301dbf5b28d593468b7374272aff6445b6`
