import json
import os
import shutil
import sqlite3
import tempfile
import unittest
from datetime import datetime, timezone
from unittest.mock import patch
from agy_stats.cli import (
    resolve_paths,
    resolve_all_paths,
    get_token_stats,
    get_overview_stats,
    get_available_dates,
    load_conversation_titles,
)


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

    def _create_session_dir(self, root, conv_id, title, records):
        os.makedirs(root, exist_ok=True)
        db_path = os.path.join(root, "conversation_summaries.db")
        conn = sqlite3.connect(db_path)
        conn.execute("CREATE TABLE IF NOT EXISTS conversation_summaries (conversation_id TEXT, title TEXT)")
        conn.execute("INSERT INTO conversation_summaries VALUES (?, ?)", (conv_id, title))
        conn.commit()
        conn.close()

        log_dir = os.path.join(root, "brain", conv_id, ".system_generated", "logs")
        os.makedirs(log_dir, exist_ok=True)
        with open(os.path.join(log_dir, "transcript.jsonl"), "w", encoding="utf-8") as f:
            for r in records:
                f.write(json.dumps(r) + "\n")

    def test_resolve_all_paths_expands_orca_sessions_parent(self):
        sessions_root = os.path.join(self.test_dir, "agy-sessions")
        s1 = os.path.join(sessions_root, "hash_a")
        s2 = os.path.join(sessions_root, "hash_b")
        now_iso = datetime.now(timezone.utc).isoformat()
        self._create_session_dir(s1, "conv_a", "Session A", [
            {"created_at": now_iso, "input_tokens": 10, "output_tokens": 5, "cache_read_tokens": 20}
        ])
        self._create_session_dir(s2, "conv_b", "Session B", [
            {"created_at": now_iso, "input_tokens": 30, "output_tokens": 15, "cache_read_tokens": 40}
        ])

        sources = resolve_all_paths(sessions_root)
        self.assertEqual(len(sources), 2)
        db_paths = [db for db, _ in sources]
        log_dirs = [ld for _, ld in sources]

        titles = load_conversation_titles(db_paths)
        self.assertEqual(titles["conv_a"], "Session A")
        self.assertEqual(titles["conv_b"], "Session B")

        stats = get_token_stats(mode="24h", db_path=db_paths, log_dir=log_dirs)
        self.assertEqual(stats["total_input"], 40)
        self.assertEqual(stats["total_output"], 20)
        self.assertEqual(stats["total_cache"], 60)
        self.assertEqual(stats["grand_total"], 120)
        self.assertEqual(stats["total_calls"], 2)
        self.assertEqual(stats["active_sessions_count"], 2)

        s24, s7, s30 = get_overview_stats(db_path=db_paths, log_dir=log_dirs)
        self.assertEqual(s24["grand_total"], 120)
        self.assertEqual(s7["grand_total"], 120)
        self.assertEqual(s30["grand_total"], 120)
        self.assertGreaterEqual(len(get_available_dates(log_dirs)), 1)

    def test_resolve_all_paths_default_aggregates_cli_and_orca(self):
        legacy_dir = os.path.join(self.test_dir, "legacy-cli")
        orca_dir = os.path.join(self.test_dir, "orca-sessions")
        orca_s1 = os.path.join(orca_dir, "sess_hash_1")
        now_iso = datetime.now(timezone.utc).isoformat()
        self._create_session_dir(legacy_dir, "conv_legacy", "Legacy", [
            {"created_at": now_iso, "input_tokens": 1, "output_tokens": 2, "cache_read_tokens": 3}
        ])
        self._create_session_dir(orca_s1, "conv_orca", "Orca", [
            {"created_at": now_iso, "input_tokens": 4, "output_tokens": 5, "cache_read_tokens": 6}
        ])

        env_clean = {k: v for k, v in os.environ.items() if k != "ANTIGRAVITY_DATA_DIR"}
        with patch.dict(os.environ, env_clean, clear=True), \
             patch("agy_stats.cli.os.path.expanduser", return_value=legacy_dir), \
             patch("agy_stats.cli.get_default_orca_sessions_dir", return_value=orca_dir):
            sources = resolve_all_paths()
            self.assertEqual(len(sources), 2)


if __name__ == "__main__":
    unittest.main()
