from __future__ import annotations

import csv
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools.batch_experiment_manager import SUMMARY_FIELDS
from tools.verification_batch_manager import (
    CSV_FIELDS,
    _automatic_verification_name,
    _verification_fingerprint,
    prepare_cases,
    run_verification,
)


def test_all_maps_verification_config_expands_all_active_registry_maps():
    config, _registry, entries, cases = prepare_cases(
        ROOT / "configs" / "batches" / "all_maps_verification.json"
    )

    assert "verification_name" not in config
    assert config["output_dir"] == "results/verification"
    generated = _automatic_verification_name(
        cases,
        timestamp="preview",
        verification_fingerprint=_verification_fingerprint(cases, entries),
    )
    assert generated.startswith("batch_greedy_R_vs_wait_L_60maps_")
    assert generated.endswith("_preview_" + _verification_fingerprint(cases, entries)[:8])
    assert len(entries) == 60
    assert len(cases) == 60
    assert CSV_FIELDS == SUMMARY_FIELDS
    assert {entry["category"] for entry in entries} == {"maze", "random", "rooms"}
    assert sum(entry["category"] == "maze" for entry in entries) == 21
    assert sum(entry["category"] == "random" for entry in entries) == 24
    assert sum(entry["category"] == "rooms" for entry in entries) == 15
    assert all(case["map"]["registry_map_id"] for case in cases)
    assert all(case["simulation"]["max_steps"] == "2n" for case in cases)


def test_verification_runner_writes_only_final_csv_and_json(tmp_path):
    base_config = ROOT / "configs" / "experiments" / "movingai_source_map_example.json"
    registry_path = ROOT / "maps" / "map_registry.json"
    output_dir = tmp_path / "verification"
    config = {
        "base_config": str(base_config),
        "map_registry": {
            "path": str(registry_path),
            "active_only": True,
            "categories": ["maze"],
            "map_ids": ["maze_corridor1_32"],
        },
        "algorithm_pairs": [
            {
                "agent_a": {"name": "wait"},
                "agent_b": {"name": "wait"},
            }
        ],
        "seeds": [
            {"name": "seed2026", "start_seed": 2026, "algorithm_seed": 2026}
        ],
        "overrides": {
            "simulation": {"max_steps": 1},
            "visualization": {"mode": "headless"},
        },
        "output_dir": str(output_dir),
    }
    config_path = tmp_path / "verification_config.json"
    config_path.write_text(
        json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    csv_path, report_path = run_verification(config_path)

    assert csv_path.is_file()
    assert report_path.is_file()
    assert sorted(path.suffix for path in output_dir.iterdir()) == [".csv", ".json"]
    assert not (tmp_path / "results").exists()

    with csv_path.open("r", newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        assert reader.fieldnames == SUMMARY_FIELDS
        rows = list(reader)
    assert len(rows) == 1
    assert rows[0]["map_name"] == "maze_corridor1_32.map"
    assert rows[0]["run_id"].startswith("run_")
    assert rows[0]["batch_name"].startswith("batch_")
    assert rows[0]["batch_status"] == "completed"
    assert rows[0]["run_directory"] == ""
    assert rows[0]["execution_status"] == "completed"
    assert rows[0]["status"] == "timeout"
    assert rows[0]["success"] == "False"
    assert rows[0]["agent_a_start"].startswith("[")
    assert "verification_name" not in rows[0]
    assert "scenario_id" not in rows[0]

    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert report["batch_name"] == rows[0]["batch_name"]
    assert report["batch_status"] == "completed"
    assert "verification_name" not in report
    assert report["active_map_count"] == 1
    assert report["expanded_case_count"] == 1
    assert report["success_count"] == 0
    assert report["failure_count"] == 1
    assert report["storage_policy"]["step_records_saved"] is False
    assert report["storage_policy"]["per_run_directories_created"] is False
    assert report["storage_policy"]["scenario_files_saved"] is False
