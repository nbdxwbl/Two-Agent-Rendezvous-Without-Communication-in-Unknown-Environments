# Dual-Agent Rendezvous in Unknown Environments

A grid-based simulator for two agents that rendezvous using independent local observations and private exploration histories, without communication.

## Algorithms

| Config name | Policy | Direction / configuration |
|---|---|---|
| `dfs` | Original left/right-priority depth-first search | `handedness` |
| `short_dfs` | DFS with shortest-path return to pending branches and known frontiers | `handedness` |
| `cut_dfs` | `short_dfs` + strict enclosed-region pruning + shortest known-map evacuation | `handedness` |
| `FBE-BT` | Frontier exploration and trace-decay backtracking (v2.0 target persistence) | `meters_per_cell` (1.5) |
| `edge` | `cut_dfs` + BFS approach to the flood-derived outer-face walk + hand-following fallback | `handedness` |
| `explore_edge` | `edge` + open-space straight continuation + explored-area boundary following | `handedness` |
| `away` | `explore_edge` + per-decision front/left/right row counts; fewer previously explored FREE cells outrank more, equal minimum counts use ExploreEdge; BFS backtracking/evacuation and Edge perimeter fallback bypass Away detection | `handedness` |
| `bfs` | Left/right-priority breadth-first exploration | `handedness` |
| `greedy` | Greedy nearest-frontier search | `handedness` |
| `info` | Information-gain-per-cost frontier search; scores the number of adjacent UNKNOWN cells against known-map travel distance, then falls back to remaining unvisited known-free cells | `handedness` |
| `lat` | Bounded beam search over short frontier sequences; minimizes predicted first-arrival latency of candidate frontiers | `handedness`; optional `lookahead`, `beam_width`, `candidate_limit` |
| `god` | Full-information centralized BFS oracle | Both agents must use it |
| `random` | Random walk | — |
| `demo` | Fixed-action test policy | `action` required |
| `wait` | Stationary policy | — |

Left/right result labels use uppercase suffixes, e.g. `edge_L__edge_R`. Each directional agent samples its initial heading from its own algorithm seed: A uses `simulation.algorithm_seed`, and B uses that seed plus one. The realized A/B heading pair is recorded in result folders.

## Run

```bash
python -m examples.run_experiment --config configs/experiments/dfs_dual_left_right.json
python -m examples.run_experiment --config configs/experiments/dfs_shortest_backtracking_dual_left_right.json
python -m examples.run_experiment --config configs/experiments/cut_dfs_dual_left_right.json
python -m examples.run_experiment --config configs/experiments/edge_dual_left_right.json
python -m examples.run_experiment --config configs/experiments/explore_edge_dual_left_right.json
python -m examples.run_experiment --config configs/experiments/away_dual_left_right.json
python -m examples.run_experiment --config configs/experiments/greedy_L_vs_wait.json
python -m examples.run_experiment --config configs/experiments/info_L_vs_wait.json
python -m examples.run_experiment --config configs/experiments/lat_L_vs_wait.json
python -m tools.batch_experiment_manager --config configs/batches/waiting_for_mom_frontier_comparison.json
python -m examples.run_experiment --config configs/experiments/away_random_medium_48_seed2026.json
python -m examples.run_experiment --config configs/experiments/explore_edge_random_low_32_seed2028.json
python -m examples.run_experiment --config configs/experiments/explore_edge_random_low_32_seed2026.json
python -m tools.batch_experiment_manager --config configs/batches/example_batch.json
python -m tools.verification_batch_manager --config configs/batches/all_maps_verification.json --list-only
python -m tools.verification_batch_manager --config configs/batches/all_maps_verification.json
```

Single-run profiles are in `configs/experiments/`; batch profiles are in `configs/batches/`. The complete field reference and consolidated algorithm descriptions are in [`configs/README_CONFIG_CN.md`](configs/README_CONFIG_CN.md). The Edge rename and perimeter fallback are documented in [`docs/edge_refactor_validation.md`](docs/edge_refactor_validation.md); the CutDFS/Edge backtracking-parity correction is recorded in [`docs/edge_backtracking_parity_correction.md`](docs/edge_backtracking_parity_correction.md).

## Maps and MovingAI benchmarks

The project includes 51 original MovingAI 512x512 maps (18 Maze, 21 Random, 12 Rooms), plus nine derived 32x32 to 64x64 research maps. Select an original map with `map.source: "movingai"`, its family in `map.category`, and the exact filename in `map.map_name`.

