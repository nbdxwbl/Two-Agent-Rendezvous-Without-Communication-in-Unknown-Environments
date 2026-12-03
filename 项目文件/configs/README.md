# Experiment configurations

- `experiments/`: single-run JSON profiles.
- `batches/`: map x algorithm-pair x seed batch profiles.
- `scenarios/`: reusable map fingerprints and A/B start positions.

The complete configuration reference is [`README_CONFIG_CN.md`](README_CONFIG_CN.md). It documents all supported algorithms in one consistent table, configuration fields, batch CSV naming, and the result directory layout.

Run a single profile with:

```bash
python -m examples.run_experiment --config configs/experiments/default_experiment.json
```

Preview or run a batch with:

```bash
python -m tools.batch_experiment_manager --config configs/batches/example_batch.json --list-only
python -m tools.batch_experiment_manager --config configs/batches/example_batch.json

# Preview and run the in-memory verification across all 60 active registry maps
python -m tools.verification_batch_manager --config configs/batches/all_maps_verification.json --list-only
python -m tools.verification_batch_manager --config configs/batches/all_maps_verification.json
```

Use `{"name":"FBE-BT"}` for either agent in single runs and batch algorithm pairs. See [grid parameters](../docs/FBE_BT.md).

Away profiles: `experiments/away_dual_left_right.json` and `experiments/away_random_medium_48_seed2026.json`. Compare Away with ExploreEdge using `batches/away_comparison.json` (12 cases). Away v3.3 counts previously explored FREE cells in the forward ray and complete parallel side rows on each normal local exploration decision; side rows include cells behind the agent. Among legal forward/left/right candidates, fewer explored cells means higher priority; candidates tied for the minimum count use ExploreEdge unchanged. BFS backtracking/frontier/evacuation routes and the Edge perimeter cruise run without Away detection; detection resumes at the BFS target.

The current MovingAI subset contains 51 original 512x512 maps (18 Maze, 21 Random, 12 Rooms) and nine derived small maps. Use `experiments/movingai_source_map_example.json` for a single original map or `batches/movingai_source_maps.json` for the retained 51-original-map batch (per-run artifacts are retained). Use `batches/all_maps_verification.json` with `tools.verification_batch_manager` to run all 60 active registry maps in memory; it writes only a final per-case CSV and aggregate JSON to `results/verification/`; the CSV uses exactly the same 51 columns, order, and field meanings as the regular batch summary, with no step logs, trajectory files, scenario files, or per-run directories. Three archived reference maps are excluded. The current verification profile uses ExploreEdge right-priority A / left-priority B. The existing `batches/example_batch.json` remains the nine-map derived subset. See `README_CONFIG_CN.md` for exact retained filename ranges and runtime notes.
