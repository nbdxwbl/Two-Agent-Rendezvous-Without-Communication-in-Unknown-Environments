# Maps Module v1.2

A source-traceable grid-map collection for the unknown-environment, no-communication two-agent rendezvous project. This package contains the currently retained MovingAI subset, not the complete upstream dataset.

- 51 original MovingAI 512x512 source maps: 18 Maze, 21 Random, and 12 Rooms.
- 9 curated derived MovingAI maps (32x32, 48x48, and 64x64).
- 3 inactive 512x512 reference copies under `benchmarks/movingai/source_archive/`.
- 14 project-specific functional test fixtures under `benchmarks/simple_test_maps/`.
- 2 generated demonstration maps under `generated/`.
- `map_registry.json` is the source of truth for 63 MovingAI entries: 60 active maps (51 originals plus nine derived maps) and three inactive reference copies. `map_catalog.csv` is its spreadsheet export.
- `configs/batches/movingai_source_maps.json` runs the 51 retained original source maps.
- `configs/batches/all_maps_verification.json` selects all 60 active registry maps in memory and writes only the final per-map CSV and aggregate JSON to `results/verification/`; its current `god/god` pair is a full-information oracle, not a no-communication policy.

See [README_CN.md](README_CN.md) for exact filename ranges, source attribution, derivation details, symbol semantics, experiment configuration, and usage.

## MapRegistry cache and shared immutable maps

`MapRegistry.load(map_id)` preserves the default behavior and returns an
independent writable `GridMap`. For repeated batch experiments on static maps,
`MapRegistry.load(map_id, copy=False)` returns a shared bytes-backed immutable
map from a four-entry LRU cache. Do not request `copy=False` if the caller
needs to edit the grid. File checksum verification is repeated when the
cached file signature changes. The verification batch runner uses this shared
mode; Simulator shares its immutable grid while keeping per-run metadata
independent.
