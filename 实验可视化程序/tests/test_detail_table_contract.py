import ast
from pathlib import Path


APP = Path(__file__).resolve().parents[1] / "ui" / "app.py"


def _detail_columns():
    tree = ast.parse(APP.read_text(encoding="utf-8"))
    analyzer = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "AnalyzerApp")
    method = next(node for node in analyzer.body if isinstance(node, ast.FunctionDef) and node.name == "_build_details")
    assignments = [node for node in ast.walk(method) if isinstance(node, ast.Assign)]
    cols = next(node.value for node in assignments if any(isinstance(t, ast.Name) and t.id == "cols" for t in node.targets))
    return {item.value for item in cols.elts if isinstance(item, ast.Constant)}


def test_detail_table_hides_requested_columns_and_keeps_core_metrics():
    columns = _detail_columns()
    assert {"map", "category", "size", "algo", "mode", "steps", "max_steps", "eff", "algo_seed", "start_seed", "god", "ogr", "runtime"} <= columns
    assert not ({"params", "a_heading", "b_heading", "status", "n", "two_n", "start_a", "start_b", "run_id"} & columns)


def test_detail_tree_is_sortable_and_double_click_replays():
    source = APP.read_text(encoding="utf-8")
    assert 'tree.heading(column, command=lambda k=key, c=column: self._sort_detail_table(k, c))' in source
    assert 'tree.bind("<Double-1>", self._on_detail_double_click)' in source
    assert 'self._open_trajectory(row)' in source
    assert 'tree.tag_configure("success", foreground="#15803d")' in source
    assert 'tree.tag_configure("failure", foreground="#dc2626")' in source


def test_windows_dpi_awareness_is_enabled_before_root_creation():
    source = APP.read_text(encoding="utf-8")
    assert "def _enable_windows_dpi_awareness" in source
    assert "SetProcessDpiAwarenessContext" in source
    assert "_enable_windows_dpi_awareness()\n    AnalyzerApp().mainloop()" in source


def test_selected_experiment_comparison_opens_two_run_map_replay():
    source = APP.read_text(encoding="utf-8")
    assert 'def compare_selected_details(self):' in source
    assert 'if len(selected) != 2:' in source
    assert 'ExperimentComparisonReplayWindow(' in source
    assert 'def compare_selected_detail_metrics(self):' in source