- Single-map example: `configs/experiments/movingai_source_map_example.json`.
- Full 51-original-map batch: `configs/batches/movingai_source_maps.json`; this regular batch stores a per-run result directory.
- Lightweight all-map verification: `configs/batches/all_maps_verification.json`; it selects all 60 active registry maps (51 original maps plus nine derived research maps; three archived references are excluded), runs in memory, and writes only a final per-case CSV plus aggregate JSON to `results/verification/`. The current profile uses ExploreEdge right-priority A / left-priority B. The verification CSV uses the exact same 51-column schema as the regular batch summary; only the output folder differs.
- The existing `configs/batches/example_batch.json` remains the nine-derived-map quick batch.

```bash
# Run one original MovingAI map
python -m examples.run_experiment --config configs/experiments/movingai_source_map_example.json

# Preview the 51-map batch without running simulations
python -m tools.batch_experiment_manager --config configs/batches/movingai_source_maps.json --list-only

# Preview the lightweight all-active-map verification batch
python -m tools.verification_batch_manager --config configs/batches/all_maps_verification.json --list-only

# Run all active maps; final CSV and aggregate JSON are written to results/verification/
python -m tools.verification_batch_manager --config configs/batches/all_maps_verification.json
```

Map naming patterns, symbol semantics, checksums, connectivity statistics, and source attribution are documented in [`maps/README_CN.md`](maps/README_CN.md).

## Information and movement model

- Each agent receives only its own five-cell cross observation and private history. Agents do not exchange position, map, trajectory, search stack, pruning state, or plans. Cell states are UNKNOWN, FREE and OBSTACLE only; sensed map limits are ordinary OBSTACLE cells.
- The environment is unknown to the policies. BFS routes used by `short_dfs`, `cut_dfs`, `edge`, `explore_edge`, and `away` are computed only on that agent's already-known traversable cells.
- Movement is four-neighbor. Rendezvous includes same-cell, orthogonal-neighbor, and unoccluded diagonal pairs; both orthogonal side cells must be traversable for diagonal success.
- `cut_dfs` prunes zero-liberty regions enclosed by cumulative observed FREE cells and walls, using one exterior flood. Trajectory loops are not a separate rule. Known-FREE pruned cells remain traversable for BFS.
- `edge` inherits CutDFS exploration unchanged. On completion, exterior flood fill of the private known-FREE graph identifies an outer-face walk; walls and unknown space admit water in this perimeter flood. BFS approaches the nearest walk cell, then the agent circulates according to handedness. No boundary marker, true-map dimensions or peer state is used.
- `explore_edge` is a separate subclass of `edge`. It preserves the two local exploration rules: continue straight through open space while the forward cell is known FREE and outside the previously explored footprint; when the forward cell meets the previous known-FREE footprint, follow that footprint's spatial boundary rather than the ordered movement trajectory. Stale boundary-following state is cleared when neither forward nor configured hand-side contact remains. No information-gain ranking is used. Once the base exploration returns `WAIT`, it inherits `edge`'s perimeter fallback. All known walls in its eight-neighborhood end open-space cruising, with no special map-limit exception.
- `away` v3.3 is a separate subclass of `explore_edge`. At every normal local exploration decision it counts previously explored FREE cells in the front ray and the complete parallel rows one cell to the left/right; side rows include cells behind the agent. Among legal forward/left/right candidates, fewer explored cells means higher priority. Only candidates tied for the minimum count are passed to `explore_edge` for its original tie-breaking. Initial straight/wall-alignment moves yield only when a legal side lane has fewer explored cells. Active BFS stack/frontier/evacuation routes and the Edge perimeter fallback run without Away detection; detection resumes immediately at the BFS target branch point. Dead ends retain CutDFS shortest-known-map backtracking and corners select only legal directions.
- Opposite hands traverse a common closed outer-face walk in reverse directions, including repeated cells at narrow branches. The rendezvous guarantee requires both agents to enter the same outer walk.
- `god` reads the complete map and is an oracle upper-bound reference, not a no-communication policy.

## Results

`results/experiments/<algorithm_pair>/<map>/<experiment>/<run_id>/` stores each run independently. The actual A/B initial-heading pair remains recorded in run metadata and the result index, but no longer creates a directory level. Batch CSV summaries are written to `results/batch_summaries/`.

