# Batch Experiment Manager

## Purpose

A small, sequential batch launcher that reuses `examples.run_experiment.run_from_config`. It does not alter simulation algorithms or the single-run recorder. It creates one summary CSV per batch under `results/batch_summaries/`. The same CSV is opened at batch start and receives one row after each completed case; after the batch ends, its status and finish time are finalized in place.

The CSV filename is generated from the fully expanded experiment cases. Its readable parts identify the algorithm pair(s), map set, start-seed and algorithm-seed ranges, step limit(s), and case count; a timestamp and parameter fingerprint distinguish individual batch executions. The output remains a CSV file.

## Commands

```powershell
# Expand and inspect the planned cases only
python -m tools.batch_experiment_manager --config configs/batches/example_batch.json --list-only

# Run the batch
python -m tools.batch_experiment_manager --config configs/batches/example_batch.json

# Preview duplicate batch summaries
python -m tools.deduplicate_results --summaries

# Delete duplicate summaries after interactive confirmation
python -m tools.deduplicate_results --summaries --apply

# Non-interactive cleanup (use only after reviewing preview)
python -m tools.deduplicate_results --summaries --apply --yes
```

## Summary columns

The CSV includes batch identity, execution-level batch status and counts, per-case execution status, run ID, map source/category/name/dimensions, free-cell count and effective blocked ratio, both algorithms and their directional settings, start and algorithm seeds, actual start coordinates, initial distance, common-component size `N`, `2N`, maximum steps, actual steps, `steps/(2N)` and percentage, terminal simulation status, simulation success, final distance, elapsed seconds, start/end timestamps, result directory and error text. Batch-level columns repeat the total simulation successes, simulation failures, unknown outcomes, execution errors, and success rate among runs with a known simulation outcome.

`steps/(2N)` is a normalized descriptive value, not a new stopping rule. When `max_steps="2n"`, the run's `2N` should match its maximum step limit. For fixed maximum steps, the ratio still uses the actual common-component size `N`.

## Duplicate summary policy

Each row carries a `batch_fingerprint` computed from the sorted, fully expanded per-case JSON configurations. The summary also stores the actual map fingerprint for every successful run. The summary dedup mode only deletes a later CSV when:

1. the batch fingerprints match;
2. both summaries are complete (`batch_status=completed`);
3. the stable outcome columns also match after ignoring timestamps, runtime, run IDs and paths.

If the parameters match but results differ, both CSVs are kept and reported as a conflict. Failed/incomplete batches are never deleted automatically. This is intentionally conservative so a potentially meaningful non-deterministic outcome is not lost.

## Performance and resume

No checkpoint/resume state is written. Batch cases run serially and use the existing single-run code. The single requested summary CSV is appended after each completed case, outside the simulator step loop; there is no per-step overhead. No checkpoint or resume state is created. If the process is interrupted, the partial CSV remains marked `running` and is not eligible for summary deduplication.


### Execution status versus rendezvous outcome

`batch_status` describes whether every case produced a completed run summary without a Python/runtime exception or incomplete run artifact. It is **not** the rendezvous success rate. Each experiment's `status` and `success` fields are the simulation outcome. The batch summary also repeats separate totals for simulation successes, simulation failures, unknown outcomes, and execution errors. A run that ends normally with `timeout` is a completed execution but a failed rendezvous.

## Result-index concurrency and Windows file locks

The experiment index is a cache; each run's `experiment_metadata.json` remains the source record used to rebuild it. Index updates are serialized with both a process-local thread lock and an OS-level lock file (`.experiment_index.lock`) in the result root. The JSON and CSV indexes are written through unique temporary files, followed by an atomic replace. Temporary replace failures caused by Windows access/sharing locks are retried with a bounded backoff.

The JSON index is authoritative. If its update still fails because of a persistent permission/sharing error or an index-lock timeout, the simulation is allowed to continue because its per-run metadata has already been saved. A `.experiment_index.dirty` marker is written when possible; the next index lookup or update rebuilds the cache from run metadata. If only the convenience CSV index is locked (for example, it is open in Excel), the JSON update remains valid and a warning is emitted; close the CSV viewer and rebuild both indexes with:

```powershell
python -m tools.deduplicate_results --verify
```

Do not delete `.experiment_index.lock` while experiments are running. The OS releases its lock automatically when the owning process exits; the small lock file itself is intentionally retained.
