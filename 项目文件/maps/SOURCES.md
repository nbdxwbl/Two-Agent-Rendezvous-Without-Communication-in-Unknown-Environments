# Map source records

## Moving AI 2D Pathfinding Benchmarks

- Main index: https://movingai.com/benchmarks/grids.html
- Maze maps: https://movingai.com/benchmarks/maze/index.html
- Random obstacle maps: https://movingai.com/benchmarks/random/index.html
- Room maps: https://movingai.com/benchmarks/room/index.html
- File format: https://movingai.com/benchmarks/formats.html
- License stated by source: Open Data Commons Attribution License (ODC-By)
- Suggested citation: Nathan R. Sturtevant (2012), “Benchmarks for Grid-Based Pathfinding,” IEEE Transactions on Computational Intelligence and AI in Games, 4(2), 144–148.

The current package includes the complete 170-map original 512x512 MovingAI source set (60 Maze, 70 Random, and 40 Rooms) without cropping or resampling. It also includes nine derived small research maps, whose source filenames, SHA-256 checksums, crop origins, dimensions, and connectivity-filtering counts are recorded in `map_registry.json`.

The registry contains 179 active entries (170 original maps plus nine derived maps) and three inactive reference copies. `map_catalog.csv` exports all 182 registry entries. The three files under `benchmarks/movingai/source_archive/` are reference-only duplicate copies and are not selectable by active experiment configurations; their original source maps in the main family directories are included in the 170-map set.

## Additional candidate sources (not bundled)

- MovingAI Dragon Age: Origins: https://movingai.com/benchmarks/dao/index.html
- Grid-Based Path Planning Competition 2014: https://benchmarks.pathfinding.ai/2d-benchmarks/grid-maps/
