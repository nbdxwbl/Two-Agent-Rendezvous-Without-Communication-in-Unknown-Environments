"""Backward-compatible alias for the unified experiment demo.

For new work, edit configs/experiments/default_experiment.json and run:
    python -m examples.run_experiment
"""

from examples.run_experiment import main


if __name__ == "__main__":
    main()
