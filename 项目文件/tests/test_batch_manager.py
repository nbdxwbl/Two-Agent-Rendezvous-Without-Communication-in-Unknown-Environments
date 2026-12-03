from __future__ import annotations

import csv
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT
sys.path.insert(0, str(ROOT))

from tools.batch_experiment_manager import (
    build_summary_filename,
    expand_cases,
    load_json,
    row_from_result,
    _batch_outcome_counts,
)
from tools.deduplicate_results import _summary_file_info, manage_batch_summaries


def test_example_batch_expands_to_90_cases():
    batch = load_json(ROOT / 'configs' / 'batches' / 'example_batch.json')
    base = {
        'experiment_name': 'base',
        'map': {'source': 'movingai', 'category': 'maze', 'map_name': 'placeholder.map'},
        'scenario': {'start_seed': 2026, 'require_distinct_starts': True,
                     'require_same_component': True, 'connectivity': 4,
                     'agent_a_start': None, 'agent_b_start': None},
        'algorithms': {
            'agent_a': {'name': 'dfs', 'handedness': 'left'},
            'agent_b': {'name': 'dfs', 'handedness': 'right'}
        },
        'simulation': {'max_steps': '2n', 'algorithm_seed': 2026},
        'visualization': {'mode': 'headless'},
        'recording': {'flush_every_steps': 256},
        'output': {'root_dir': 'results/experiments'}
    }
    cases = expand_cases(batch, base)
    assert len(cases) == 90
    assert cases[0]['map']['map_name'] == 'maze_corridor1_32.map'
    assert cases[-1]['simulation']['algorithm_seed'] == 2035
    assert cases[0]['visualization']['mode'] == 'headless'


def test_movingai_source_batch_lists_all_retained_original_maps():
    batch = load_json(ROOT / 'configs' / 'batches' / 'movingai_source_maps.json')
    maps = batch['maps']
    assert len(maps) == 51
    assert sum(item['map']['category'] == 'maze' for item in maps) == 18
    assert sum(item['map']['category'] == 'random' for item in maps) == 21
    assert sum(item['map']['category'] == 'rooms' for item in maps) == 12
    assert all(item['map']['source'] == 'movingai' for item in maps)
    assert all(item['map']['map_name'].endswith('.map') for item in maps)


def test_batch_summary_filename_uses_final_experiment_parameters():
    case = {
        "map": {"source": "movingai", "category": "maze", "map_name": "maze_corridor1_32.map"},
        "scenario": {"start_seed": 2026},
        "simulation": {"algorithm_seed": 2026, "max_steps": "2n"},
        "algorithms": {
            "agent_a": {"name": "dfs", "handedness": "right"},
            "agent_b": {"name": "dfs", "handedness": "left"},
        },
    }
    filename = build_summary_filename(
        [case], timestamp="20261108_120000_000000", batch_fingerprint="1234567890abcdef"
    )
    assert filename.startswith("batch_dfs_R_vs_dfs_L_maze_corridor1_32_ss2026_as2026_steps2n_1cases_")
    assert filename.endswith("_12345678.csv")

    changed = json.loads(json.dumps(case))
    changed["simulation"]["algorithm_seed"] = 2027
    changed_filename = build_summary_filename(
        [changed], timestamp="20261108_120000_000000", batch_fingerprint="abcdef1234567890"
    )
    assert "as2027" in changed_filename
    assert changed_filename != filename


def test_summary_row_has_steps_over_2n(tmp_path):
    run_dir = tmp_path / 'run'
    run_dir.mkdir()
    (run_dir / 'experiment_metadata.json').write_text(json.dumps({
        'run_id': 'run_1', 'map_width': 32, 'map_height': 32,
        'map_free_cells': 700, 'common_component_size_n': 700,
        'agent_a_start': [1, 1], 'agent_b_start': [2, 2],
        'initial_distance': 2, 'started_at': '2026-01-01T00:00:00+00:00',
        'finished_at': '2026-01-01T00:00:02+00:00', 'status': 'success_adjacent',
        'experiment_conditions': {'example': True}
    }), encoding='utf-8')
    (run_dir / 'summary.json').write_text(json.dumps({
        'steps': 350, 'max_steps': 1400, 'status': 'success_adjacent',
        'success': True, 'final_distance': 1, 'elapsed_seconds': 2.0,
        'started_at': '2026-01-01T00:00:00+00:00', 'finished_at': '2026-01-01T00:00:02+00:00'
    }), encoding='utf-8')
    config = {
        'map': {'source': 'movingai', 'category': 'maze', 'map_name': 'test.map'},
        'scenario': {'start_seed': 1}, 'simulation': {'algorithm_seed': 1},
        'algorithms': {'agent_a': {'name': 'dfs'}, 'agent_b': {'name': 'bfs'}}
    }
    row, _ = row_from_result(1, config, run_dir, None)
    assert row['execution_status'] == "completed"
    assert row['two_n_steps'] == 1400
    assert row['steps_over_2n'] == 0.25
    assert row['steps_over_2n_percent'] == 25.0


