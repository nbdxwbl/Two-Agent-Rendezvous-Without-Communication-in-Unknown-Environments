import json
import tempfile
import unittest
from pathlib import Path
from dual_agent_viewer.catalog import scan_experiment_root

class CatalogTests(unittest.TestCase):
    def test_scan_experiment_root_and_fields(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp) / "dfs" / "maze32" / "run_001"
            run.mkdir(parents=True)
            (run / "experiment_metadata.json").write_text(json.dumps({
                "run_id":"R001", "algorithm_a":"dfs", "algorithm_b":"god_bfs",
                "map_id":"maze_corridor1_32", "map_source":"movingai", "map_width":32,"map_height":32,
                "common_component_size_n":100, "agent_a_start":[1,2],"agent_b_start":[8,9],
                "algorithm_seed":2026, "algorithm_a_config":{"handedness":"left"}
            }), encoding="utf-8")
            (run / "summary.json").write_text(json.dumps({"status":"success_adjacent","success":True,"steps":40,"elapsed_seconds":0.2}),encoding="utf-8")
            (run / "map_snapshot.map").write_text("type octile\nheight 2\nwidth 2\nmap\n..\n..\n",encoding="utf-8")
            (run / "steps.jsonl").write_text("{}\n",encoding="utf-8")
            entries,warnings=scan_experiment_root(tmp)
            self.assertEqual(len(entries),1)
            e=entries[0]
            self.assertEqual(e.ratio_2n,0.2)
            self.assertEqual(e.algorithm_pair,"DFS/左手  vs  GOD_BFS")
            self.assertTrue(e.replayable)
            self.assertEqual(e.start_a,"(1,2)")
            self.assertEqual(warnings,[])

    def test_incomplete_run_kept_but_not_replayable(self):
        with tempfile.TemporaryDirectory() as tmp:
            run=Path(tmp)/"run_x";run.mkdir()
            (run/"summary.json").write_text(json.dumps({"steps":10,"status":"timeout"}),encoding="utf-8")
            entries,warnings=scan_experiment_root(tmp)
            self.assertEqual(len(entries),1)
            self.assertFalse(entries[0].replayable)
            self.assertTrue(warnings)

if __name__ == "__main__": unittest.main()
