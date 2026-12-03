from algorithms.dfs import DepthFirstExplorationPolicy
from algorithms.cut_dfs import CutDFS
from simulation.records import Action, CellState


class NoLinearSearchList(list):
    def __contains__(self, item):
        raise AssertionError("linear list membership should not be used")

    def index(self, item, *args):
        raise AssertionError("linear list index should not be used")


def test_pending_backtrack_uses_expected_parent_position_without_linear_search():
    policy = DepthFirstExplorationPolicy("left")
    policy._stack = NoLinearSearchList([(0, 0), (0, 1), (1, 1)])
    policy._pending = ((1, 1), (0, 1), "backtrack")

    policy._reconcile_pending((0, 1))

    assert policy._stack == [(0, 0), (0, 1)]
    assert policy._stack_position_index((0, 1)) == 1
    assert policy._stack_position_index((1, 1)) is None


def test_stack_index_tracks_append_truncate_and_external_list_replacement():
    policy = DepthFirstExplorationPolicy("right")
    policy._set_stack([(0, 0), (1, 0)])
    policy._append_stack((2, 0))
    assert policy._stack_position_index((2, 0)) == 2

    policy._truncate_stack(1)
    assert policy.search_stack == ((0, 0), (1, 0))
    assert policy._stack_position_index((2, 0)) is None

    # Preserve compatibility with test harnesses/extensions that replace the
    # internal list directly rather than using the internal mutation helpers.
    policy._stack = [(4, 4), (5, 4)]
    assert policy._stack_position_index((5, 4)) == 1


