"""Import verified Tinix into an isolated staging DB; never the application DB."""

import argparse
import json
import re
import time
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

import pyarrow.parquet as pq
from arango import ArangoClient

from database.config import Settings
from pipelines.tinix.partition_writer import file_hash
from pipelines.tinix.verify import verify

SCHEMA_VERSION = "tinix-arango-staging-v1"
ROOT = Path(__file__).resolve().parents[2]
EDGE_TARGETS = {
    "tn_job_skills": "tn_skills",
    "tn_job_locations": "tn_locations",
    "tn_job_industries": "tn_industries",
    "tn_job_company_labels": "tn_company_labels",
}
VERTICES = ["tn_jobs", "tn_skills", "tn_locations", "tn_industries", "tn_company_labels"]
DATA_COLLECTIONS = set(VERTICES) | set(EDGE_TARGETS)


def safe_database(name):
    if not re.fullmatch(r"tinix_(?:staging|test)_[A-Za-z0-9_]+", name):
        raise ValueError("Only explicit tinix_staging_* or tinix_test_* databases may be written")
    return name


def plain(value):
    if isinstance(value, Decimal):
        return str(value)  # exact source values, never silently converted to floats
    if isinstance(value, dict):
        return {k: plain(v) for k, v in value.items()}
    if isinstance(value, list):
        return [plain(v) for v in value]
    return value


def money_minor(value):
    if value is None:
        return None
    number = Decimal(value) * 100
    if number != number.to_integral_value() or abs(number) > 2**63 - 1:
        raise ValueError("Money cannot be represented exactly as signed int64 / 100")
    return int(number)


def job_document(row, run_id):
    document = plain(row)
    v2 = row["normalized_v2"]
    pay = v2["salary"]
    document.update(
        _key=f"j{row['id']}",
        dataset_run=run_id,
        location_ids=v2["locations"]["ids"],
        industry_ids=v2["industries"]["ids"],
        skill_ids=row["positive_skill_ids"],
        salary_currency=pay["currency"],
        salary_period=pay["pay_period"],
        salary_gross_net=pay["gross_net"],
        salary_min_minor=money_minor(pay["min_original"]),
        salary_max_minor=money_minor(pay["max_original"]),
        salary_scale=100,
        salary_source_verified=False,
        salary_review_required=pay["pay_period"] in {"hour", "day"},
    )
    return document


def bulk(collection, documents):
    if not documents:
        return {"created": 0, "ignored": 0}
    result = collection.import_bulk(
        documents, on_duplicate="ignore", halt_on_error=True, details=True
    )
    if result.get("errors", 0) or result.get("created", 0) + result.get("ignored", 0) != len(
        documents
    ):
        raise RuntimeError(f"Bulk completeness failure in {collection.name}")
    return {"created": result.get("created", 0), "ignored": result.get("ignored", 0)}


def rows(run, name, metadata, batch_size=500):
    for part in metadata["parts"]:
        with pq.ParquetFile(run / name / part["name"]) as parquet:
            for batch in parquet.iter_batches(batch_size=batch_size):
                yield from batch.to_pylist()


def prepare(system, client, settings, name, digest):
    safe_database(name)
    if not system.has_database(name):
        system.create_database(name)
    db = client.db(name, username=settings.username, password=settings.password)
    existing = {c["name"] for c in db.collections() if not c["name"].startswith("_")}
    if existing:
        if "tn_import_runs" not in existing:
            raise ValueError("Database already contains unrelated data")
        owner = db.collection("tn_import_runs").get("source")
        if (
            not owner
            or owner.get("manifest_sha256") != digest
            or owner.get("schema_version") != SCHEMA_VERSION
        ):
            raise ValueError("Staging owner/version differs; choose a new database")
        if existing - DATA_COLLECTIONS - {"tn_import_runs", "tn_analytics"}:
            raise ValueError("Unexpected collections in staging")
    else:
        db.create_collection("tn_import_runs")
        db.collection("tn_import_runs").insert(
            {
                "_key": "source",
                "manifest_sha256": digest,
                "schema_version": SCHEMA_VERSION,
                "status": "loading",
            }
        )
    for collection in sorted(DATA_COLLECTIONS | {"tn_analytics"}):
        if not db.has_collection(collection):
            db.create_collection(collection, edge=collection in EDGE_TARGETS)
    if not db.has_graph("tinix_network"):
        db.create_graph(
            "tinix_network",
            edge_definitions=[
                {
                    "edge_collection": e,
                    "from_vertex_collections": ["tn_jobs"],
                    "to_vertex_collections": [target],
                }
                for e, target in EDGE_TARGETS.items()
            ],
        )
    return db


