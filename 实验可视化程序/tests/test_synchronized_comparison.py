import unittest

import matplotlib
matplotlib.use("Agg")

from dual_agent_viewer.replay_window import ExperimentComparisonReplayWindow


class SynchronizedComparisonTests(unittest.TestCase):
    def test_successful_run_freezes_at_its_success_frame(self):
        self.assertEqual(
            ExperimentComparisonReplayWindow._synchronized_target_index(25, 100, 12),
            12,
        )
        self.assertEqual(
            ExperimentComparisonReplayWindow._synchronized_target_index(8, 100, 12),
            8,
        )

    def test_run_without_success_tracks_shared_round_and_clamps_at_end(self):
        self.assertEqual(
            ExperimentComparisonReplayWindow._synchronized_target_index(25, 10, None),
            9,
        )
        self.assertEqual(
            ExperimentComparisonReplayWindow._synchronized_target_index(8, 100, None),
            8,
        )


if __name__ == "__main__":
    unittest.main()
