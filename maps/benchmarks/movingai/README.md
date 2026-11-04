# MovingAI curated subset

This directory contains nine active, derived small-grid maps and three inactive original 512x512 reference maps. The original 170-map bulk collection is intentionally not bundled.

- `maze/`: source maps with nominal corridor widths 1, 2 and 4 cells.
- `random/`: low, medium and high source obstacle settings.
- `rooms/`: source room scales 8, 16 and 32 cells.
- `source_archive/`: one unchanged 512x512 reference map per source family; registry status is inactive.

All active files are deterministic crops without resampling. Where a crop contains multiple 4-connected free components, only the largest component is retained. See `../../map_registry.json` for source checksums, crop coordinates, actual post-mapping obstacle ratios, and derivation metadata.

Sources:
- https://movingai.com/benchmarks/maze/index.html
- https://movingai.com/benchmarks/random/index.html
- https://movingai.com/benchmarks/room/index.html
- https://movingai.com/benchmarks/formats.html

Suggested citation: Sturtevant, N. (2012). Benchmarks for Grid-Based Pathfinding. IEEE Transactions on Computational Intelligence and AI in Games, 4(2), 144-148. The source benchmark page states Open Data Commons Attribution License (ODC-By).