def _write_batch_csv(path: Path, *, fingerprint: str, steps: str, run_id: str, started: str):
    fields = ['batch_name', 'batch_fingerprint', 'batch_status', 'case_index', 'case_name',
              'run_id', 'map_name', 'agent_a_algorithm', 'agent_b_algorithm',
              'start_seed', 'algorithm_seed', 'steps', 'success', 'started_at',
              'finished_at', 'elapsed_seconds', 'run_directory']
    row = {
        'batch_name': path.stem, 'batch_fingerprint': fingerprint, 'batch_status': 'completed',
        'case_index': '1', 'case_name': 'case', 'run_id': run_id, 'map_name': 'map32',
        'agent_a_algorithm': 'dfs', 'agent_b_algorithm': 'bfs', 'start_seed': '1',
        'algorithm_seed': '1', 'steps': steps, 'success': 'True', 'started_at': started,
        'finished_at': started, 'elapsed_seconds': '2.0', 'run_directory': f'run/{run_id}'
    }
    with path.open('w', newline='', encoding='utf-8-sig') as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerow(row)


def test_summary_dedup_deletes_only_identical_outcomes(tmp_path):
    a = tmp_path / 'batch_a.csv'
    b = tmp_path / 'batch_b.csv'
    _write_batch_csv(a, fingerprint='same', steps='10', run_id='r1', started='t1')
    _write_batch_csv(b, fingerprint='same', steps='10', run_id='r2', started='t2')
    assert _summary_file_info(a)[0] == 'same'
    assert _summary_file_info(a)[1] == _summary_file_info(b)[1]
    assert manage_batch_summaries(tmp_path, apply=True, yes=True) == 0
    assert len(list(tmp_path.glob('batch_*.csv'))) == 1


def test_summary_dedup_keeps_same_params_with_different_outcomes(tmp_path):
    a = tmp_path / 'batch_a.csv'
    b = tmp_path / 'batch_b.csv'
    _write_batch_csv(a, fingerprint='same', steps='10', run_id='r1', started='t1')
    _write_batch_csv(b, fingerprint='same', steps='11', run_id='r2', started='t2')
    manage_batch_summaries(tmp_path, apply=True, yes=True)
    assert len(list(tmp_path.glob('batch_*.csv'))) == 2


def test_batch_summary_uses_short_algorithm_labels_and_cut_dfs_diagnostics(tmp_path):
    from tools.batch_experiment_manager import row_from_result
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    (run_dir / "experiment_metadata.json").write_text(json.dumps({
        "algorithm_a": "cut_dfs_L",
        "algorithm_b": "short_dfs_R",
        "algorithm_a_runtime_config": {"pruned_cell_count": 12, "prune_events": 2},
        "algorithm_b_runtime_config": {},
        "common_component_size_n": 20,
        "algorithm_a_start": [0, 0],
        "algorithm_b_start": [4, 4],
    }), encoding="utf-8")
    (run_dir / "summary.json").write_text(json.dumps({"steps": 8, "status": "success_diagonal", "success": True}), encoding="utf-8")
    config = {
        "experiment_name": "cut-test",
        "map": {"source": "generated", "width": 5, "height": 5},
        "scenario": {"start_seed": 1},
        "algorithms": {
            "agent_a": {"name": "cut_dfs", "handedness": "left"},
            "agent_b": {"name": "short_dfs", "handedness": "right"},
        },
        "simulation": {"algorithm_seed": 1},
    }
    row, _ = row_from_result(1, config, run_dir, None)
    assert row["agent_a_algorithm"] == "cut_dfs_L"
    assert row["agent_b_algorithm"] == "short_dfs_R"
    assert row["agent_a_pruned_cell_count"] == 12
    assert row["agent_a_prune_events"] == 2
    assert row["status"] == "success_diagonal"


def test_batch_outcome_counts_separate_simulation_failures_from_execution_errors():
    rows = [
        {"success": True, "status": "success_adjacent", "error": ""},
        {"success": False, "status": "timeout", "error": ""},
        {"success": "", "status": "error", "error": "ValueError: runner failed"},
        {"success": "", "status": "", "execution_status": "incomplete", "error": ""},
    ]
    assert _batch_outcome_counts(rows) == {
        "execution_errors": 2,
        "simulation_successes": 1,
        "simulation_failures": 1,
        "simulation_unknown": 0,
    }


def test_case_names_are_fully_derived_from_effective_parameters():
    base = {
        "experiment_name": "base",
        "map": {"source": "movingai", "category": "maze", "map_name": "base.map"},
        "scenario": {"start_seed": 0},
        "algorithms": {
            "agent_a": {"name": "dfs", "handedness": "left"},
            "agent_b": {"name": "dfs", "handedness": "right"},
        },
        "simulation": {"max_steps": "2n", "algorithm_seed": 0},
    }
    batch = {
        "maps": [{"name": "MANUAL_MAP_LABEL", "map": {
            "source": "movingai", "category": "maze", "map_name": "maze512-1-0.map"
        }}],
        "algorithm_pairs": [{"name": "MANUAL_PAIR_LABEL",
            "agent_a": {"name": "edge", "handedness": "right"},
            "agent_b": {"name": "edge", "handedness": "left"}}],
        "seeds": [{"name": "MANUAL_SEED_LABEL", "start_seed": 2026, "algorithm_seed": 2027}],
    }
    case = expand_cases(batch, base)[0]
    assert case["experiment_name"] == "maze512-1-0_edge_R_edge_L_s2026_a2027"
    assert "MANUAL" not in case["experiment_name"]
