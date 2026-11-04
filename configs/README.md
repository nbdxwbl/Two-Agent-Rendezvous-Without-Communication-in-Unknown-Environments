# Configuration directory

- `experiments/`: validated JSON profiles for maps, scenario starts, A/B policies, simulation limits, recording, and result paths. See `experiments/README.md` for the parameter guide.
- `scenarios/`: reusable scenario JSON files and their index. These are generated/managed by `ScenarioManager`.

Run a profile from the project root with:

```bash
python -m examples.run_experiment --config configs/experiments/default_experiment.json
```
