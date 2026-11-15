"""Unified, headless-first entry point for dual-agent experiments.

From the project root:
    python -m examples.run_experiment
    python -m examples.run_experiment --config configs/experiments/dfs_dual_left_right.json
"""

from __future__ import annotations

import argparse
from dataclasses import replace
import hashlib
import json
from pathlib import Path
from typing import Any

from algorithms.bfs import BreadthFirstExplorationPolicy
from algorithms.dfs import DepthFirstExplorationPolicy
from algorithms.greedy_frontier import GreedyFrontierExplorationPolicy
from algorithms.info_frontier import InformationGainFrontierPolicy
from algorithms.latency_frontier import LatencyFrontierPolicy
from algorithms.shortest_backtracking_dfs import ShortestBacktrackingDFS
from algorithms.cut_dfs import CutDFS
from algorithms.edge import Edge
from algorithms.explore_edge import ExploreEdge
from algorithms.away import Away
from algorithms.wait import WaitPolicy
from algorithms.names import canonical_algorithm_name, handedness_from_alias
from algorithms.random_walk import RandomWalkPolicy
from algorithms.god_bfs import GodBFSAgentPolicy, GodBFSPlanner
from experiments.experiment_config import ExperimentConfig
from experiments.run_manager import SimulationRunManager
from experiments.scenario_manager import (
    ExperimentScenario,
    ScenarioManager,
    calculate_map_fingerprint,
)
from maps.generated_map_manager import save_generated_map
from maps.map_generator import generate_random_map
from maps.map_loader import load_movingai_map
from simulation.records import Action
from simulation.position_validator import validate_start_positions
from simulation.recorder import SimulationRecorder
from simulation.simulator import Simulator


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = PROJECT_ROOT / "configs" / "experiments" / "default_experiment.json"


class ScriptedDemoPolicy:
    """Fixed-action policy used only for pipeline smoke tests."""

    name = "demo"

    def __init__(self, action: Action):
        self.action = action

    def reset(self, seed: int | None = None) -> None:
        return None

    def get_config(self) -> dict[str, str]:
        return {"action": self.action.value}

    def select_action(self, observation):
        return self.action


def _stable_key(payload: dict[str, Any]) -> str:
    canonical = json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:12]


def _load_map(config: ExperimentConfig):
    """Load or generate a map; prefer direct paths over recursive searches."""
    map_cfg = config.section("map")
    source = map_cfg["source"]

    if source == "generated":
        conditions = {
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
            width=conditions["width"],
            height=conditions["height"],
            obstacle_ratio=conditions["obstacle_ratio"],
            seed=conditions["seed"],
            ensure_connected=conditions["ensure_connected"],
            connectivity=conditions["connectivity"],
            min_free_cells=conditions["min_free_cells"],
            max_attempts=conditions["max_attempts"],
            name=str(map_cfg.get("name", "generated_map")),
        )
        map_path, map_id = save_generated_map(
            grid_map,
            PROJECT_ROOT / "maps" / "generated",
            map_name=str(map_cfg.get("name", "generated_map")),
            generation_conditions=conditions,
        )
        return grid_map, map_id, map_path, source, conditions

    if source == "simple_test":
        map_path = (
            PROJECT_ROOT / "maps" / "benchmarks" / "simple_test_maps" / "maps"
            / str(map_cfg["category"]) / str(map_cfg["map_name"])
        )
        if not map_path.is_file():
            raise FileNotFoundError(f"Simple test map not found: {map_path}")
        return load_movingai_map(map_path), map_path.stem, map_path, source, {}

    if source == "movingai":
        filename = str(map_cfg["map_name"])
        search_root = PROJECT_ROOT / "maps" / "benchmarks" / "movingai"
        category = map_cfg.get("category")
        direct_path = search_root / str(category) / filename if category else search_root / filename
        if direct_path.is_file():
            map_path = direct_path
        else:
            search_directory = search_root / str(category) if category else search_root
            matches = []
            if search_directory.exists():
                for candidate in search_directory.rglob(filename):
                    matches.append(candidate)
                    if len(matches) > 1:
                        break
            if not matches:
                raise FileNotFoundError(
                    f"Cannot find Moving AI map {filename!r} under {search_directory}"
                )
            if len(matches) > 1:
                raise ValueError(
                    "Multiple matching maps found; specify map.category or an exact map path:\n"
                    + "\n".join(map(str, matches))
                )
            map_path = matches[0]
        grid_map = load_movingai_map(
            map_path, symbol_mapping=map_cfg.get("symbol_mapping")
        )
        return grid_map, map_path.stem, map_path, source, {}

    raise ValueError(f"Unsupported map source: {source}")


