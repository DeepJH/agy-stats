import json
import os
import shutil
import tempfile
import unittest
from datetime import datetime, timezone
from agy_stats.cli import resolve_paths, get_token_stats, get_overview_stats


class TestStatsAggregator(unittest.TestCase):
    def setUp(self):
        self.test_dir = tempfile.mkdtemp()
        self.brain_dir = os.path.join(self.test_dir, "brain")
        os.makedirs(self.brain_dir, exist_ok=True)

    def tearDown(self):
        shutil.rmtree(self.test_dir)

    def test_resolve_paths_custom(self):
        db_path, log_dir = resolve_paths(self.test_dir)
        self.assertEqual(db_path, os.path.join(self.test_dir, "conversation_summaries.db"))
        self.assertEqual(log_dir, os.path.join(self.test_dir, "brain"))

    def test_get_token_stats_with_mock_log(self):
        sess_dir = os.path.join(self.brain_dir, "sess_12345", ".system_generated", "logs")
        os.makedirs(sess_dir, exist_ok=True)
        log_file = os.path.join(sess_dir, "transcript.jsonl")

        now_iso = datetime.now(timezone.utc).isoformat()
        records = [
            {"created_at": now_iso, "input_tokens": 100, "output_tokens": 50, "cache_read_tokens": 300},
            {"created_at": now_iso, "input_tokens": 200, "output_tokens": 80, "cache_read_tokens": 400},
        ]
        with open(log_file, "w", encoding="utf-8") as f:
            for r in records:
                f.write(json.dumps(r) + "\n")

        stats = get_token_stats(mode="24h", log_dir=self.brain_dir)
        self.assertEqual(stats["total_input"], 300)
        self.assertEqual(stats["total_output"], 130)
        self.assertEqual(stats["total_cache"], 700)
        self.assertEqual(stats["grand_total"], 1130)
        self.assertEqual(stats["total_calls"], 2)
        self.assertEqual(len(stats["sessions"]), 1)
        self.assertEqual(stats["sessions"][0]["id"], "sess_12345")


if __name__ == "__main__":
    unittest.main()
