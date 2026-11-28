"""Guard, exact money, idempotency and endpoint tests in a disposable database."""

import os
import unittest
import uuid
from decimal import Decimal

from arango import ArangoClient

from database.config import Settings
from pipelines.tinix.import_arango import (
    bulk,
    execute,
    money_minor,
    plain,
    prepare,
    safe_database,
    validate_endpoints,
)


class ImportRulesTests(unittest.TestCase):
    def test_database_guard(self):
        for name in ["job_referral", "_system", "tinix", "tinix_staging_bad-name"]:
            with self.assertRaises(ValueError):
                safe_database(name)
        self.assertEqual(safe_database("tinix_test_abc"), "tinix_test_abc")

    def test_money_exact_and_invalid_precision(self):
        self.assertEqual(money_minor(Decimal("9999999999999999.99")), 999999999999999999)
        self.assertEqual(plain({"price": Decimal("1000.25")}), {"price": "1000.25"})
        self.assertIsNone(money_minor(None))
        with self.assertRaises(ValueError):
            money_minor(Decimal("0.001"))


@unittest.skipUnless(os.environ.get("TINIX_ARANGO_TEST") == "1", "explicit isolated DB tests only")
class ImportDatabaseTests(unittest.TestCase):
    def setUp(self):
        self.settings = Settings.load()
        self.client = ArangoClient(hosts=self.settings.url, request_timeout=30)
        self.system = self.client.db(
            "_system", username=self.settings.username, password=self.settings.password
        )
        self.name = "tinix_test_" + uuid.uuid4().hex
        self.addCleanup(self.cleanup)
        self.db = prepare(self.system, self.client, self.settings, self.name, "test-digest")

    def cleanup(self):
        safe_database(self.name)
        if not self.name.startswith("tinix_test_"):
            raise ValueError("Only owned test DB may be deleted")
        try:
            if self.system.has_database(self.name):
                self.system.delete_database(self.name)
        finally:
            self.client.close()

    def test_idempotent_insert_and_owner_guard(self):
        docs = [
            {"_key": "j1", "money_minor": 999999999999999999, "money_exact": "9999999999999999.99"}
        ]
        self.assertEqual(bulk(self.db.collection("tn_jobs"), docs)["created"], 1)
        self.assertEqual(bulk(self.db.collection("tn_jobs"), docs)["ignored"], 1)
        self.assertEqual(self.db.collection("tn_jobs").count(), 1)
        self.assertEqual(self.db.collection("tn_jobs").get("j1")["money_minor"], 999999999999999999)
        index = {"type": "persistent", "fields": ["year"], "name": "idx_tinix_year"}
        first = self.db.collection("tn_jobs").add_index(index)
        again = self.db.collection("tn_jobs").add_index(index)
        self.assertEqual(first["id"], again["id"])
        plan = self.db.aql.explain("FOR j IN tn_jobs FILTER j.year==2025 RETURN j._key")
        self.assertTrue(any(node["type"] == "IndexNode" for node in plan["nodes"]))
        with self.assertRaisesRegex(ValueError, "owner/version"):
            prepare(self.system, self.client, self.settings, self.name, "other-digest")

    def test_missing_endpoint_detection_then_graph_traversal(self):
        self.db.collection("tn_jobs").insert({"_key": "j1"})
        self.db.collection("tn_job_skills").insert(
            {"_key": "edge1", "_from": "tn_jobs/j1", "_to": "tn_skills/python"}
        )
        self.assertEqual(validate_endpoints(self.db, "tn_job_skills", 1)["missing_endpoints"], 1)
        self.db.collection("tn_skills").insert({"_key": "python"})
        self.assertEqual(
            validate_endpoints(self.db, "tn_job_skills", 1), {"checked": 1, "missing_endpoints": 0}
        )
        result = execute(
            self.db, "FOR v IN 1..1 OUTBOUND 'tn_jobs/j1' GRAPH 'tinix_network' RETURN v._key"
        )
        self.assertEqual(result, ["python"])


if __name__ == "__main__":
    unittest.main()