def _make_policy(
    spec: dict[str, Any], *, god_planner: GodBFSPlanner | None = None, agent_id: str | None = None
):
    raw_name = str(spec["name"]).strip().lower()
    name = canonical_algorithm_name(raw_name)
    handedness = spec.get("handedness") or handedness_from_alias(raw_name) or "left"

    if name == "god":
        if god_planner is None or agent_id not in {"A", "B"}:
            raise ValueError("god is a paired oracle: configure it for both agents.")
        return GodBFSAgentPolicy(god_planner, agent_id)
    if name == "demo":
        try:
            action = Action(str(spec["action"]).lower())
        except (KeyError, ValueError) as exc:
            raise ValueError("demo requires action: up/down/left/right/wait") from exc
        return ScriptedDemoPolicy(action)
    if name == "wait":
        return WaitPolicy()
    if name == "random":
        return RandomWalkPolicy()
    if name == "greedy":
        return GreedyFrontierExplorationPolicy(
            handedness=str(handedness),
            initial_heading=str(spec.get("initial_heading", "up")),
        )
    if name == "info":
        return InformationGainFrontierPolicy(
            handedness=str(handedness),
            initial_heading=str(spec.get("initial_heading", "up")),
        )
    if name == "lat":
        return LatencyFrontierPolicy(
            handedness=str(handedness),
            initial_heading=str(spec.get("initial_heading", "up")),
            lookahead=int(spec.get("lookahead", 3)),
            beam_width=int(spec.get("beam_width", 16)),
            candidate_limit=int(spec.get("candidate_limit", 12)),
        )
    if name == "bfs":
        return BreadthFirstExplorationPolicy(
            handedness=str(handedness),
            initial_heading=str(spec.get("initial_heading", "up")),
        )
    if name == "dfs":
        return DepthFirstExplorationPolicy(
            handedness=str(handedness),
            initial_heading=str(spec.get("initial_heading", "up")),
        )
    if name == "short_dfs":
        return ShortestBacktrackingDFS(
            handedness=str(handedness),
            initial_heading=str(spec.get("initial_heading", "up")),
        )
    if name == "cut_dfs":
        return CutDFS(
            handedness=str(handedness),
            initial_heading=str(spec.get("initial_heading", "up")),
        )
    if name == "edge":
        return Edge(
            handedness=str(handedness),
            initial_heading=str(spec.get("initial_heading", "up")),
        )
    if name == "away":
        return Away(
            handedness=str(handedness),
            initial_heading=str(spec.get("initial_heading", "up")),
        )
    if name == "explore_edge":
        return ExploreEdge(
            handedness=str(handedness),
            initial_heading=str(spec.get("initial_heading", "up")),
        )
    raise ValueError(
        f"Unsupported algorithm {raw_name!r}. Available short names: "
        "dfs, bfs, greedy, info, lat, short_dfs, cut_dfs, edge, explore_edge, away, god, random, demo, wait."
    )


