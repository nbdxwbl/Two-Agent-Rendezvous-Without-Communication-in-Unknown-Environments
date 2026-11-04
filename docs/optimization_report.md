# Core Optimization and Validation Report

## Changes

1. Replaced per-step full sorting/copying of private map, visited cells, visit counts, and trajectories with immutable step-bounded views. Public `AgentObservation` properties still return the original tuple/dictionary-style values when explicitly requested; built-in policies use constant-time lookup methods.
2. Replaced repeated BFS path searches on an unchanged private map with a cached reverse-BFS distance field. The cache is invalidated when the queue target or known-map version changes. Direction-priority path tie-breaking was checked against a forward-BFS reference.
3. Reduced connected-component initialization from repeated traversals to one traversal when both starts share a component, and removed redundant status reachability traversal.
4. Changed recording to keep JSONL/CSV handles open, use compact JSONL, periodically flush, and write trajectory rows incrementally.
5. Added `retain_history=False` for the production runner. The recorder remains the authoritative complete history; direct `Simulator` callers retain in-memory history by default.
6. Reused seeded/manual scenarios and their map fingerprint; avoided repeated scenario sampling and index rebuilding for the same initial conditions.
7. Reorganized results by algorithm pair/map/experiment/unique run ID, added a config snapshot, and changed index maintenance from full directory scans to incremental upserts.
8. Removed GIF export/replay code, Pillow dependency, empty placeholder modules, and hard-coded legacy map demos. Kept the optional live debug view.

## Synthetic benchmark

The following timings compare the original uploaded core with the optimized core on the same synthetic open grid using the same temporary map API fixture. They are CPU timings in the development container, not a measurement on the user's RTX 4060 or the omitted original map implementation.

| Grid | Algorithm | Steps | Original | Optimized | Approx. speedup |
|---|---|---:|---:|---:|---:|
| 20 x 20 | BFS | 800 | 1.093 s | 0.087 s | 12.5x |
| 30 x 30 | BFS | 1,800 | 7.967 s | 0.133 s | 59.8x |
| 20 x 20 | DFS | 20 | 0.0028 s | 0.0010 s | 2.8x |
| 30 x 30 | DFS | 30 | 0.0048 s | 0.0014 s | 3.4x |

The BFS run in these open-grid cases reached the configured time limit; the comparison is for equal step counts, not a claim of rendezvous success. Small-grid trajectory digests for BFS, DFS, and Random Walk were identical between the original and optimized versions in the checked cases.

## Automated validation

- `python -m compileall -q .`: passed.
- Core test suite: 96 passed using a temporary test-only map API fixture and a temporary 3x3 ring map, because the uploaded archive intentionally omitted the original `maps/` package and benchmark map files.
- All seven supplied experiment JSON profiles passed the updated configuration validator.
- A generated-map end-to-end smoke run completed twice. Both executions reused the same seeded scenario, created different unique run folders, wrote all six expected result files, and updated the experiment index.

## Validation limitation

The original `maps/` implementation and benchmark map data were not included in `core_codes.zip`. Therefore this delivery does not claim a full end-to-end benchmark on the user's actual 512 x 512 benchmark map. Restore the original `maps/` folder unchanged, then run the full tests and benchmark the same profile before/after on the local machine.
