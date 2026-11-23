# Optimization batch 4: simulation and map-data reuse

Date: 2026-11-23

## Scope

This batch targets repeated map loading, component discovery, fingerprinting, and
Simulator initialization in multi-case experiments. It does not change agent
decision rules, movement resolution, rendezvous detection, DFS/CutDFS/Edge
search order, pruning semantics, or Away. Away remains excluded from the
optimization work.

## Changes

### 1. Bounded MapRegistry cache

`MapRegistry` now keeps a process-local LRU cache of up to four parsed maps.
Each cache entry records the resolved file's device, inode, size, nanosecond
mtime, and nanosecond ctime. A cached hash is reused while this signature is
unchanged; a changed signature triggers hash verification and a fresh parse.
The file signature is checked again after hashing/parsing to avoid publishing a
cache entry built while a map file was being replaced.

The public API remains backward-compatible:

- `load(map_id)` still returns a new, independent, writable `GridMap`.
- `load(map_id, copy=False)` returns the shared cached map backed by immutable
  bytes. Its array cannot have NumPy's WRITEABLE flag re-enabled.

The verification batch runner opts into `copy=False`, because its maps are
static benchmark inputs and are not modified by the experiment.

### 2. Compact connected-component cache

`GridMap` now has a deterministic component-data path for immutable maps.
It stores:

- a compact `int32` component-label raster;
- one BFS-ordered flat-cell-index array per component (normally `int32`);
- cached normalized SHA-256 fingerprint.

This avoids retaining a Python tuple object for every free cell. The BFS order
of component candidates is preserved. `connected_components()` still returns
fresh mutable `list[list[(x, y)]]` values, so callers cannot mutate the cache.

`are_connected()` uses cached labels only for truly immutable, bytes-backed
maps. Mutable maps retain the original live BFS behavior, so direct edits to a
mutable `grid` cannot leave a stale connectivity result.

`sample_start_positions()` now samples indices from the compact component
arrays and converts only the selected cells to `(x, y)` tuples. The order of
candidate cells and NumPy RNG calls is unchanged, preserving seeded starts.

### 3. Simulator map ownership and initialization

The Simulator now makes exactly one immutable snapshot for a mutable input:
it copies the grid once into a bytes buffer and exposes a zero-copy NumPy view
of that buffer. If the input is already backed by immutable bytes (as with
`MapRegistry.load(copy=False)`), the Simulator creates a lightweight map view
with independent metadata while sharing the immutable grid and component
cache.

The component size and same-component check use cached component labels. The
previous set of Python `(x, y)` tuples is no longer built during normal
Simulator initialization.

### 4. Fingerprint reuse

`GridMap.fingerprint` caches the normalized map digest only for immutable
bytes-backed grids. `calculate_map_fingerprint()` and Simulator metadata use
this property. Mutable grids always calculate a fresh digest.

## Correctness constraints

- Default `MapRegistry.load()` copy semantics are unchanged.
- Shared maps returned with `copy=False` are immutable and safe for concurrent
  read-only use.
- Map cache entries are invalidated when file identity or modification
  metadata changes; expected SHA-256 is checked on first load and after
  invalidation.
- The component candidate order remains the original row-major component
  discovery order plus BFS order within each component.
- Seeded start sampling matches the pre-cache implementation exactly.
- Simulator continues to isolate itself from later caller edits, including
  callers that re-enable NumPy writes on an ordinary read-only owning array.
- `Agent` history/snapshot storage was intentionally not changed. Its
  trajectory and step-bounded snapshots are used by policy memory and pruning;
  changing `retain_history=False` semantics requires a separate design and
  compatibility pass.

## Tests

Added `tests/test_map_runtime_cache.py` with eight tests covering:

1. default-copy behavior and shared immutable-map behavior;
2. cache invalidation and checksum mismatch after file modification;
3. component labels, 4/8-connectivity, BFS ordering, and defensive public
   component lists;
4. live connectivity after mutating a mutable grid;
5. exact seeded-start parity with the legacy sampling algorithm;
6. Simulator isolation from mutable/read-only-owning inputs and sharing of
   bytes-backed immutable maps;
7. fingerprint caching and equality with the normalized reference digest;
8. LRU cache boundedness at four maps.

Additional checks:

- all 60 active registry maps loaded with `verify_hash=True, copy=False` and
  matched their registry dimensions;
- 20 seeds on `maze512-16-3.map` produced exactly the same sampled start pairs
  as the pre-batch implementation;
- focused map/Simulator/scenario/verification tests: 53 passed, one known
  pre-existing verification-name assertion failed;
- full test suite: 344 passed, 226 failed, one warning. The 226 failing test
  IDs exactly match the batch-1 baseline (zero new failures, zero baseline
  failures fixed in this batch).

## Performance measurements

Measurements were taken on `maze512-16-3.map` (512x512) using the same small
benchmark script against the batch-3 tree and this batch. These are repeated
same-map microbenchmarks, not full exploration speedup claims.

| Repeated operation | Batch-3 baseline | Batch-4 | Interpretation |
|---|---:|---:|---|
| 12 registry loads, warmed run median | 42.0 ms | 0.7 ms | File hash/parse is reused; cached loads return the same immutable object |
| 12 same-component start samples, warmed run median | 4.970 s | 0.9 ms | Component BFS data is computed once and reused |
| 5 Simulator initializations, warmed run median | 3.586 s | 1.2 ms | Immutable grid and component labels are shared |

A separate cold/warm diagnostic measured:

| Operation | Baseline cold | Batch-4 cold | Baseline next 5 | Batch-4 next 5 |
|---|---:|---:|---:|---:|
| Registry load | 19.08 ms | 7.11 ms | 20.90 ms | 0.33 ms |
| Component sampling | 439.5 ms | 648.2 ms | 2.004 s | 0.39 ms |
| Simulator initialization | 759.4 ms | 507.4 ms | 4.500 s | 1.93 ms |

Cold component construction is not faster in every map; the main gain is
avoiding the same full component work for every subsequent case. These figures
must not be interpreted as whole-algorithm speedup.

For the 512x512 benchmark map, the cached component data occupies about 1.94 MiB
(label raster plus flat indices); the occupancy grid itself is about 0.25 MiB.
The registry LRU limit prevents a long run over dozens of maps from retaining
unbounded component caches.

## Deferred work

- No changes were made to `Agent` trajectory retention or snapshot semantics.
- No batch-result CSV/JSON write-path changes were made.
- No changes were made to DFS, CutDFS, Edge, ExploreEdge, or Away decision
  policies in this batch.
- The existing 226 stale/legacy test failures remain a separate cleanup task;
  this batch did not modify those tests or mask their failures.