def _resolve_scenario(
    manager: ScenarioManager,
    grid_map,
    *,
    map_id: str,
    map_source: str,
    map_path: Path,
    map_seed: int | None,
    scenario_cfg: dict[str, Any],
):
    """Reuse a seeded/manual scenario instead of re-sampling the map each run."""
    start_a = scenario_cfg.get("agent_a_start")
    start_b = scenario_cfg.get("agent_b_start")
    if (start_a is None) != (start_b is None):
        raise ValueError("Set both scenario.agent_a_start and agent_b_start, or leave both null.")

    start_seed = scenario_cfg.get("start_seed", 2026)
    require_distinct = bool(scenario_cfg.get("require_distinct_starts", True))
    require_same_component = bool(scenario_cfg.get("require_same_component", True))
    connectivity = int(scenario_cfg.get("connectivity", 4))
    map_fingerprint = calculate_map_fingerprint(grid_map)
    is_manual = start_a is not None
    deterministic = is_manual or start_seed is not None

    request_identity = {
        "map_fingerprint": map_fingerprint,
        "map_source": map_source,
        "map_id": map_id,
        "map_seed": map_seed,
        "start_seed": None if is_manual else start_seed,
        "agent_a_start": list(start_a) if is_manual else None,
        "agent_b_start": list(start_b) if is_manual else None,
        "require_distinct_starts": require_distinct,
        "require_same_component": require_same_component,
        "connectivity": connectivity,
        "sampling_policy": "manual_positions" if is_manual else "seeded_sampling",
    }

    if deterministic:
        scenario_id = f"S_{_stable_key(request_identity)}"
        try:
            existing_path = manager.scenario_path(scenario_id)
            existing = ExperimentScenario.from_dict(
                json.loads(existing_path.read_text(encoding="utf-8"))
            )
            matches_request = (
                existing.map_fingerprint == map_fingerprint
                and existing.map_source == map_source
                and existing.map_id == map_id
                and existing.map_seed == map_seed
                and existing.start_seed == (None if is_manual else start_seed)
                and existing.require_distinct_starts == require_distinct
                and existing.require_same_component == require_same_component
                and existing.connectivity == connectivity
                and (not is_manual or (
                    existing.agent_a_start == tuple(start_a)
                    and existing.agent_b_start == tuple(start_b)
                ))
            )
            if matches_request:
                # The saved scenario already passed same-component validation
                # against this exact map fingerprint. Recheck only cell validity
                # and distinctness; do not repeat another full connectivity BFS.
                validate_start_positions(
                    grid_map,
                    existing.agent_a_start,
                    existing.agent_b_start,
                    require_distinct=require_distinct,
                    require_same_component=False,
                    connectivity=connectivity,
                )
                return existing, existing_path, map_fingerprint
        except FileNotFoundError:
            pass

    scenario = manager.create_scenario(
        grid_map,
        scenario_id="S_PENDING",
        map_id=map_id,
        map_source=map_source,
        map_path=map_path,
        start_seed=start_seed,
        map_seed=map_seed,
        require_distinct_starts=require_distinct,
        require_same_component=require_same_component,
        connectivity=connectivity,
        agent_a_start=start_a,
        agent_b_start=start_b,
        notes="Generated or loaded by the unified experiment configuration.",
        map_fingerprint=map_fingerprint,
    )

    if deterministic:
        scenario_id = f"S_{_stable_key(request_identity)}"
    else:
        realized_identity = {
            **request_identity,
            "start_seed": scenario.start_seed,
            "agent_a_start": list(scenario.agent_a_start),
            "agent_b_start": list(scenario.agent_b_start),
            "sampling_policy": scenario.sampling_policy,
        }
        scenario_id = f"S_{_stable_key(realized_identity)}"

    scenario = replace(scenario, scenario_id=scenario_id)
    scenario_path = manager.save_scenario(scenario, overwrite=True)
    return scenario, scenario_path, map_fingerprint


