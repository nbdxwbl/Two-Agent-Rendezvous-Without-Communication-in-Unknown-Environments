import math

from core.table_sorting import sort_rows


def test_numeric_sort_and_missing_always_last():
    rows = [{"v": 3}, {"v": None}, {"v": 1}, {"v": ""}, {"v": 2}]
    assert [r["v"] for r in sort_rows(rows, "v", numeric=True)] == [1, 2, 3, None, ""]
    assert [r["v"] for r in sort_rows(rows, "v", numeric=True, descending=True)] == [3, 2, 1, None, ""]


def test_text_sort_is_case_insensitive():
    rows = [{"name": "beta"}, {"name": "Alpha"}, {"name": "charlie"}]
    assert [r["name"] for r in sort_rows(rows, "name")] == ["Alpha", "beta", "charlie"]


def test_invalid_numeric_values_are_missing():
    rows = [{"v": "bad"}, {"v": 2}, {"v": float("nan")}, {"v": 1}]
    ordered = [r["v"] for r in sort_rows(rows, "v", numeric=True)]
    assert ordered[:3] == [1, 2, "bad"]
    assert math.isnan(ordered[3])