def execute(db, query, bind=None):
    return list(
        db.aql.execute(
            query, bind_vars=bind or {}, memory_limit=60 * 1024**2, max_runtime=5, batch_size=1000
        )
    )


def validate_endpoints(db, collection, batch_size=5000):
    last, checked, invalid = "", 0, 0
    while True:
        result = execute(
            db,
            "LET page=(FOR e IN @@c FILTER e._key > @last SORT e._key "
            "LIMIT @limit RETURN {_key:e._key, f:e._from, t:e._to}) "
            "RETURN {n:LENGTH(page),last:LAST(page)._key,"
            "bad:SUM(FOR e IN page RETURN DOCUMENT(e.f)==null OR DOCUMENT(e.t)==null ? 1 : 0)}",
            {"@c": collection, "last": last, "limit": batch_size},
        )[0]
        checked += result["n"]
        invalid += result["bad"]
        if not result["n"]:
            break
        last = result["last"]
    return {"checked": checked, "missing_endpoints": invalid}


def count_target(db, collection, reference):
    return execute(
        db,
        "FOR e IN @@c FILTER e._to == @ref COLLECT WITH COUNT INTO n RETURN n",
        {"@c": collection, "ref": reference},
    )[0]


def validate(db, quality, statistics):
    expected = {
        r["value"]: r["count"]
        for r in quality["graph"]["nodes_by_collection"] + quality["graph"]["edges_by_collection"]
    }
    counts = {name: db.collection(name).count() for name in sorted(expected)}
    if counts != expected:
        raise ValueError("Database counts differ from Spark")
    endpoints = {}
    for collection in EDGE_TARGETS:
        endpoints[collection] = validate_endpoints(db, collection)
        if (
            endpoints[collection]["missing_endpoints"]
            or endpoints[collection]["checked"] != counts[collection]
        ):
            raise ValueError("Endpoint integrity failed")
        print(
            f"VALIDATE {collection}: {endpoints[collection]['checked']:,} endpoints checked",
            flush=True,
        )
    actual_years = {
        int(r["value"]): execute(
            db,
            "FOR j IN tn_jobs FILTER j.year == @y COLLECT WITH COUNT INTO n RETURN n",
            {"y": r["value"]},
        )[0]
        for r in statistics["years"]
    }
    if actual_years != {r["value"]: r["count"] for r in statistics["years"]}:
        raise ValueError("AQL year counts differ")
    comparisons = {}
    for metric, edges, nodes in [
        ("skills", "tn_job_skills", "tn_skills"),
        ("industries", "tn_job_industries", "tn_industries"),
        ("locations", "tn_job_locations", "tn_locations"),
    ]:
        lookup = (
            {r["label"]: r["_key"] for r in db.collection(nodes).all()}
            if metric == "locations"
            else None
        )
        comparisons[metric] = {}
        for item in statistics[metric]:
            node_key = lookup[item["value"]] if lookup is not None else item["value"]
            actual = count_target(db, edges, f"{nodes}/{node_key}")
            if actual != item["count"]:
                raise ValueError(f"AQL {metric} count differs for {item['value']}")
            comparisons[metric][item["value"]] = actual
    sample = execute(
        db,
        "FOR v,e IN 1..1 OUTBOUND @root GRAPH 'tinix_network' "
        "OPTIONS {edgeCollections:['tn_job_skills']} LIMIT 10 "
        "RETURN {skill:v._key,relation:e.relation}",
        {"root": "tn_jobs/j203351"},
    )
    if not sample:
        raise ValueError("Named graph traversal sample empty")
    plan = db.aql.explain("FOR j IN tn_jobs FILTER j.year==@y RETURN j._key", bind_vars={"y": 2025})
    if not any(n["type"] == "IndexNode" for n in plan["nodes"]):
        raise ValueError("Year filter does not use an index")
    return {
        "counts": counts,
        "endpoints": endpoints,
        "years": actual_years,
        "spark_aql_counts_equal": True,
        "metrics_compared": {k: len(v) for k, v in comparisons.items()},
        "traversal_sample": sample,
        "year_filter_uses_index": True,
    }


