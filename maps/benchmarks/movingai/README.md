# MovingAI benchmark maps

This directory contains the MovingAI source-map subset currently retained by the project, nine curated derived research maps, and three inactive reference copies. It is not the complete upstream MovingAI dataset.

## Included map families

| Family | Original 512x512 maps | Retained filename pattern | Derived small maps |
|---|---:|---|---:|
| `maze/` | 18 | `maze512-{1,2,4,8,16,32}-{1..3}.map` | 3 |
| `random/` | 21 | `random512-{10,15,20,25,30,35,40}-{1..3}.map` | 3 |
| `rooms/` | 12 | `{8,16,32,64}room_{001..003}.map` | 3 |
| **Total** | **51** | | **9** |

The 51 original maps are stored unchanged at 512x512. The nine additional files (`maze_corridor1_32`, `maze_corridor2_48`, `maze_corridor4_64`, `random_low_32`, `random_medium_48`, `random_high_64`, `rooms_8_32`, `rooms_16_48`, and `rooms_32_64`) are deterministic research crops derived from MovingAI source maps; they are not official MovingAI small maps.

`source_archive/` retains three 512x512 reference copies (`maze512-1-0`, `random512-25-0`, and `32room_000`). They are inactive, excluded from experiment selection, and not included in the 51-map source subset.

## Format and connectivity

All 51 retained original source maps were checked with the project's MovingAI loader. They are 512x512, use the supported MovingAI symbols, and each has one 4-connected free-space component under the project's binary-grid interpretation.

The default symbol mapping is:

- `.` and `G`: traversable FREE cells.
- `@`, `O`, and `T`: blocked cells.
- `S` and `W`: require an explicit symbol mapping if encountered.

The project's movement model remains four-neighbor. Map coordinates use `(x, y)` with the origin at the upper-left; NumPy arrays are indexed as `grid[y, x]`.

## Configuration

A MovingAI map is selected by its category directory and exact filename:

```json
{
  "map": {
    "source": "movingai",
    "category": "maze",
    "map_name": "maze512-1-1.map"
  }
}
```

Use `category: "random"` for `random512-...map` and `category: "rooms"` for `8room_...map`, `16room_...map`, `32room_...map`, or `64room_...map`. Only files currently present in the relevant family directory can be selected.

Ready-to-run examples:

- Single run: `configs/experiments/movingai_source_map_example.json` (uses `maze512-1-1.map`).
- Retained original-source batch: `configs/batches/movingai_source_maps.json` (51 maps x one algorithm pair x one seed = 51 runs; `max_steps` is `2n`).
- Active-map verification: `configs/batches/all_maps_verification.json` selects all 60 active registry maps (51 originals plus nine derived maps), excluding the three archived references. Its current `god/god` pair is a full-information oracle, not a no-communication policy.
- `configs/batches/example_batch.json` remains the nine-derived-map quick batch.

The 512x512 batch can be lengthy because each original map has 262,144 cells. Preview its expansion before running it:

```bash
python -m tools.batch_experiment_manager --config configs/batches/movingai_source_maps.json --list-only
```

## Registry and provenance

`../../map_registry.json` contains 60 active entries: 51 original source maps (`status: source_active`) and nine derived maps (`status: curated_active`). It also contains three inactive reference copies (`status: archived_reference_only`). `../../map_catalog.csv` is the spreadsheet-friendly export of all 63 existing entries.

For every source map, the registry records its original filename, source family URL, source SHA-256, project-file SHA-256, dimensions, free/blocked counts, effective obstacle ratio, and 4-connected component metrics. The nine derived maps additionally record crop coordinates and component-filtering metadata.

## Sources and citation

- Main index: https://movingai.com/benchmarks/grids.html
- Maze: https://movingai.com/benchmarks/maze/index.html
- Random: https://movingai.com/benchmarks/random/index.html
- Rooms: https://movingai.com/benchmarks/room/index.html
- File format: https://movingai.com/benchmarks/formats.html

The source benchmark pages state the Open Data Commons Attribution License (ODC-By). Suggested citation:

Sturtevant, N. (2012). Benchmarks for Grid-Based Pathfinding. *IEEE Transactions on Computational Intelligence and AI in Games*, 4(2), 144-148.
