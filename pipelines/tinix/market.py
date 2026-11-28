"""Spark market cubes and co-mentioned skills; reads immutable validated Parquet."""

import argparse
import json
import time
from datetime import datetime, timezone
from pathlib import Path

from pyspark.sql import SparkSession
from pyspark.sql import functions as F

from pipelines.tinix.normalize import ROOT, json_write, sha

DATA_ROOT = ROOT / "DATA_/tinix/data/raw/tinix_normalized"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--scratch", type=Path, required=True)
    parser.add_argument("--source", type=Path, default=DATA_ROOT / "processed-20261022-02")
    args = parser.parse_args()
    output, source, scratch = args.output.resolve(), args.source.resolve(), args.scratch.resolve()
    workspace = Path(__file__).resolve().parents[2]
    if (
        output.exists()
        or not output.is_relative_to(DATA_ROOT)
        or not scratch.is_relative_to(workspace / "build")
    ):
        raise ValueError("New output beside source and workspace build scratch required")
    manifest_path = source / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest["status"] != "validated_enriched_graph" or manifest["scope"] != "full_source":
        raise ValueError("A full validated source is required")
    output.mkdir(parents=True)
    scratch.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    spark = (
        SparkSession.builder.master("local[2]")
        .appName("Career-Market-Skills")
        .config("spark.ui.enabled", "false")
        .config("spark.driver.host", "127.0.0.1")
        .config("spark.driver.bindAddress", "127.0.0.1")
        .config("spark.local.dir", str(scratch))
        .config("spark.sql.shuffle.partitions", "16")
        .config("spark.sql.adaptive.enabled", "false")
        .getOrCreate()
    )
    spark.sparkContext.setLogLevel("WARN")
    try:
        parts = manifest["files"]["jobs.parquet"]["parts"]
        for part in parts:
            if sha(source / "jobs.parquet" / part["name"]) != part["sha256"]:
                raise ValueError("Source Parquet hash differs")
        jobs = (
            spark.read.parquet(*[(source / "jobs.parquet" / p["name"]).as_posix() for p in parts])
            .select(
                "id",
                F.col("year").cast("int").alias("year"),
                F.array_distinct("normalized_v2.industries.ids").alias("industries"),
                F.array_distinct("positive_skill_ids").alias("skills"),
            )
            .cache()
        )
        counts = jobs.agg(
            F.count("*").alias("rows"), F.countDistinct("id").alias("distinct_ids")
        ).first()
        if counts.rows != manifest["rows"] or counts.distinct_ids != counts.rows:
            raise ValueError("Source row/ID conservation failed")
        industry_jobs = jobs.select(
            "id", "year", "skills", F.explode("industries").alias("industry")
        ).cache()
        denoms = (
            industry_jobs.groupBy("industry", "year")
            .agg(F.countDistinct("id").alias("jobs"))
            .collect()
        )
        per_skill = (
            industry_jobs.select("id", "year", "industry", F.explode("skills").alias("skill"))
            .groupBy("industry", "year", "skill")
            .agg(F.countDistinct("id").alias("count"))
            .collect()
        )
        global_skills = (
            jobs.select("id", F.explode("skills").alias("skill"))
            .groupBy("skill")
            .agg(F.countDistinct("id").alias("count"))
            .collect()
        )
        skill_counts = {r.skill: r["count"] for r in global_skills}
        pairs = (
            jobs.select("id", "skills", F.explode("skills").alias("a"))
            .select("id", "a", F.explode("skills").alias("b"))
            .filter("a < b")
            .groupBy("a", "b")
            .agg(F.countDistinct("id").alias("count"))
            .collect()
        )
        cubes = {
            (r.industry, r.year): {
                "industry": r.industry,
                "year": r.year,
                "jobs": r.jobs,
                "skills": [],
            }
            for r in denoms
        }
        for row in per_skill:
            cube = cubes[row.industry, row.year]
            if row["count"] > cube["jobs"]:
                raise ValueError("Skill count exceeds denominator")
            cube["skills"].append({"id": row.skill, "count": row["count"]})
        for cube in cubes.values():
            cube["skills"].sort(key=lambda r: (-r["count"], r["id"]))
        network = []
        for row in pairs:
            if row["count"] <= 0 or row["count"] > min(skill_counts[row.a], skill_counts[row.b]):
                raise ValueError("Invalid pair support")
            network.append(
                {
                    "a": row.a,
                    "b": row.b,
                    "count": row["count"],
                    "jaccard": row["count"]
                    / (skill_counts[row.a] + skill_counts[row.b] - row["count"]),
                }
            )
        payload = {
            "source_manifest_sha256": sha(manifest_path),
            "source_run": source.name,
            "denominator": counts.rows,
            "industry_year": sorted(cubes.values(), key=lambda r: (r["industry"], r["year"])),
            "skill_counts": skill_counts,
            "co_mentions": sorted(network, key=lambda r: (r["a"], r["b"])),
        }
        json_write(output / "market.json", payload)
        receipt = {
            "status": "validated_market_v1",
            "engine": "Apache Spark",
            "spark_version": spark.version,
            "application_id": spark.sparkContext.applicationId,
            "master": spark.sparkContext.master,
            "source_manifest_sha256": sha(manifest_path),
            "source_raw_sha256": manifest["source_raw_sha256"],
            "source_run": source.name,
            "source_rows": counts.rows,
            "distinct_ids": counts.distinct_ids,
            "source_parts_verified": len(parts),
            "industry_year_groups": len(cubes),
            "skill_pairs": len(network),
            "market_sha256": sha(output / "market.json"),
            "created_at": datetime.now(timezone.utc).isoformat(),
            "duration_seconds": round(time.monotonic() - started, 3),
            "operations": [
                "Parquet column projection",
                "array_distinct",
                "explode",
                "groupBy countDistinct",
                "skill co-mentions and Jaccard",
            ],
            "not_inferred": [
                "job_is_open",
                "mandatory_skills",
                "verified_company",
                "causal_skill_requirement",
            ],
        }
        json_write(output / "manifest.json", receipt)
        print(json.dumps(receipt), flush=True)
    finally:
        spark.stop()


if __name__ == "__main__":
    main()
