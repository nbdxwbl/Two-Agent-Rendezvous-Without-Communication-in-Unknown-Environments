"""Replay a saved experiment by its human-readable experiment name."""

from pathlib import Path

from experiments.run_manager import SimulationRunManager
from visualization.trajectory_visualizer import (
    export_saved_experiment_gif,
    replay_saved_experiment,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
EXPERIMENT_NAME = "demo_fixed_policy"
# Leave as None when this experiment name has only one condition set.
# Otherwise copy the condition_fingerprint from experiment_index.csv.
CONDITION_FINGERPRINT = None


def main() -> None:
    manager = SimulationRunManager(PROJECT_ROOT / "results" / "raw" / "simulations")
    loaded = manager.load_experiment(EXPERIMENT_NAME, CONDITION_FINGERPRINT)
    print(f"Loaded experiment: {EXPERIMENT_NAME}")
    print(f"Status: {loaded['metadata'].get('status')}")
    gif_path = export_saved_experiment_gif(
        manager, EXPERIMENT_NAME, CONDITION_FINGERPRINT, fps=4
    )
    print(f"GIF saved: {gif_path}")
    replay_saved_experiment(
        manager, EXPERIMENT_NAME, CONDITION_FINGERPRINT, interval_ms=250, show=True
    )


if __name__ == "__main__":
    main()
