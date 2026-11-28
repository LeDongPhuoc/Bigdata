"""Operator publishing of verified Spark aggregates and an idempotent search view."""

import argparse
import hashlib
import json
from pathlib import Path

from arango import ArangoClient

from database.config import Settings


def configure_search(db):
    name = "job_terms_v1"
    if not any(a["name"].split("::")[-1] == name for a in db.analyzers()):
        db.create_analyzer(
            name,
            "text",
            properties={
                "locale": "en.UTF-8",
                "case": "lower",
                "accent": False,
                "stemming": False,
                "stopwords": [],
            },
            features=["frequency", "norm", "position"],
        )
    if not any(v["name"] == "tn_job_search" for v in db.views()):
        db.create_arangosearch_view(
            "tn_job_search",
            properties={
                "links": {
                    "tn_jobs": {
                        "includeAllFields": False,
                        "fields": {
                            "job_title": {"analyzers": [name]},
                            "company_name": {"analyzers": [name]},
                        },
                    }
                },
                "storedValues": [{"fields": ["_key", "year"]}],
                "primarySort": [{"field": "_key", "direction": "asc"}],
            },
        )
    # Force the initial commit before advertising readiness; does not alter documents.
    indexed = list(
        db.aql.execute(
            "FOR j IN tn_job_search SEARCH true OPTIONS {waitForSync:true} COLLECT WITH COUNT "
            "INTO n RETURN n",
            max_runtime=5,
        )
    )[0]
    if indexed != db.collection("tn_jobs").count():
        raise ValueError("Search view is not synchronized with the source")
    return indexed


def publish(db, run):
    receipt = json.loads((run / "manifest.json").read_text(encoding="utf-8"))
    content = (run / "market.json").read_bytes()
    if (
        receipt["status"] != "validated_market_v1"
        or hashlib.sha256(content).hexdigest() != receipt["market_sha256"]
    ):
        raise ValueError("Invalid Spark market receipt")
    marker = db.collection("tn_import_runs").get("source")
    if (
        not marker
        or marker["status"] != "validated"
        or marker["manifest_sha256"] != receipt["source_manifest_sha256"]
        or marker["dataset_run"] != receipt["source_run"]
    ):
        raise ValueError("Spark result belongs to another source version")
    payload = json.loads(content)
    if payload["denominator"] != db.collection("tn_jobs").count():
        raise ValueError("Spark and database denominators differ")
    for key, data in [("market_v1", payload), ("market_v1_receipt", receipt)]:
        doc = {
            "_key": key,
            "dataset_run": receipt["source_run"],
            "data": data,
            "source_manifest_sha256": receipt["source_manifest_sha256"],
            "market_sha256": receipt["market_sha256"],
        }
        db.collection("tn_analytics").insert(doc, overwrite=True)
    return receipt


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("run", type=Path)
    parser.add_argument("--database", default="tinix_staging_20261025")
    args = parser.parse_args()
    if not args.database.startswith("tinix_staging_"):
        raise ValueError("Publishing requires a dedicated dataset database")
    settings = Settings.load()
    db = ArangoClient(hosts=settings.url, request_timeout=300).db(
        args.database, username=settings.username, password=settings.password
    )
    receipt = publish(db, args.run.resolve())
    indexed = configure_search(db)
    print(
        json.dumps(
            {
                "published": True,
                "spark_application_id": receipt["application_id"],
                "indexed_jobs": indexed,
                "source_version": receipt["source_manifest_sha256"],
            }
        )
    )


if __name__ == "__main__":
    main()
