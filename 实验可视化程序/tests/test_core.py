from pathlib import Path
import unittest

from dual_agent_viewer.data import ExperimentReader, find_experiment_folders
from dual_agent_viewer.state import ReplayController

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "sample_data" / "0f2a1559ea7ba55a"


class ReplayTests(unittest.TestCase):
    def test_sample_run_and_random_seek(self):
        reader = ExperimentReader(SAMPLE)
        try:
            self.assertEqual(reader.total_records, 2498)
            controller = ReplayController(reader)
            final_state = controller.seek(2497)
            self.assertEqual(final_state.step, 2497)
            self.assertEqual(final_state.distance, 1)
            self.assertEqual(final_state.status, "success_adjacent")
            self.assertEqual(len(final_state.route_a) // 2, 2498)
            self.assertEqual(len(final_state.route_b) // 2, 2498)
            earlier = controller.seek(123)
            self.assertEqual(earlier.step, 123)
            self.assertEqual(len(earlier.route_a) // 2, 124)
        finally:
            reader.close()

    def test_folder_scan_finds_sample(self):
        found = find_experiment_folders(ROOT / "sample_data")
        self.assertEqual(found, [SAMPLE.resolve()])


if __name__ == "__main__":
    unittest.main()
