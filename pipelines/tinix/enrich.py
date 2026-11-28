"""Spark enrichment, descriptive statistics and validated ArangoDB graph exports.

Reads validated Silver-core, preserves raw fields, writes create-only local datasets.
Does not import data or change the running application database.
"""

import argparse
import json
import os
import shutil
import time
import traceback
from pathlib import Path

from pyspark.sql import SparkSession, Window
from pyspark.sql import functions as F
from pyspark.sql import types as T

from pipelines.tinix.enrichment_rules import (
    REGION_ALIASES,
    SECTORS,
    SKILLS,
    VERSION,
    enrich,
    resolve_locations,
)
from pipelines.tinix.normalize import RAW_HASH, ROOT, export_parquet, json_write, schema, sha
from pipelines.tinix.rules import key


def enrichment_schema():
    strings = T.ArrayType(T.StringType(), False)
    core = schema()
    return T.StructType(
        [
            T.StructField(
                "locations",
                T.StructType(
                    [T.StructField(n, strings) for n in ["segments", "ids", "labels", "evidence"]]
                    + [T.StructField(n, T.StringType()) for n in ["display", "status"]]
                ),
            ),
            T.StructField(
                "industries",
                T.StructType(
                    [
                        T.StructField(n, strings)
                        for n in ["ids", "source_tokens", "unresolved_tokens"]
                    ]
                    + [T.StructField("status", T.StringType())]
                ),
            ),
            T.StructField("salary", core["salary"].dataType),
            T.StructField("experience", core["experience"].dataType),
            T.StructField(
                "job_type",
                T.StructType(
                    [T.StructField(n, strings) for n in ["contract_types", "work_modes"]]
                    + [T.StructField("status", T.StringType())]
                ),
            ),
            T.StructField(
                "skills",
                T.ArrayType(
                    T.StructType(
                        [
                            T.StructField(n, T.StringType())
                            for n in ["skill_id", "field", "alias", "snippet", "polarity"]
                        ]
                        + [T.StructField(n, T.IntegerType()) for n in ["start", "end"]]
                    ),
                    False,
                ),
            ),
            T.StructField("skill_status", T.StringType()),
        ]
    )


def read_dataset(spark, run, name, metadata):
    return spark.read.parquet(*[(run / name / p["name"]).as_posix() for p in metadata["parts"]])


def node_columns(frame, collection, node_key, node_label, status, source=None, year=None):
    return frame.select(
        F.lit(collection).alias("collection"),
        node_key.alias("_key"),
        node_label.alias("label"),
        (source if source is not None else F.lit(None).cast("string")).alias("source_record_id"),
        (year if year is not None else F.lit(None)).cast("int").alias("year"),
        F.lit(status).alias("identity_status"),
    )


def dictionary_nodes(spark, collection, pairs):
    frame = spark.createDataFrame(pairs, "code string, name string")
    return node_columns(frame, collection, F.col("code"), F.col("name"), "dictionary_entry")


def graph_frames(spark, jobs):
    job_key = F.concat(F.lit("j"), F.col("id").cast("string"))
    nodes = node_columns(
        jobs,
        "tn_jobs",
        job_key,
        F.col("normalized.title"),
        "historical_source_record_not_verified_open",
        F.col("source_record_id"),
        F.col("year"),
    )
    companies = jobs.select(
        F.col("normalized.company_label_id").alias("code"),
        F.col("normalized.company_label").alias("name"),
    ).filter("code IS NOT NULL")
    companies = companies.groupBy("code").agg(F.min("name").alias("name"))
    nodes = nodes.unionByName(
        node_columns(
            companies, "tn_company_labels", F.col("code"), F.col("name"), "source_label_unverified"
        )
    )
    for collection, pairs in [
        ("tn_skills", [(c, aliases[0]) for c, aliases in SKILLS.items()]),
        ("tn_industries", [(c, aliases[0]) for c, aliases in SECTORS.items()]),
        (
            "tn_locations",
            [(key("source_location_label_v1", n), n) for n in sorted(set(REGION_ALIASES.values()))],
        ),
    ]:
        nodes = nodes.unionByName(dictionary_nodes(spark, collection, pairs))
    base = jobs.withColumn("job_ref", F.concat(F.lit("tn_jobs/"), job_key))

    def edge(frame, target, collection, relation, field):
        return frame.select(
            F.lit(collection).alias("collection"),
            F.sha2(F.concat_ws("|", "job_ref", target), 256).alias("_key"),
            F.col("job_ref").alias("_from"),
            target.alias("_to"),
            F.lit(relation).alias("relation"),
            F.lit(field).alias("source_field"),
        )

    edges = edge(
        base.filter("normalized.company_label_id IS NOT NULL"),
        F.concat(F.lit("tn_company_labels/"), F.col("normalized.company_label_id")),
        "tn_job_company_labels",
        "has_source_company_label",
        "company_name",
    )
    for array, collection, target_collection, relation, field in [
        (
            "normalized_v2.locations.ids",
            "tn_job_locations",
            "tn_locations",
            "mentions_location",
            "location",
        ),
        (
            "normalized_v2.industries.ids",
            "tn_job_industries",
            "tn_industries",
            "classified_in",
            "job_industry",
        ),
        (
            "positive_skill_ids",
            "tn_job_skills",
            "tn_skills",
            "mentions_skill",
            "requirements_or_job_description",
        ),
    ]:
        expanded = base.select("job_ref", F.explode(array).alias("target_key"))
        edges = edges.unionByName(
            edge(
                expanded,
                F.concat(F.lit(target_collection + "/"), F.col("target_key")),
                collection,
                relation,
                field,
            )
        )
    return nodes, edges


