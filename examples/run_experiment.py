"""Unified experiment entry point.

Edit configs/experiments/default_experiment.json, then run:
    python -m examples.run_experiment

Registered policies: scripted_demo (pipeline smoke test), random_walk, bfs, and dfs.
"""

from __future__ import annotations

import argparse
from dataclasses import replace
import hashlib
import json
from pathlib import Path
from typing import Any

from algorithms.random_walk import RandomWalkPolicy
from algorithms.bfs import BreadthFirstExplorationPolicy
from algorithms.dfs import DepthFirstExplorationPolicy
from experiments.experiment_config import ExperimentConfig
from experiments.run_manager import SimulationRunManager
from experiments.scenario_manager import ScenarioManager, calculate_map_fingerprint
from maps.generated_map_manager import save_generated_map
from maps.map_generator import generate_random_map
from maps.map_loader import load_movingai_map
from simulation.records import Action
from simulation.recorder import SimulationRecorder
from simulation.simulator import Simulator
from visualization.trajectory_visualizer import LiveSimulationViewer, save_simulation_gif


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = PROJECT_ROOT / "configs" / "experiments" / "default_experiment.json"


class ScriptedDemoPolicy:
    """Fixed-action policy for testing the experiment pipeline only."""

    def __init__(self, action: Action):
        self.action = action
        self.name = "scripted_demo"

    def reset(self, seed: int | None = None) -> None:
        return None

    def get_config(self) -> dict[str, str]:
        return {"action": self.action.value}

    def select_action(self, observation):
        return self.action


def _stable_key(payload: dict[str, Any]) -> str:
    canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:12]


def _load_map(config: ExperimentConfig):
    map_cfg = config.section("map")
    source = map_cfg["source"]
    if source == "generated":
        generation_conditions = {
            "generator": "generate_random_map",
            "width": int(map_cfg["width"]),
            "height": int(map_cfg["height"]),
            "obstacle_ratio": float(map_cfg["obstacle_ratio"]),
            "seed": map_cfg.get("seed"),
            "ensure_connected": bool(map_cfg.get("ensure_connected", False)),
            "connectivity": int(map_cfg.get("connectivity", 4)),
            "min_free_cells": int(map_cfg.get("min_free_cells", 2)),
            "max_attempts": int(map_cfg.get("max_attempts", 500)),
        }
        grid_map = generate_random_map(
            width=generation_conditions["width"],
            height=generation_conditions["height"],
            obstacle_ratio=generation_conditions["obstacle_ratio"],
            seed=generation_conditions["seed"],
            ensure_connected=generation_conditions["ensure_connected"],
            connectivity=generation_conditions["connectivity"],
            min_free_cells=generation_conditions["min_free_cells"],
            max_attempts=generation_conditions["max_attempts"],
            name=str(map_cfg.get("name", "generated_map")),
        )
        map_path, map_id = save_generated_map(
            grid_map,
            PROJECT_ROOT / "maps" / "generated",
            map_name=str(map_cfg.get("name", "generated_map")),
            generation_conditions=generation_conditions,
        )
        return grid_map, map_id, map_path, source, generation_conditions

    if source == "simple_test":
        category = str(map_cfg["category"])
        filename = str(map_cfg["map_name"])
        map_path = (
            PROJECT_ROOT / "maps" / "benchmarks" / "simple_test_maps" / "maps"
            / category / filename
        )
        return load_movingai_map(map_path), map_path.stem, map_path, source, {}

    if source == "movingai":
        filename = str(map_cfg["map_name"])
        search_root = PROJECT_ROOT / "maps" / "benchmarks" / "movingai"
        matches = list(search_root.rglob(filename))
        category = map_cfg.get("category")
        if category:
            matches = [path for path in matches if category in path.parts]
        if not matches:
            raise FileNotFoundError(f"Cannot find Moving AI map {filename!r} under {search_root}")
        if len(matches) > 1:
            raise ValueError("Multiple matching maps found; specify map.category in the config:\n" + "\n".join(map(str, matches)))
        map_path = matches[0]
        grid_map = load_movingai_map(map_path, symbol_mapping=map_cfg.get("symbol_mapping"))
        return grid_map, map_path.stem, map_path, source, {}

    raise ValueError(f"Unsupported map source: {source}")


def _make_policy(spec: dict[str, Any]):
    name = str(spec["name"]).lower()
    if name == "scripted_demo":
        try:
            action = Action(str(spec["action"]).lower())
        except (KeyError, ValueError) as exc:
            raise ValueError("scripted_demo requires action: up/down/left/right/wait") from exc
        return ScriptedDemoPolicy(action)
    if name == "random_walk":
        return RandomWalkPolicy()
    if name in {"bfs", "bfs_left", "bfs_right"}:
        handedness = spec.get("handedness")
        if handedness is None and name.endswith("_left"):
            handedness = "left"
        elif handedness is None and name.endswith("_right"):
            handedness = "right"
        return BreadthFirstExplorationPolicy(
            handedness=str(handedness or "left"),
            initial_heading=str(spec.get("initial_heading", "up")),
        )
    if name in {"dfs", "dfs_left", "dfs_right"}:
        handedness = spec.get("handedness")
        if handedness is None and name.endswith("_left"):
            handedness = "left"
        elif handedness is None and name.endswith("_right"):
            handedness = "right"
        return DepthFirstExplorationPolicy(
            handedness=str(handedness or "left"),
            initial_heading=str(spec.get("initial_heading", "up")),
        )
    raise NotImplementedError(
        f"Algorithm {name!r} is not implemented yet. Available algorithms: "
        "scripted_demo, random_walk, bfs, bfs_left, bfs_right, dfs, dfs_left, dfs_right."
    )


