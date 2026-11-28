"""Grant the existing runtime account read-only access to validated Tinix staging."""

import argparse

from arango import ArangoClient

from backend.core.config import AppSettings
from database.config import Settings
from pipelines.tinix.import_arango import safe_database


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", default="tinix_staging_20261025")
    args = parser.parse_args()
    safe_database(args.database)
    operator = Settings.load()
    runtime = AppSettings.load().database
    if runtime.username == "root" or runtime.database == args.database:
        raise ValueError("A separate dataset and non-root runtime account are required")
    client = ArangoClient(hosts=operator.url)
    try:
        db = client.db(args.database, username=operator.username, password=operator.password)
        marker = db.collection("tn_import_runs").get("source")
        if not marker or marker.get("status") != "validated":
            raise ValueError("Only validated staging may be read by runtime")
        db.collection("tn_jobs").add_index(
            {"type": "persistent", "fields": ["year", "_key"], "name": "idx_tinix_year_keys"}
        )
        system = client.db("_system", username=operator.username, password=operator.password)
        system.update_permission(runtime.username, "ro", args.database)
        system.update_permission(runtime.username, "ro", args.database, "*")
        reader = client.db(args.database, username=runtime.username, password=runtime.password)
        assert reader.collection("tn_jobs").count() == marker["counts"]["tn_jobs"]
        print("Validated Tinix read-only grant; application database permissions unchanged")
    finally:
        client.close()


if __name__ == "__main__":
    main()
