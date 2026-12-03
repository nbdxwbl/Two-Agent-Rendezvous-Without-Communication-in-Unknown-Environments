# 2026-11-23 Optimization batch 5: history memory and result I/O

## Scope

This batch optimizes the summary-only/streaming execution path and batch result
indexing. It does not change algorithm decisions, movement resolution,
rendezvous checks, map knowledge, or the contents of recorded step records.
Away remains retired and receives no dedicated changes.

## Changes

### 1. Sparse historical count indexes

`Agent` previously stored `_known_count_by_step` and
`_visited_count_by_step` as dictionaries with one entry for every observation
step. The count usually remains unchanged during waits or repeated movement
inside already-known/visited cells.

The new `StepCountIndex` stores only count-change points. Snapshot length
queries use binary search to obtain the last count at or before the requested
step. Existing snapshot semantics remain time-bounded, and snapshot constructors
continue to accept legacy dictionaries.

### 2. Compact history in `retain_history=False` mode

The default `retain_history=True` behavior remains unchanged: the public agent
trajectory is still a Python list, and observation/action/blocked-action
histories are retained.

When `retain_history=False`, trajectory coordinates are stored in a packed
signed-64-bit array through `PackedTrajectory`. It retains append, indexing,
slicing, iteration, and length semantics needed by the simulator and
read-only trajectory snapshots. Frequently revisited cells also migrate their
visit-count event series to `PackedVisitEvents` after eight events; low-frequency
cells keep the simpler list representation.

`TrajectorySnapshot.__getitem__` now indexes the backing sequence directly
instead of materializing the entire prefix for a single index access.

### 3. Buffered recorder writes

`SimulationRecorder` buffers up to `flush_every_steps` JSONL records and CSV
rows. It writes JSONL with `writelines` and CSV with `writerows` at each flush
boundary. Finalize and abort both flush any partial tail. The `steps_written`
count still counts accepted records, including records not yet flushed to disk.

The serialized JSONL and CSV contents are unchanged.

### 4. Deferred batch experiment index updates

`SimulationRunManager.defer_index_updates()` is a context manager for batch
execution. Per-run `experiment_metadata.json`, step logs, summaries, and batch
CSV rows are still written as each case completes. Only the derived
`experiment_index.json` and `experiment_index.csv` updates are deferred; the
index is rebuilt once from authoritative per-run metadata when the batch exits.

The batch runner enters this context for each distinct result root used by the
expanded cases. A pending marker makes interrupted batches recoverable: the
next index search rebuilds the index and clears the marker under the same file
lock. Ordinary single-run execution keeps the previous immediate-index-update
behavior.

## Validation

### Correctness

- Summary-only packed trajectory preserves sequence values and historical
  trajectory snapshots.
- Sparse count indexes preserve historical known-cell and visited-cell counts
  across repeated waits and revisits.
- Visit-count snapshots remain time-consistent after event storage migrates to
  packed arrays.
- Recorder finalize and abort flush partial buffers.
- An integration test confirms a one-case batch performs one index rebuild
  instead of per-run start/finalize rewrites.
- Deferred-index recovery is tested for normal exit, Python exception, and a
  stale marker left by an interrupted process.
- A deterministic 17-step recording comparison produced identical SHA-256
  hashes for both `steps.jsonl` and `trajectory.csv` before and after buffering.

### Performance measurements

Measurements were taken in the same local Python environment and are
microbenchmarks, not universal speedup guarantees.

| Workload | Baseline | Batch 5 | Result |
|---|---:|---:|---:|
| 30,000 summary-only wait steps, traced retained memory | 6,867,050 B | 1,185,002 B | 82.7% lower |
| 30,000 summary-only back-and-forth steps, traced retained memory | 9,480,440 B | 1,161,912 B | 87.7% lower |
| 80 synthetic runs, normal index upserts (median of 3) | 1.015 s | 1.015 s | Reference |
| 80 synthetic runs, deferred index rebuild (median of 3) | — | 0.294 s | 3.45x vs same-version normal upserts |
| 5,000-step recorder run (median of 3) | 0.551 s | 0.462 s | 16.2% lower elapsed time |

The index benchmark compares the same batch-5 implementation with and without
deferred indexing. The recorder timing is subject to filesystem and runtime
noise; the stronger invariant is that serialized step and trajectory files
have identical hashes.

### Test suite

The full suite reports **357 passed / 226 failed**. The 226 failing test IDs
are exactly the same as the batch-1 baseline; there are no new failures. The
pre-existing failures concern stale test contracts and previously documented
algorithm/test semantic mismatches, not this batch's history or I/O changes.

## Files changed

- `simulation/agent.py`
- `simulation/snapshots.py`
- `simulation/recorder.py`
- `experiments/run_manager.py`
- `tools/batch_experiment_manager.py`
- `tests/test_batch5_history_and_io.py` (new)
- `tests/test_batch_index_defer.py` (new)
- `README.md`
- `README_CN.md`

## Compatibility boundaries

- `retain_history=True` retains the existing list trajectory and full in-memory
  histories.
- `retain_history=False` exposes `Agent.trajectory` as a compact appendable
  sequence rather than a Python list; sequence operations used by the simulator
  and observation snapshots are preserved.
- The step JSONL schema, trajectory CSV schema, row order, and field values are
  unchanged.
- Batch index searches during an active deferred-index context are allowed;
  they rebuild the index from current metadata and resume normal incremental
  indexing. The batch's final rebuild remains safe.
- Away is not modified.