Lightweight all-map verification writes only final summaries to `results/verification/`; it creates no per-run directories, step logs, trajectory CSVs, scenario files, or map snapshots. The regular batch runner keeps its existing per-run persistence behavior. Batch/project names and per-case experiment folder names are derived automatically from the expanded map, algorithm, seed, and simulation parameters; no manual batch label is required.

Result-index locking, atomic replacement retries, and recovery from transient Windows file locks are documented in [`docs/batch_experiment_manager.md`](docs/batch_experiment_manager.md#result-index-concurrency-and-windows-file-locks).

## Edge long-run perimeter cruise optimization (2026-11-22)

Edge's fallback cruise previously rebuilt the full exterior flood and traced the complete outer-face state cycle whenever a newly observed FREE cell changed the private map. The connected production path now uses the proven four-connectivity invariant to select the first row-major FREE cell directly (it is necessarily exposed to the padded exterior), skips the repeated global exterior flood, and traces the deterministic state orbit in a Numba-compiled loop. Generation-stamped reusable arrays and output buffers avoid repeated large clears and Python tuple/dictionary construction. The exterior set remains available as a lazy diagnostic view. Arbitrary disconnected external snapshots retain the exact component-label/flood path; pure-Python tracing remains as a fallback when Numba is unavailable.

On `random512-25-1.map`, with starts `(73,240)` / `(450,295)`, opposite hands, one real CutDFS decision to initialize the inherited cache, then forced fallback cruise, Edge completed the same 2,689 rounds in 0.567 s versus 26.411 s (about **46.6x**); the joint action/position/status SHA-256 was identical. ExploreEdge completed the same stress test in 0.565 s versus 26.627 s (about **47.1x**), also with an identical trace digest. These are isolated fallback-cruise stress results, not full-algorithm overall speedup claims. Five new tests were added; 76 related Edge/ExploreEdge tests passed, while three existing failures were reproduced in the pre-change baseline. The full suite reports 311 passed / 226 failed; the 226 failing test names are identical to the pre-change package (306 passed).

Numba is now included in `requirements.txt`; run `pip install -r requirements.txt` after updating the environment. The first call incurs one JIT compilation cost; subsequent calls reuse the compiled cache. See [`docs/performance_optimization_edge_longrun.md`](docs/performance_optimization_edge_longrun.md).

## Runtime performance optimization

CutDFS, ExploreEdge, Away, and the summary-only Simulator path now use incremental private-map caches, avoid redundant flood fills on visited-only changes, use row-interval connectivity for sparse observed footprints, maintain row/column indexes for Away lane counts, and skip unused per-step `StepRecord` objects in summary-only runs. Direction priorities, path selection, pruning semantics, and rendezvous checks remain unchanged.

Three 512x512 MovingAI 1,000-step paired benchmarks improved by approximately 8.4x–10.4x. All 150 paired Edge/ExploreEdge/CutDFS/DFS/BFS behavior cases and 30 Away behavior cases matched the pre-optimization traces and summaries. See [`docs/performance_optimization.md`](docs/performance_optimization.md) for methods, constraints, and test results. Phase 1 also optimized Greedy/Info on large maps (42.1x/107.6x in a paired 2,000-step benchmark); see [`docs/performance_optimization_phase1.md`](docs/performance_optimization_phase1.md).

A focused CutDFS pass on 2026-11-22 achieved 7.52x on a 2,000-step `random512-25-1.map` benchmark and reduced full topology scans by approximately 93.4%. Three additional 512x512 map structures improved by 3.41x–8.97x. The optimization uses a conservative local detour proof for four-connected UNKNOWN components; pruning sets and step-by-step traces matched the Phase 1 baseline. This pass changed CutDFS only; the Edge/ExploreEdge inheritance path was subsequently optimized separately. See [`docs/performance_optimization_cut.md`](docs/performance_optimization_cut.md).
A follow-up Edge/ExploreEdge inheritance pass reuses CutDFS’s private FREE set after exploration, uses the four-connected local-observation invariant to skip redundant component labeling, builds the perimeter raster in one coordinate pass, removes a duplicate wall-contact check, and gives ExploreEdge one reference-scoped cache epoch per immutable observation. On the same 512x512 map and 2,000-step normal-exploration benchmark, the original-to-current speedups were approximately 7.58x for CutDFS, 6.78x for Edge, and 6.88x for ExploreEdge, confirming that Edge inherits the CutDFS fast exploration path. The first perimeter-build microbenchmark improved by about 4.13x with an identical perimeter digest. The earlier 2.63x/2.54x figures describe a forced-fallback-only test, not full-algorithm speedups. See [`docs/performance_optimization_edge_inheritance.md`](docs/performance_optimization_edge_inheritance.md).


### Info worst-case performance fix (2026-11-22)

The Info policy now incrementally maintains its unvisited Frontier candidates and searches only the nearest representative of each information-gain class (1–4), with a strict admissible score bound. On `maze512-16-3.map`, dual Info completed the full `2n` simulation in 208,623 steps and about 21.91 seconds, reaching `success_adjacent`. Step-by-step traces matched the pre-fix version on 30 paired random-map cases. See [`docs/info_worst_case_fix.md`](docs/info_worst_case_fix.md).

## 2026-11-23 DFS stack and Cut route-BFS optimization

A further shared-base optimization targets CutDFS, Edge, and ExploreEdge. The
ordered DFS stack remains canonical, with a synchronized O(1) position-to-index
map for common stack reconciliation and backtracking. CutDFS marks the
observation step already reconciled before pruning to avoid duplicate inherited
pending reconciliation. Its shortest-route replanning frequency and tie rules
are preserved; the BFS implementation is accelerated with an incrementally
maintained private known-FREE raster, reusable work buffers, and an exact
Numba FIFO BFS using the original heading/handedness neighbor order. A pure
Python fallback remains available.

On `maze512-16-3.map`, starts `(199,370)` / `(467,69)`, right/left handedness,
seed 2026, and a 20,000-round Summary test, CutDFS/ CutDFS improved from 31.476 s
to 5.698 s (5.52x), and Edge/Edge improved from 29.564 s to 5.581 s (5.30x).
A separate Edge/Edge run completed rendezvous at round 48,747 in 18.436 s, with
Agent A entering Edge fallback. This was not a full-length baseline comparison.
10,000-round CutDFS and Edge trajectory hashes matched baseline exactly; 80
random path comparisons matched the reference BFS. Full-suite results were
226 failed / 316 passed versus baseline 226 failed / 311 passed, with the same
set of pre-existing failing test names. See
[`docs/performance_optimization_dfs_stack_routes.md`](docs/performance_optimization_dfs_stack_routes.md).

## 2026-11-23 Optimization batch 1: environment and test infrastructure

The first batch is infrastructure-only and does not change DFS/CutDFS/Edge/ExploreEdge decision behavior. NumPy, SciPy, and Numba imports are now isolated in Edge and CutDFS so a missing optional SciPy installation no longer disables NumPy/Numba acceleration. A root `pytest.ini` configures both `tests/` and `maps/tests/`, and a subprocess regression test simulates SciPy absence. SciPy remains optional. Away is considered a retired proposal and was not modified.

Validation: 543 tests collect successfully; 27 dependency/Edge/CutDFS/map-focused tests pass; the selected core regression set reports 111 passed and one obsolete trajectory assertion deselected. At the batch-1 checkpoint, the full suite reported 317 passed / 226 failed, mostly due to stale test contracts that target removed APIs or older algorithm semantics. See [`docs/optimization_batch1_p0.md`](docs/optimization_batch1_p0.md).

## 2026-11-23 Optimization batch 2: Edge outer-face state maintenance

This batch targets Edge's perimeter fallback and its inherited ExploreEdge path. Away is treated as a retired proposal and `away.py` was not modified. Edge now keeps a heading-aware re-entry index for repeated coordinates, stores Numba trace states in raster-local coordinates, grows trace buffers on demand up to the `4|FREE|` bound, and geometrically expands the FREE raster. For connected production deltas with unchanged raster bounds, it compares only old trace states adjacent to newly FREE cells: unchanged successor transitions reuse the old orbit, while changed transitions trigger a suffix-only retrace from the earliest affected state. Canonical-seed changes, raster resizing, removals, unproven connectivity, and unsupported fallback paths still use a complete rebuild.

Validation: 89 focused Edge/ExploreEdge tests passed with three legacy interface/trajectory tests deselected; 150 paired random-map traces and 800 sequential incremental-update comparisons matched full-rebuild references exactly. A 30,000-round `maze512-16-3.map` comparison produced an identical action/position/status digest. In the 50,000-round diagnostic, trace-state buffer capacity fell from 335,800 to 83,950 (75% lower), and 288,287,248 successor-selection checks were avoided by prefix preservation. Wall-clock variance was too high to claim a fixed overall speedup. The full suite reports 330 passed / 226 failed; the 226 failing test names exactly match the original uploaded baseline. See [`docs/optimization_batch2_edge.md`](docs/optimization_batch2_edge.md).

## 2026-11-23 Optimization batch 3: CutDFS route-cache invalidation

CutDFS now tracks `known_free_version` separately from `known_map_version`.
Pruning/topology detection continues to use the full map version, while route
BFS cache invalidation uses the known-FREE graph version. An obstacle-only
observation therefore no longer forces a route replan; a newly discovered FREE
cell still does. Legacy `AgentObservation` callers fall back to the old map
version. The four-element Numba BFS direction arrays are cached per heading.

Validation: 25 focused Agent/CutDFS tests passed. The 15,000-round
`maze512-16-3.map` trace digest and 30 seeded random-map trace digests matched
the batch-1 baseline exactly. One obstacle-only replan was skipped in the
30-map sample; the measured timing difference was small and is not a universal
speedup claim. The full suite reports 337 passed / 226 failed, with exactly the
same 226 failing test IDs as the batch-1 baseline. See
[`docs/optimization_batch3_cut_route_cache.md`](docs/optimization_batch3_cut_route_cache.md).

## 2026-11-23 Optimization batch 4: simulation and map-data reuse

This batch reduces repeated map loading, component scans, fingerprinting, and
Simulator initialization in multi-case experiments. `MapRegistry` now has a
four-entry LRU cache keyed by file identity and modification metadata; a map
checksum is checked on first load and after cache invalidation. The default
`load()` behavior remains an independent writable copy. The verification
batch runner explicitly uses `load(copy=False)` to reuse a bytes-backed
immutable map snapshot.

Immutable `GridMap` instances cache compact `int32` component labels and
BFS-ordered flat cell-index arrays, plus the normalized map fingerprint.
Seeded start sampling converts only selected indices to coordinates while
preserving the legacy component order, within-component BFS order, and NumPy
RNG calls. Mutable maps keep live connectivity checks. Simulator creates one
immutable bytes-backed snapshot for mutable inputs, or shares a registry map's
immutable grid/component cache while copying metadata. Agent trajectory and
snapshot retention semantics were intentionally left unchanged because
policies and pruning may depend on those histories. Away remains retired and
was not modified.

On repeated same-map `maze512-16-3.map` microbenchmarks with warmed caches, 12
registry loads fell from 42.0 ms to 0.7 ms; 12 same-component start samples
fell from 4.970 s to 0.9 ms; and five Simulator initializations fell from
3.586 s to 1.2 ms. These are repeated-initialization microbenchmarks, not
whole-algorithm exploration speedup claims. Cold component construction is
similar to baseline; the main benefit is reuse across subsequent cases.

Validation: all 60 active registry maps passed checksum and dimension checks;
20 seeded start pairs on `maze512-16-3.map` exactly matched the legacy sampler;
eight new map-cache tests were added. The focused map/Simulator/scenario/
verification set reports 53 passed and one known pre-existing batch-name
assertion failure. The full suite reports 344 passed / 226 failed, and the 226
failing test IDs exactly match the batch-1 baseline (zero new failures). See
[`docs/optimization_batch4_simulation_map_cache.md`](docs/optimization_batch4_simulation_map_cache.md).


## 2026-11-23 Optimization batch 5: history memory and result I/O

This batch optimizes simulation history memory and batch result indexing. It does not change policy decisions, movement resolution, rendezvous checks, or the serialized step-record schema. The default `retain_history=True` behavior is unchanged. In `retain_history=False` summary/streaming mode, coordinates are stored in `PackedTrajectory`; frequently revisited cells migrate their visit-count events to `PackedVisitEvents`. Per-step known/visited count dictionaries are replaced by `StepCountIndex`, which stores only count-change points while preserving time-bounded snapshot semantics.

`SimulationRecorder` now batches JSONL and CSV writes at `flush_every_steps` boundaries and flushes partial tails on finalize or abort. The serialized fields and row order are unchanged. `SimulationRunManager.defer_index_updates()` lets the batch runner skip full JSON/CSV index rewrites at each run start and finish, then rebuild each distinct result-root index once from authoritative per-run metadata. Per-run metadata, step logs, summaries, and batch CSV rows remain written as cases complete. A pending marker allows the next index search to recover an index after a hard interruption. Ordinary single-run execution retains immediate index updates.

Microbenchmarks: traced retained memory for 30,000 summary-only wait steps fell from 6,867,050 B to 1,185,002 B (82.7% lower); a 30,000-step back-and-forth workload fell from 9,480,440 B to 1,161,912 B (87.7% lower). For 80 synthetic runs, normal index upserts took a three-run median of 1.015 s versus 0.294 s with deferred indexing (3.45x). A 5,000-step recorder run fell from a three-run median of 0.551 s to 0.462 s. Deterministic output comparison confirmed identical SHA-256 hashes for `steps.jsonl` and `trajectory.csv`. These are local microbenchmarks, not universal speedup guarantees.

The full suite reports 357 passed / 226 failed; the 226 failing test IDs exactly match the batch-1 baseline, with no new failures. Away remains retired and was not modified. See [`docs/optimization_batch5_history_and_result_io.md`](docs/optimization_batch5_history_and_result_io.md).

## 2026-11-23 Optimization batch 6: final integration and regression closure

The final integration keeps batches 1-5 and closes the legacy test-contract gaps. Away remains retired and `algorithms/away.py` is byte-for-byte unchanged. The only runtime algorithm change in this batch is in `algorithms/edge.py`: the Numba outer-face state buffer now starts from a raster-perimeter estimate `2 * (height + width)` instead of allocating `|FREE|` states up front. The existing geometric growth and `4|FREE|` theoretical bound remain, so maze-like contours that exceed the estimate still grow safely. The state-transition rule and movement behavior are unchanged.

On warmed dense open rasters, buffer capacities for 512, 1024, and 2048 maps were 2,048, 4,096, and 8,192 states, versus the previous area-sized capacities of 262,144, 1,048,576, and 4,194,304. Requested state-buffer capacity fell by 99.22%, 99.61%, and 99.80%. The remaining generation/index scratch arrays still consume about `40 * H * W` bytes; on a 2048 x 2048 synthetic raster this is about 160 MiB, and measured process peak RSS was about 340.8 MiB. This is a state-buffer allocation reduction, not a claim of equivalent total-RSS reduction. A 40 x 40 snake-shaped tree verified geometric growth beyond the perimeter estimate and exact equality with the Python reference orbit.

The 226 pre-existing baseline test failures were reconciled with the current supported API and documented semantics, rather than skipped or hidden: DFS-family tests now use the existing deterministic heading seed helper; obsolete Edge candidate-graph assertions were replaced by directed state-orbit assertions; legacy `BOUNDARY` serialization is checked through normalization to `OBSTACLE`; an unreproducible historical uploaded-prefix assertion was replaced by a deterministic 80-step legal simulator replay; CutDFS tests now distinguish physical cell state from the `PRUNED` exploration label and preserve known-FREE pruned cells as BFS transit; stale config/version expectations were updated to the current implementation.

Final validation: **586 passed, 0 failed, 1 intentional warning**. The warning is generated by a test that simulates a locked result-index file and verifies recoverability. `compileall` passed. In 150 seeded random-map paired runs (30 seeds each for Edge, ExploreEdge, CutDFS, DFS, and BFS), step-record SHA-256 digests, statuses, step counts, and agent summary metrics matched the original uploaded baseline in all cases. Some optimized policy configuration hashes differ because the current metadata exposes additional cache/performance counters; movement traces do not differ.

A 512 x 512 `maze512-16-3.map` long-run diagnostic at starts `(199, 370)` and `(467, 69)` produced: at 20,000 rounds, Edge and CutDFS both timed out at 8.616 s and 9.431 s respectively, before Edge entered fallback; at a 50,000-round cap, Edge/Edge met at round 48,747 in 25.289 s, with A in Edge fallback and B still in CutDFS exploration, while CutDFS/CutDFS reached 50,000 rounds without meeting in 15.105 s. These are single-run diagnostics, not a controlled overall speedup claim; Edge's additional fallback cost remains measurable.

See [`docs/optimization_batch6_final_integration.md`](docs/optimization_batch6_final_integration.md) for detailed validation, large-raster memory measurements, and remaining limitations.

The scope, final validation, compatibility boundaries, and remaining limitations of all six batches are summarized in [`docs/optimization_all_batches_summary.md`](docs/optimization_all_batches_summary.md).
