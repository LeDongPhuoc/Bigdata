"""Verify attempt isolation and commit safety using workspace-only temporary files."""

import tempfile
import unittest
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
from pyspark.sql import Row

from pipelines.tinix.partition_writer import commit_attempts, write_attempt

ROOT = Path(__file__).resolve().parents[1]


class PartitionWriterTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=ROOT / "build", prefix="writer-test-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.attempts = self.root / "jobs.attempts"
        self.attempts.mkdir()
        self.target = self.root / "jobs.parquet"
        self.schema = pa.schema([pa.field("id", pa.int64())])

    def attempt(self, partition, values, attempt=0):
        return write_attempt(partition, iter(values), self.attempts, self.schema, 1, attempt)

    def test_retry_selects_only_successful_attempt_and_empty_partition(self):
        old = self.attempt(0, [Row(id=999)], 0)
        new = self.attempt(0, [Row(id=1), Row(id=2)], 1)
        empty = self.attempt(1, [], 2)
        metadata = commit_attempts(self.target, self.attempts, [new, empty], 2, self.schema)
        self.assertEqual(metadata["rows"], 2)
        self.assertEqual(pq.read_table(self.target).column("id").to_pylist(), [1, 2])
        self.assertTrue((self.attempts / old["attempt_file"]).exists())
        with self.assertRaises(FileExistsError):
            commit_attempts(self.target, self.attempts, [new, empty], 2, self.schema)

    def test_failed_write_cannot_publish_and_can_retry(self):
        def failing_rows():
            yield Row(id=1)
            raise RuntimeError("injected worker failure")

        with self.assertRaisesRegex(RuntimeError, "injected"):
            self.attempt(0, failing_rows())
        self.assertFalse(self.target.exists())
        self.assertTrue(list(self.attempts.glob("*.part")))
        success = self.attempt(0, [Row(id=2)], 1)
        commit_attempts(self.target, self.attempts, [success], 1, self.schema)
        self.assertEqual(pq.read_table(self.target).column("id").to_pylist(), [2])

    def test_missing_and_duplicate_partitions_rejected_before_commit(self):
        part = self.attempt(0, [Row(id=1)])
        for metadata in [[part], [part, part]]:
            with self.assertRaisesRegex(ValueError, "partition"):
                commit_attempts(self.target, self.attempts, metadata, 2, self.schema)
        self.assertFalse(self.target.exists())

    def test_tampered_attempt_rejected(self):
        part = self.attempt(0, [Row(id=1)])
        part["sha256"] = "invalid"
        with self.assertRaisesRegex(ValueError, "integrity"):
            commit_attempts(self.target, self.attempts, [part], 1, self.schema)
        self.assertFalse(self.target.exists())


if __name__ == "__main__":
    unittest.main()
