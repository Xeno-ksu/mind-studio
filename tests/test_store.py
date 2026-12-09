"""Project transactions release file handles on success and on failure."""
from pathlib import Path
import sqlite3
import tempfile
import unittest

from job_store import JobStore


class StoreConnectionTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory(prefix="mindcut-connection-test-")
        self.addCleanup(self.folder.cleanup)
        self.store = JobStore(Path(self.folder.name) / "studio.sqlite3")

    def test_transaction_commits_and_releases_the_connection(self):
        with self.store.connect() as connection:
            connection.execute("INSERT INTO presets VALUES (?, ?)", ("kept", "{}"))
        with self.assertRaises(sqlite3.ProgrammingError):
            connection.execute("SELECT 1")
        with self.store.connect() as verification:
            self.assertEqual(verification.execute("SELECT id FROM presets").fetchall(), [("kept",)])

    def test_failed_transaction_rolls_back_and_releases_the_connection(self):
        with self.assertRaisesRegex(RuntimeError, "test failure"):
            with self.store.connect() as connection:
                connection.execute("INSERT INTO presets VALUES (?, ?)", ("rolled-back", "{}"))
                raise RuntimeError("test failure")
        with self.assertRaises(sqlite3.ProgrammingError):
            connection.execute("SELECT 1")
        with self.store.connect() as verification:
            self.assertEqual(verification.execute("SELECT COUNT(*) FROM presets").fetchone()[0], 0)


if __name__ == "__main__":
    unittest.main()
