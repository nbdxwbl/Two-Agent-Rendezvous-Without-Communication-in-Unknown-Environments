# Generated maps

Generated maps used by reproducible experiments are stored here.

The unified experiment runner saves maps through `maps/generated_map_manager.py`:

- The filename combines a readable map name with a fingerprint of the generation conditions.
- Identical generation conditions reuse and replace the same `.map` and `.json` sidecar.
- Different generation conditions receive different filenames, even if the readable map name is reused.

The sidecar JSON records generation parameters, map dimensions, cell counts, and the normalized map fingerprint.
