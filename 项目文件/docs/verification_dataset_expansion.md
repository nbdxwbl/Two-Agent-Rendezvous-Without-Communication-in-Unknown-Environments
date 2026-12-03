# Full-map verification dataset expansion

## Scope

This change expands only the lightweight full-map verification workflow driven by
`configs/batches/all_maps_verification.json`. The regular batch workflow in
`configs/batches/movingai_source_maps.json` remains unchanged at its existing
51-map selection and continues to save per-run experiment artifacts.

## Dataset

The active map registry now contains 179 maps:

- Maze: 60 original 512x512 maps + 3 curated maps = 63
- Random: 70 original 512x512 maps + 3 curated maps = 73
- Rooms: 40 original 512x512 maps + 3 curated maps = 43

The three files under `source_archive/` remain inactive reference copies and
are not selected. The registry and CSV catalog contain 182 rows in total
(179 active plus 3 inactive).

## Verification rules retained

The verification configuration and execution path retain the existing rules:

- A uses GOD with right handedness; B uses GOD with left handedness.
- `start_seed` and `algorithm_seed` remain 2026.
- Starts must be distinct and in the same 4-connected component.
- The step limit remains `2n`.
- Headless execution remains enabled.
- The runner does not create a per-run directory or recorder and does not retain
  step history. It writes only the final per-map CSV and aggregate JSON after
  all selected maps have finished.

The only change to the experiment matrix is the map selection expanding from
60 to 179 cases (one algorithm pair and one seed per active map).
