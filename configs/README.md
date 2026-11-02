# Configuration Directory

- `experiments/default_experiment.json`: unified configuration used by `python -m examples.run_experiment`.
- `scenarios/`: saved initial-condition records. The unified workflow uses a deterministic condition-derived scenario key, not a sequential `SCN_###` number.
- `scenarios/scenario_index.json` and `scenario_index.csv`: searchable scenario indexes.
- Existing numbered scenario files remain readable for backward compatibility.

Edit the experiment JSON to choose the map source, map settings, A/B starting positions or start seed, algorithms, random seed, maximum steps, and visualization mode.