def run(args):
    started = time.monotonic()
    safe_database(args.database)
    run_path = args.run.resolve(strict=True)
    verification = verify(run_path)
    manifest = json.loads((run_path / "manifest.json").read_text(encoding="utf-8"))
    if manifest["status"] != "validated_enriched_graph" or manifest["scope"] != "full_source":
        raise ValueError("Only verified full enrichment may be staged")
    digest = file_hash(run_path / "manifest.json")
    quality = json.loads((run_path / "quality.json").read_text(encoding="utf-8"))
    statistics = json.loads((run_path / "statistics.json").read_text(encoding="utf-8"))
    settings = Settings.load()
    client = ArangoClient(hosts=settings.url, request_timeout=90)
    system = client.db("_system", username=settings.username, password=settings.password)
    db = prepare(system, client, settings, args.database, digest)
    results = defaultdict(lambda: {"created": 0, "ignored": 0})
    try:
        for phase in ["vertices.parquet", "jobs.parquet", "edges.parquet"]:
            pending = defaultdict(list)
            processed = 0

            def flush(collection, pending=pending):
                result = bulk(db.collection(collection), pending[collection])
                for k in result:
                    results[collection][k] += result[k]
                pending[collection].clear()

            for row in rows(run_path, phase, manifest["files"][phase]):
                if phase == "jobs.parquet":
                    collection, doc = "tn_jobs", job_document(row, run_path.name)
                else:
                    collection = row.pop("collection")
                    if phase == "vertices.parquet" and collection == "tn_jobs":
                        continue  # rich jobs are imported once, with the same graph keys
                    if collection not in DATA_COLLECTIONS:
                        raise ValueError("Unexpected collection in export")
                    doc = plain(row)
                    doc["dataset_run"] = run_path.name
                pending[collection].append(doc)
                if len(pending[collection]) >= args.batch_size:
                    flush(collection)
                processed += 1
                if processed % 100000 == 0:
                    print(f"IMPORT {phase}: {processed:,}", flush=True)
            for collection in pending:
                flush(collection)
            print(f"IMPORT {phase}: completed {processed:,}", flush=True)
        indexes = [
            ("year_keys", ["year", "_key"]),
            ("year", ["year"]),
            ("location_ids", ["location_ids[*]"]),
            ("industry_ids", ["industry_ids[*]"]),
            ("skill_ids", ["skill_ids[*]"]),
            ("salary", ["salary_currency", "salary_period", "salary_min_minor"]),
        ]
        for name, fields in indexes:
            db.collection("tn_jobs").add_index(
                {"type": "persistent", "fields": fields, "name": "idx_tinix_" + name}
            )
        for name in ["statistics", "quality", "rules", "profile_skill_adapter"]:
            value = json.loads((run_path / (name + ".json")).read_text(encoding="utf-8"))
            db.collection("tn_analytics").insert(
                {"_key": name, "dataset_run": run_path.name, "data": value}, overwrite=True
            )
        validation = validate(db, quality, statistics)
        report = {
            "status": "staging_validated",
            "database": args.database,
            "graph": "tinix_network",
            "manifest_sha256": digest,
            "schema_version": SCHEMA_VERSION,
            "source_verification": verification,
            "import_results": dict(results),
            "validation": validation,
            "duration_seconds": round(time.monotonic() - started, 3),
            "application_database_written": False,
            "publishable": False,
            "not_complete": [
                "API/UI integration",
                "salary outlier review",
                "skill accuracy evaluation",
            ],
        }
        report_path = run_path / args.report
        with report_path.open("x", encoding="utf-8") as handle:
            json.dump(report, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        db.collection("tn_import_runs").update(
            {
                "_key": "source",
                "status": "validated",
                "dataset_run": run_path.name,
                "counts": validation["counts"],
                "last_report": report_path.name,
            }
        )
        print(
            json.dumps(
                {
                    "status": report["status"],
                    "database": args.database,
                    "counts": validation["counts"],
                    "seconds": report["duration_seconds"],
                }
            ),
            flush=True,
        )
    except Exception:
        db.collection("tn_import_runs").update(
            {"_key": "source", "status": "failed_or_interrupted"}
        )
        raise
    finally:
        client.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--run",
        type=Path,
        default=ROOT / "DATA_/tinix/data/raw/tinix_normalized/processed-20261022-02",
    )
    parser.add_argument("--database", default="tinix_staging_20261025")
    parser.add_argument("--batch-size", type=int, default=1000)
    parser.add_argument("--report", default="arango-import-20261025.json")
    args = parser.parse_args()
    if not 1 <= args.batch_size <= 5000 or Path(args.report).name != args.report:
        parser.error("Invalid batch size or report filename")
    if (args.run / args.report).exists():
        parser.error("Report exists; use a new --report name for rerun")
    run(args)


if __name__ == "__main__":
    main()
