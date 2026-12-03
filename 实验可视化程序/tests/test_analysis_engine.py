from core.analysis_engine import deduplicate_records, normalize_record, summarize, map_summary


def sample(run_id, success=True, steps=100, n=100, algorithm="dfs", map_name="maze32"):
    return {
        "run_id": run_id, "success": success, "status": "success_adjacent" if success else "max_steps_reached",
        "steps": steps, "common_component_size_n": n, "map_name": map_name,
        "agent_a_algorithm": algorithm, "agent_b_algorithm": algorithm,
    }


def test_success_only_efficiency_and_denominator():
    rows = [sample("a", True, 100, 100), sample("b", True, 200, 100), sample("c", False, 200, 100)]
    stats = summarize(rows)
    assert stats["total"] == 3
    assert stats["successes"] == 2
    assert stats["failures"] == 1
    assert stats["success_rate"] == 2 / 3
    assert stats["mean_efficiency"] == 0.75
    assert stats["efficiency_n"] == 2


def test_efficiency_missing_when_2n_invalid():
    row = normalize_record({"run_id": "x", "success": True, "steps": 5, "common_component_size_n": 0})
    assert row["efficiency"] is None


def test_status_can_infer_success():
    row = normalize_record({"run_id": "x", "status": "success_same_cell", "steps": 10, "common_component_size_n": 20})
    assert row["success_bool"] is True
    assert row["efficiency"] == 0.25


def test_failed_run_efficiency_is_excluded():
    row = normalize_record({"run_id": "x", "success": False, "steps": 10, "common_component_size_n": 20})
    assert row["efficiency"] is None


def test_deduplicate_csv_and_folder_by_run_id_prefer_folder():
    csv_row = {"run_id": "same", "map_name": "maze32", "source_type": "batch_csv", "steps": 10}
    folder_row = {"run_id": "same", "map_name": "maze32", "source_type": "experiment_folder", "steps": 11}
    rows, removed = deduplicate_records([csv_row, folder_row])
    assert removed == 1
    assert len(rows) == 1
    assert rows[0]["steps"] == 11


def test_records_without_run_id_are_not_silently_collapsed():
    rows, removed = deduplicate_records([{"map_name": "a"}, {"map_name": "a"}])
    assert len(rows) == 2
    assert removed == 0


def test_map_summary_keeps_failure_in_success_rate():
    rows = [sample("a", True, 100, 100), sample("b", False, 200, 100)]
    result = map_summary(rows)[0]
    assert result["runs"] == 2
    assert result["success_rate"] == 0.5
    assert result["mean_efficiency"] == 0.5
    assert result["efficiency_n"] == 1


def test_known_terminal_failure_status_counts_as_failure_when_flag_missing():
    row = normalize_record({"run_id": "x", "status": "max_steps_reached", "steps": 100, "common_component_size_n": 50})
    assert row["success_bool"] is False
    assert row["efficiency"] is None


def test_initial_heading_pair_is_normalized_from_batch_fields():
    row = normalize_record({
        "run_id": "heading-1",
        "agent_a_heading": "NORTH",
        "agent_b_heading": "down",
        "success": True,
        "steps": 20,
        "common_component_size_n": 20,
    })
    assert row["agent_a_initial_heading"] == "up"
    assert row["agent_b_initial_heading"] == "down"
    assert row["initial_mode_label"] == "up_down"
    assert row["initial_mode_complete"] is True


def test_initial_heading_pair_can_be_read_from_json_config():
    row = normalize_record({
        "run_id": "heading-2",
        "algorithm_a_config": '{"initial_heading":"left","handedness":"left"}',
        "algorithm_b_config": {"initial_heading": "right", "handedness": "right"},
    })
    assert row["agent_a_initial_heading"] == "left"
    assert row["agent_b_initial_heading"] == "right"
    assert row["initial_mode_label"] == "left_right"


def test_missing_initial_heading_is_not_guessed():
    row = normalize_record({"run_id": "heading-3", "agent_a_heading": "up"})
    assert row["agent_a_initial_heading"] == "up"
    assert row["agent_b_initial_heading"] == ""
    assert row["initial_mode_label"] == "up_未知"
    assert row["initial_mode_complete"] is False


def test_heading_pair_falls_back_to_run_folder_label():
    row = normalize_record({"run_id": "heading-4", "heading_pair": "right_left"})
    assert row["agent_a_initial_heading"] == "right"
    assert row["agent_b_initial_heading"] == "left"
    assert row["initial_mode_label"] == "right_left"


def test_algorithm_handedness_suffix_is_not_duplicated():
    row = normalize_record({
        "run_id": "label-1",
        "agent_a_algorithm": "explore_corner_R (right) (right)",
        "agent_b_algorithm": "explore_corner_L (left)",
        "agent_a_handedness": "right",
        "agent_b_handedness": "left",
    })
    assert row["agent_a_algorithm"] == "explore_corner_R"
    assert row["agent_b_algorithm"] == "explore_corner_L"
    normalized_again = normalize_record(row)
    assert normalized_again["algorithm_pair_label"] == row["algorithm_pair_label"]


def test_generic_algorithm_keeps_one_handedness_label_for_disambiguation():
    row = normalize_record({
        "run_id": "label-2",
        "agent_a_algorithm": "short_dfs",
        "agent_b_algorithm": "short_dfs",
        "agent_a_handedness": "left",
        "agent_b_handedness": "right",
    })
    assert row["agent_a_algorithm"] == "short_dfs (left)"
    assert row["agent_b_algorithm"] == "short_dfs (right)"
    assert normalize_record(row)["algorithm_pair_label"] == row["algorithm_pair_label"]


def test_normalize_record_includes_viewer_detail_fields_without_guessing():
    row = normalize_record({
        "map_id": "maze512-32-0",
        "map_width": 512,
        "map_height": 512,
        "status": "success_adjacent",
        "success": True,
        "steps": 2497,
        "max_steps": 507680,
        "step_limit_rule": "2n",
        "agent_a_algorithm": "dfs",
        "agent_b_algorithm": "dfs",
        "agent_a_algorithm_seed": 2026,
        "agent_b_algorithm_seed": 2027,
        "algorithm_a_config": {
            "handedness": "left", "initial_heading": "up",
            "branch_order": "left_forward_right", "wall_following": "left_hand",
        },
        "algorithm_b_config": {
            "handedness": "right", "initial_heading": "up",
            "branch_order": "right_forward_left", "wall_following": "right_hand",
        },
        "scenario": {"start_seed": 2026},
    })
    assert row["map_width"] == 512
    assert row["map_height"] == 512
    assert row["map_size_sort"] == 512000512
    assert row["max_steps"] == 507680
    assert row["common_component_size_n"] == 253840
    assert row["two_n_steps"] == 507680
    assert row["algorithm_seed_label"] == "A:2026 / B:2027"
    assert row["start_seed"] == 2026
    assert "左优先" in row["algorithm_parameters_label"]
    assert "右优先" in row["algorithm_parameters_label"]
    assert "L→F→R" in row["algorithm_parameters_label"]


def test_normalize_record_does_not_infer_n_without_two_n_rule():
    row = normalize_record({"max_steps": 1000, "status": "timeout"})
    assert row["max_steps"] == 1000
    assert row["common_component_size_n"] is None
    assert row["two_n_steps"] is None