def grouped(frame, column, limit=100):
    return [
        r.asDict(recursive=True)
        for r in frame.groupBy(F.col(column).alias("value"))
        .count()
        .orderBy(F.desc("count"), F.asc("value"))
        .limit(limit)
        .collect()
    ]


def run(args):
    start = time.monotonic()
    base, output, scratch = args.base.resolve(), args.output.resolve(), args.scratch.resolve()
    raw = ROOT / "DATA_/tinix/data/raw/tinix_Data.parquet"
    if sha(raw) != RAW_HASH:
        raise ValueError("Raw SHA differs")
    base_manifest = base / "manifest.json"
    base_hash = sha(base_manifest)
    source = json.loads(base_manifest.read_text(encoding="utf-8"))
    if source["status"] != "validated_silver_core" or source["scope"] != "full_source":
        raise ValueError("Requires validated full Silver-core")
    for name in ["jobs.parquet", "lineage.parquet"]:
        for part in source["files"][name]["parts"]:
            if sha(base / name / part["name"]) != part["sha256"]:
                raise ValueError("Silver part hash differs")
    if (
        output.exists()
        or not output.is_relative_to(ROOT)
        or not scratch.is_relative_to(ROOT / "build")
    ):
        raise ValueError("New output and workspace build scratch required")
    if shutil.disk_usage(raw.parent).free < 3 * 1024**3:
        raise OSError("Need at least 3 GiB free before enrichment")
    output.mkdir(parents=True)
    scratch.mkdir(parents=True, exist_ok=True)
    json_write(output / "run_started.json", {"status": "started", "rules_version": VERSION})
    spark = (
        SparkSession.builder.master("local[2]")
        .appName("Tinix-Enrichment-Graph")
        .config("spark.ui.enabled", "false")
        .config("spark.driver.host", "127.0.0.1")
        .config("spark.driver.bindAddress", "127.0.0.1")
        .config("spark.local.dir", str(scratch))
        .config("spark.sql.shuffle.partitions", "32")
        .config("spark.sql.adaptive.enabled", "false")
        .getOrCreate()
    )
    spark.sparkContext.setLogLevel("WARN")
    try:
        refresh_source = None
        if args.refresh_locations:
            refresh_path = args.refresh_locations.resolve(strict=True)
            refresh_manifest = refresh_path / "manifest.json"
            refresh_source = json.loads(refresh_manifest.read_text(encoding="utf-8"))
            if (
                refresh_source["status"] != "validated_enriched_graph"
                or refresh_source["scope"] != "full_source"
                or refresh_source["base_manifest_sha256"] != base_hash
            ):
                raise ValueError("Location refresh requires validated enrichment of same base")
            for part in refresh_source["files"]["jobs.parquet"]["parts"]:
                if sha(refresh_path / "jobs.parquet" / part["name"]) != part["sha256"]:
                    raise ValueError("Refresh part hash differs")
            jobs = read_dataset(
                spark, refresh_path, "jobs.parquet", refresh_source["files"]["jobs.parquet"]
            )
        else:
            jobs = read_dataset(spark, base, "jobs.parquet", source["files"]["jobs.parquet"])
        if args.limit:
            jobs = jobs.orderBy("id").limit(args.limit)
        expected = args.limit or source["representative_contents"]
        if jobs.count() != expected:
            raise ValueError("Input count differs")
        transform = F.udf(enrich, enrichment_schema(), useArrow=False)
        if args.refresh_locations:
            location_udf = F.udf(
                resolve_locations, enrichment_schema()["locations"].dataType, useArrow=False
            )
            jobs = jobs.withColumn(
                "normalized_v2",
                F.col("normalized_v2").withField("locations", location_udf("location")),
            )
        else:
            jobs = jobs.withColumn(
                "normalized_v2",
                transform(
                    "location",
                    "job_industry",
                    "salary",
                    "job_type",
                    "experience_level",
                    "requirements",
                    "job_description",
                ),
            )
        jobs = (
            jobs.withColumn("enrichment_version", F.lit(VERSION))
            .withColumn("skill_processing_status", F.lit("dictionary_mentions_not_exhaustive"))
            .withColumn(
                "positive_skill_ids",
                F.expr(
                    "array_sort(array_distinct(transform("
                    "filter(normalized_v2.skills, x -> x.polarity = 'mention'), x -> x.skill_id)))"
                ),
            )
        )
        files = {}
        print(f"ENRICH {expected:,} representative contents", flush=True)
        files["jobs.parquet"] = export_parquet(
            jobs.repartition(args.partitions, "id"), output / "jobs.parquet"
        )
        saved = read_dataset(spark, output, "jobs.parquet", files["jobs.parquet"])
        counts = saved.agg(
            F.count("*").alias("rows"),
            F.countDistinct("id").alias("distinct_ids"),
            F.sum(F.size("positive_skill_ids")).alias("positive_skill_pairs"),
            F.sum((F.size("positive_skill_ids") > 0).cast("long")).alias(
                "jobs_with_skill_mentions"
            ),
        )
        counts = counts.first().asDict()
        if counts["rows"] != expected or counts["distinct_ids"] != expected:
            raise ValueError("Enriched IDs/count differ")
        nodes, edges = graph_frames(spark, saved)
        files["vertices.parquet"] = export_parquet(
            nodes.repartition(16, "collection", "_key"), output / "vertices.parquet", 1000
        )
        files["edges.parquet"] = export_parquet(
            edges.repartition(16, "collection", "_key"), output / "edges.parquet", 1000
        )
        nodes = read_dataset(spark, output, "vertices.parquet", files["vertices.parquet"])
        edges = read_dataset(spark, output, "edges.parquet", files["edges.parquet"])
        refs = nodes.select(F.concat_ws("/", "collection", "_key").alias("ref"))
        node_count, edge_count = nodes.count(), edges.count()
        duplicate_nodes = node_count - nodes.select("collection", "_key").distinct().count()
        duplicate_edges = edge_count - edges.select("collection", "_key").distinct().count()
        missing_from = edges.join(refs, edges["_from"] == refs["ref"], "left_anti").count()
        missing_to = edges.join(refs, edges["_to"] == refs["ref"], "left_anti").count()
        invalid_keys = nodes.filter(
            F.col("_key").isNull() | ~F.col("_key").rlike("^[A-Za-z0-9_-]+$")
        ).count()
        if duplicate_nodes or duplicate_edges or missing_from or missing_to or invalid_keys:
            raise ValueError("Graph integrity failed")
        distributions = {
            c: grouped(saved, c)
            for c in [
                "normalized_v2.locations.status",
                "normalized_v2.industries.status",
                "normalized_v2.salary.status",
                "normalized_v2.salary.pay_period",
                "normalized_v2.salary.fx_status",
                "normalized_v2.job_type.status",
                "normalized_v2.skill_status",
            ]
        }
        quality = {
            "scope": "pilot" if args.limit else "full_representative_contents",
            "denominator": expected,
            "counts": counts,
            "distributions": distributions,
            "graph": {
                "vertices": node_count,
                "edges": edge_count,
                "duplicate_vertices": duplicate_nodes,
                "duplicate_edges": duplicate_edges,
                "missing_from": missing_from,
                "missing_to": missing_to,
                "invalid_vertex_keys": invalid_keys,
                "nodes_by_collection": grouped(nodes, "collection"),
                "edges_by_collection": grouped(edges, "collection"),
            },
            "limitations": [
                "rule-based extraction, no measured population precision/recall",
                "no match is not no skill required",
                "historical locations, no geocoding",
                "source company labels are not verified companies",
                "unknown recruitment status",
            ],
        }
        json_write(output / "quality.json", quality)
        stats = {
            "denominator": expected,
            "cohort": "exact-deduplicated historical content, not verified open vacancies",
            "engine": "Apache Spark",
            "years": grouped(saved, "year"),
        }
        for name, column in [
            ("locations", "normalized_v2.locations.labels"),
            ("industries", "normalized_v2.industries.ids"),
            ("skills", "positive_skill_ids"),
        ]:
            expanded = saved.select(F.explode(column).alias("item"))
            stats[name] = grouped(expanded, "item")
        pay = saved.filter(
            F.col("normalized_v2.salary.pay_period").isNotNull()
            & F.col("normalized_v2.salary.min_original").isNotNull()
            & F.col("normalized_v2.salary.max_original").isNotNull()
        )
        pay_stats = pay.groupBy(
            "normalized_v2.salary.currency",
            "normalized_v2.salary.pay_period",
            "normalized_v2.salary.gross_net",
        ).agg(
            F.count("*").alias("records"),
            F.avg(
                (
                    F.col("normalized_v2.salary.min_original")
                    + F.col("normalized_v2.salary.max_original")
                )
                / 2
            ).alias("mean_advertised_interval_midpoint"),
        )
        stats["salary_cohorts"] = [r.asDict() for r in pay_stats.collect()]
        stats["salary_policy"] = (
            "Only explicit periods with both bounds; grouped by currency, period and gross/net; "
            "interval midpoint is not actual salary"
        )
        json_write(output / "statistics.json", stats)
        window = Window.partitionBy(
            "normalized_v2.locations.status", "normalized_v2.industries.status"
        ).orderBy(F.xxhash64("id"))
        sample = saved.withColumn("sample_rank", F.row_number().over(window)).filter(
            "sample_rank <= 3"
        )
        records = [
            r.asDict(recursive=True)
            for r in sample.select("id", "location", "job_industry", "salary", "normalized_v2")
            .limit(60)
            .collect()
        ]
        json_write(
            output / "review_sample.json",
            {
                "purpose": "deterministic rule-review examples, not an accuracy estimate",
                "evidence_offsets": "Python code points in NFC-normalized source field",
                "records": records,
            },
        )
        json_write(
            output / "rules.json",
            {
                "version": VERSION,
                "regions": REGION_ALIASES,
                "sectors": SECTORS,
                "skills": SKILLS,
                "skill_relation": "mentions_skill, never required/preferred or proficiency",
                "salary_period_policy": "explicit periods, including MONTH suffix; USD unconverted",
                "location_policy": (
                    "semicolon/pipe separate segments; commas retained; "
                    "ambiguous provinces not selected"
                ),
            },
        )
        json_write(
            output / "profile_skill_adapter.json",
            {
                "status": "proposed_mapping_not_applied_to_database",
                "mapping": {
                    f"skills/demo_{c}": f"tn_skills/{c}"
                    for c in ["python", "sql", "arango", "react"]
                },
                "policy": "No seed graph edges or user profile changes; API adapter still required",
            },
        )
        if sha(raw) != RAW_HASH or sha(base_manifest) != base_hash:
            raise ValueError("Source changed during enrichment")
        for name in [
            "quality.json",
            "statistics.json",
            "review_sample.json",
            "rules.json",
            "profile_skill_adapter.json",
        ]:
            files[name] = {"sha256": sha(output / name), "bytes": (output / name).stat().st_size}
        manifest = {
            "status": "validated_enriched_graph",
            "scope": "pilot" if args.limit else "full_source",
            "publishable": False,
            "ready_for_staging": not bool(args.limit),
            "database_written": False,
            "rules_version": VERSION,
            "source_raw_sha256": RAW_HASH,
            "base": str(base),
            "base_manifest_sha256": base_hash,
            "lineage": str(base / "lineage.parquet"),
            "rows": expected,
            "files": files,
            "spark_version": spark.version,
            "duration_seconds": round(time.monotonic() - start, 3),
            "not_complete": [
                "manual extraction accuracy evaluation",
                "ArangoDB import/staging integration",
                "API/UI adapter",
            ],
        }
        if refresh_source:
            manifest["refresh"] = {
                "scope": "locations only; existing skill evidence retained",
                "source_run": args.refresh_locations.name,
                "source_manifest_sha256": sha(args.refresh_locations / "manifest.json"),
            }
        json_write(output / "manifest.json", manifest)
        print(
            json.dumps(
                {
                    "status": manifest["status"],
                    "rows": expected,
                    "vertices": node_count,
                    "edges": edge_count,
                    "seconds": manifest["duration_seconds"],
                }
            ),
            flush=True,
        )
    except Exception as error:
        json_write(
            output / "failure.json",
            {
                "status": "failed_unpublished",
                "error": str(error)[:2000],
                "traceback": traceback.format_exc(),
            },
        )
        raise
    finally:
        spark.stop()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--base", type=Path, default=ROOT / "DATA_/tinix/data/raw/tinix_normalized/full-20261022-04"
    )
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--scratch", type=Path, required=True)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--partitions", type=int, default=32)
    parser.add_argument(
        "--refresh-locations",
        type=Path,
        help="Reuse verified enrichment; recompute locations and downstream graph/statistics",
    )
    args = parser.parse_args()
    if args.partitions <= 0 or (args.limit is not None and not 0 < args.limit <= 576595):
        parser.error("Invalid positive partitions/limit")
    if not os.environ.get("PYSPARK_PYTHON"):
        parser.error("Set PYSPARK_PYTHON before running")
    run(args)


if __name__ == "__main__":
    main()
