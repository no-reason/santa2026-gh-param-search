# Santa 2026 GitHub Actions parameter-matrix search

This repository runs a long parameter-matrix search from a hash-pinned current
best submission. It uses GitHub Actions' 40 parallel public runners × 4 workers
= 160 vCPU. Each matrix cell runs two different C++ search drivers:

- `polish`: Rudolph ruin-and-recreate over all target dependencies
- `repair_group`: grouped target repair, including cyclic group index coverage

All candidates are strictly replayed by `code/rudolph/verify.py`; only strict
improvements are accepted. The final `merge` job re-verifies the entire merged
1000-row candidate and uploads `candidate_next.csv` plus `merge_report.json`.

## Fixed inputs

- `baseline.csv` sha256: `069e129cb7685e5937c34d20e13a9ed9be5f52b348b05a173d3cc7b717c2238b`
- `data/puzzles.csv` sha256: `b0c70d849eca078a0e1cf9a4f7b47fd40b7435663f6f84de6725f84724500428`

Local replay score of the baseline is **125182**.

## Trigger

The workflow is manual only:

1. GitHub repo page → Actions → `santa-param-search`
2. Click `Run workflow`
3. `hours` input: max 6; internally capped at 5.75h to leave time for artifact upload.

## What the matrix does

- 40 matrix cells / 40 runners.
- 4 workers per cell using deterministic `--worker-index` sharding.
- Parameters vary beam width, alpha, done/recent leaves, small-N, rounds,
  pair rounds, repair group size, repair group index, and random/hardest/longest
  puzzle pools.
- Deterministic parameter perturbations happen every 5–30 rounds per worker.

## Outputs

- Per-shard artifacts: `artifacts/shard-XX/worker_N.csv` and `.json`
- Final artifact: `final-candidate` containing:
  - `candidate_next.csv` — merged 1000-row candidate
  - `merge_report.json` — strict wins, invalid rows, score, sha256

Do not submit automatically. Download `candidate_next.csv`, verify locally, and
only submit if `merge_report.json` reports a strictly lower score than 125182.