def run_from_config(config_path: str | Path = DEFAULT_CONFIG) -> Path:
    config = ExperimentConfig.load(config_path)
    grid_map, map_id, map_path, map_source, generation_conditions = _load_map(config)
    scenario_cfg = config.section("scenario")
    start_a = scenario_cfg.get("agent_a_start")
    start_b = scenario_cfg.get("agent_b_start")
    if (start_a is None) != (start_b is None):
        raise ValueError("Set both scenario.agent_a_start and agent_b_start, or leave both null.")

    # Sample/validate the actual start positions first. The stable scenario key
    # is derived from the realized initial conditions, including unseeded starts.
    scenario_manager = ScenarioManager(PROJECT_ROOT / "configs" / "scenarios")
    scenario_seed = scenario_cfg.get("start_seed", 2026)
    scenario = scenario_manager.create_scenario(
        grid_map,
        scenario_id="S_PENDING",
        map_id=map_id,
        map_source=map_source,
        map_path=map_path,
        start_seed=scenario_seed,
        map_seed=generation_conditions.get("seed"),
        require_distinct_starts=bool(scenario_cfg.get("require_distinct_starts", True)),
        require_same_component=bool(scenario_cfg.get("require_same_component", True)),
        connectivity=int(scenario_cfg.get("connectivity", 4)),
        agent_a_start=start_a,
        agent_b_start=start_b,
        notes="Generated/loaded by the unified experiment configuration.",
    )
    scenario_identity = {
        "map_fingerprint": scenario.map_fingerprint,
        "map_source": scenario.map_source,
        "map_id": scenario.map_id,
        "start_seed": scenario.start_seed,
        "agent_a_start": list(scenario.agent_a_start),
        "agent_b_start": list(scenario.agent_b_start),
        "require_distinct_starts": scenario.require_distinct_starts,
        "require_same_component": scenario.require_same_component,
        "connectivity": scenario.connectivity,
        "sampling_policy": scenario.sampling_policy,
    }
    scenario_id = f"S_{_stable_key(scenario_identity)}"
    scenario = replace(scenario, scenario_id=scenario_id)
    scenario_path = scenario_manager.save_scenario(scenario, overwrite=True)

    algorithms_cfg = config.section("algorithms")
    policy_a = _make_policy(algorithms_cfg["agent_a"])
    policy_b = _make_policy(algorithms_cfg["agent_b"])
    simulation_cfg = config.section("simulation")
    visualization_cfg = config.section("visualization")

    result_root = PROJECT_ROOT / "results" / "raw" / "simulations"
    result_manager = SimulationRunManager(result_root)
    recorder = SimulationRecorder(result_manager)
    simulator = Simulator.from_scenario(
        grid_map,
        scenario,
        policy_a,
        policy_b,
        max_steps=simulation_cfg.get("max_steps", "2n"),
        algorithm_seed=simulation_cfg.get("algorithm_seed"),
        experiment_name=config.experiment_name,
        recorder=recorder,
    )

    mode = visualization_cfg.get("mode", "headless")
    viewer = None
    if mode == "live":
        viewer = LiveSimulationViewer(grid_map, interval_ms=int(visualization_cfg.get("interval_ms", 250)))
        summary = simulator.run(on_step=viewer.update)
        viewer.close()
    elif mode == "step":
        viewer = LiveSimulationViewer(grid_map, interval_ms=0)
        initial = simulator.initialize()
        viewer.update(simulator, initial)
        while not simulator.is_terminal:
            input("Press Enter to execute one joint time step...")
            record = simulator.step()
            if record is not None:
                viewer.update(simulator, record)
        summary = simulator.summary()
        viewer.close()
    else:
        summary = simulator.run()

    if recorder.run_directory is None:
        raise RuntimeError("No experiment result directory was created.")
    result_directory = recorder.run_directory
    if bool(visualization_cfg.get("save_gif", mode == "gif")):
        gif_path = save_simulation_gif(
            grid_map,
            simulator.step_records,
            result_directory / "animation.gif",
            fps=int(visualization_cfg.get("gif_fps", 4)),
        )
        print(f"GIF: {gif_path}")

    print("\n========== EXPERIMENT FINISHED ==========")
    print(f"Experiment name: {config.experiment_name}")
    print(f"Scenario key: {scenario.scenario_id}")
    print(f"Scenario file: {scenario_path}")
    print(f"Map: {map_id} ({grid_map.width} x {grid_map.height})")
    print(f"Agent A algorithm: {policy_a.name}")
    print(f"Agent B algorithm: {policy_b.name}")
    print(f"Status: {summary.status.value}")
    print(f"Steps: {summary.steps} / {summary.max_steps}")
    print(f"Step limit: {simulator.step_limit_rule} (n={simulator.common_component_size})")
    print(f"Result directory: {result_directory}")
    print(f"Experiment index: {result_manager.index_csv_path}")
    return result_directory


def main() -> None:
    parser = argparse.ArgumentParser(description="Run a configured dual-agent rendezvous experiment.")
    parser.add_argument("--config", default=str(DEFAULT_CONFIG), help="Path to experiment JSON config")
    args = parser.parse_args()
    run_from_config(args.config)


if __name__ == "__main__":
    main()
