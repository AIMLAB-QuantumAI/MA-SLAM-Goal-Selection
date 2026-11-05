# Recursive source snapshot for prepared external-map runs

## Change

Newly prepared runs now record a deterministic, sorted, de-duplicated source manifest containing the existing root Python files, planner Python files, and external-map launcher, plus every project-owned Python module below `sim2d/` and JSON schema file below `sim2d/`. Cache, generated output, bytecode, and `environment/` paths are excluded.

Prepared-run validation hashes exactly the source entries already recorded in `external_run.json`. It does not recollect sources or rewrite old manifests. A nested dependency changed after preparation therefore blocks launch for new runs, while old runs retain their original recorded provenance and validation scope.

## Evidence boundary

This change captures project source identity only. It makes no claim that network profiles, communication topology, transport configuration, or external-map training are ready, and it does not change training, simulation, evaluation, or optimizer behavior.

Focused acceptance tests use an isolated temporary source tree, mocked preflight, and a mocked trainer entry point. They cover recursive capture, root/planner/launcher preservation, JSON schema inclusion, exclusions, ordering, legacy-manifest semantics, and mutation rejection before trainer entry or output creation.