def run_from_config(config_path: str | Path = DEFAULT_CONFIG) -> Path:
    config = ExperimentConfig.load(config_path)
    grid_map, map_id, map_path, map_source, map_conditions = _load_map(config)

    scenario_cfg = config.section("scenario")
    scenario_manager = ScenarioManager(PROJECT_ROOT / "configs" / "scenarios")
    scenario, scenario_path, map_fingerprint = _resolve_scenario(
        scenario_manager,
        grid_map,
        map_id=map_id,
        map_source=map_source,
        map_path=map_path,
        map_seed=map_conditions.get("seed"),
        scenario_cfg=scenario_cfg,
    )

    algorithms_cfg = config.section("algorithms")
    name_a = canonical_algorithm_name(str(algorithms_cfg["agent_a"].get("name", "")))
    name_b = canonical_algorithm_name(str(algorithms_cfg["agent_b"].get("name", "")))
    god_names = {"god"}
    god_planner = None
    if name_a in god_names or name_b in god_names:
        if name_a not in god_names or name_b not in god_names:
            raise ValueError(
                "GOD BFS is a centralized paired oracle. Both agent_a and agent_b "
                "must use name='god'; do not mix it with an exploration policy."
            )
        god_planner = GodBFSPlanner(
            grid_map, scenario.agent_a_start, scenario.agent_b_start
        )
        print(
            "GOD BFS oracle plan: "
            f"optimal_steps={god_planner.plan.rendezvous_steps}, "
            f"A_goal={god_planner.plan.route_a.goal}, "
            f"B_goal={god_planner.plan.route_b.goal}"
        )
    policy_a = _make_policy(
        algorithms_cfg["agent_a"], god_planner=god_planner, agent_id="A"
    )
    policy_b = _make_policy(
        algorithms_cfg["agent_b"], god_planner=god_planner, agent_id="B"
    )
    simulation_cfg = config.section("simulation")
    visualization_cfg = config.section("visualization")
    recording_cfg = config.section("recording")
    output_cfg = config.section("output")

    output_root = Path(output_cfg.get("root_dir", "results/experiments"))
    if not output_root.is_absolute():
        output_root = PROJECT_ROOT / output_root
    result_manager = SimulationRunManager(output_root)
    config_snapshot = json.loads(json.dumps(config.data, ensure_ascii=False))
    for agent_key in ("agent_a", "agent_b"):
        spec = config_snapshot["algorithms"][agent_key]
        raw_name = str(spec["name"]).strip().lower()
        spec["name"] = canonical_algorithm_name(raw_name)
        if "handedness" not in spec:
            inferred = handedness_from_alias(raw_name)
            if inferred is not None:
                spec["handedness"] = inferred
    recorder = SimulationRecorder(
        result_manager,
        config_snapshot=config_snapshot,
        flush_every_steps=int(recording_cfg.get("flush_every_steps", 256)),
        save_trajectory_csv=recording_cfg.get("save_trajectory_csv", True),
    )
    simulator = Simulator.from_scenario(
        grid_map,
        scenario,
        policy_a,
        policy_b,
        max_steps=simulation_cfg.get("max_steps", "2n"),
        algorithm_seed=simulation_cfg.get("algorithm_seed"),
        experiment_name=config.experiment_name,
        recorder=recorder,
        verified_map_fingerprint=map_fingerprint,
        # The recorder streams every step; keeping a duplicate history in RAM
        # is unnecessary for normal experiments and slows down large runs.
        retain_history=False,
    )

    mode = visualization_cfg.get("mode", "headless")
    viewer = None
    try:
        if mode in {"live", "step"}:
            from visualization.trajectory_visualizer import LiveSimulationViewer

        if mode == "live":
            viewer = LiveSimulationViewer(
                grid_map, interval_ms=int(visualization_cfg.get("interval_ms", 180))
            )
            summary = simulator.run(on_step=viewer.update)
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
        else:
            summary = simulator.run()
    except BaseException as exc:
        recorder.abort(exc)
        raise
    finally:
        if viewer is not None:
            viewer.close()

    if recorder.run_directory is None:
        raise RuntimeError("No experiment result directory was created.")

    result_directory = recorder.run_directory
    print("\n========== EXPERIMENT FINISHED ==========")
    print(f"Experiment: {config.experiment_name}")
    print(f"Scenario: {scenario.scenario_id}")
    print(f"Scenario file: {scenario_path}")
    print(f"Map: {map_id} ({grid_map.width} x {grid_map.height})")
    print(f"Agent A: {policy_a.name}; Agent B: {policy_b.name}")
    print(f"Status: {summary.status.value}")
    print(f"Steps: {summary.steps} / {summary.max_steps}")
    print(f"Elapsed: {summary.elapsed_seconds:.3f} s")
    print(f"Result directory: {result_directory}")
    print(f"Experiment index: {result_manager.index_csv_path}")
    return result_directory


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run one configured dual-agent rendezvous experiment."
    )
    parser.add_argument(
        "--config", default=str(DEFAULT_CONFIG),
        help="Path to an experiment JSON file (relative paths resolve from project root).",
    )
    args = parser.parse_args()
    run_from_config(args.config)


if __name__ == "__main__":
    main()
