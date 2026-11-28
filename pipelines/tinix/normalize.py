"""Spark Silver-core normalization; create-only outputs next to Tinix raw.

Spark does every transformation and aggregation. A bounded PyArrow exporter
only writes the resulting rows locally, avoiding Hadoop native Windows writers.
No database writes, FX assumptions, or inferred skills/employment.
"""

import argparse
import hashlib
import json
import os
import platform
import shutil
import time
import traceback
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pyarrow as pa
from pyspark import StorageLevel
from pyspark.sql import SparkSession
from pyspark.sql import functions as F
from pyspark.sql import types as T

from pipelines.tinix.partition_writer import export_partitioned
from pipelines.tinix.rules import INDUSTRIES, LOCATION_ALIASES, RULES_VERSION, normalize_record

ROOT = Path(__file__).resolve().parents[2]
REVISION = "679c3a17347ff6ce769d9bf510c122a087493cf6"
RAW_HASH = "4d5e11b58490edc40900386986de71e844cd9f0f3a5fc714418747f66462f834"
SOURCE_FIELDS = [
    "id",
    "job_title",
    "company_name",
    "salary",
    "location",
    "job_type",
    "job_industry",
    "experience_level",
    "education_level",
    "job_position",
    "job_description",
    "benefits",
    "requirements",
    "year",
]


def sha(path):
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def struct(fields):
    return T.StructType([T.StructField(name, dtype, True) for name, dtype in fields])


def schema():
    decimal = T.DecimalType(18, 2)
    money = struct(
        [(name, decimal) for name in ["min_original", "max_original", "min_vnd", "max_vnd"]]
        + [(name, T.DecimalType(20, 6)) for name in ["min_million_vnd", "max_million_vnd"]]
        + [
            (name, T.StringType())
            for name in ["currency", "pay_period", "gross_net", "status", "fx_status"]
        ]
        + [(name, T.BooleanType()) for name in ["lower_inclusive", "upper_inclusive"]]
    )
    return struct(
        [
            ("title", T.StringType()),
            ("company_label", T.StringType()),
            ("company_label_id", T.StringType()),
            (
                "locations",
                struct(
                    [(n, T.ArrayType(T.StringType(), False)) for n in ["segments", "ids", "labels"]]
                    + [(n, T.StringType()) for n in ["display", "status"]]
                ),
            ),
            (
                "industries",
                struct([("ids", T.ArrayType(T.StringType(), False)), ("status", T.StringType())]),
            ),
            (
                "experience",
                struct(
                    [
                        ("min_years", T.DecimalType(5, 2)),
                        ("max_years", T.DecimalType(5, 2)),
                        ("lower_inclusive", T.BooleanType()),
                        ("upper_inclusive", T.BooleanType()),
                        ("status", T.StringType()),
                    ]
                ),
            ),
            ("salary", money),
            (
                "job_type",
                struct([(n, T.StringType()) for n in ["contract_type", "work_mode", "status"]]),
            ),
            ("education", T.StringType()),
            ("position", T.StringType()),
            ("quality_flags", T.ArrayType(T.StringType(), False)),
        ]
    )


def to_arrow_type(dtype):
    if isinstance(dtype, T.StructType):
        return pa.struct(
            [pa.field(f.name, to_arrow_type(f.dataType), nullable=f.nullable) for f in dtype]
        )
    if isinstance(dtype, T.ArrayType):
        return pa.list_(to_arrow_type(dtype.elementType))
    if isinstance(dtype, T.DecimalType):
        return pa.decimal128(dtype.precision, dtype.scale)
    types = {
        T.StringType: pa.string(),
        T.LongType: pa.int64(),
        T.IntegerType: pa.int32(),
        T.BooleanType: pa.bool_(),
        T.DoubleType: pa.float64(),
    }
    if type(dtype) not in types:
        raise TypeError(f"Exporter needs explicit mapping: {dtype}")
    return types[type(dtype)]


def export_parquet(frame, target, batch_size=500):
    arrow_schema = pa.schema(
        [pa.field(f.name, to_arrow_type(f.dataType), nullable=f.nullable) for f in frame.schema]
    )
    return export_partitioned(frame, target, arrow_schema, batch_size)


def json_write(path, value):
    with path.open("x", encoding="utf-8") as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2, default=str)
        handle.write("\n")


def run(args):
    start = time.monotonic()
    source = args.input.resolve(strict=True)
    if sha(source) != RAW_HASH:
        raise ValueError("Source SHA256 differs: stop and confirm input")
    output = args.output.resolve()
    if output == source or source.is_relative_to(output):
        raise ValueError("Output must not contain or replace the raw source")
    if output.exists():
        raise FileExistsError("Choose a new output directory; never overwrite runs")
    if shutil.disk_usage(source.parent).free < 2 * 1024**3:
        raise OSError("At least 2 GiB free required for a new run; inspect space first")
    output.mkdir(parents=True)
    json_write(output / "run_started.json", {"status": "started", "rules_version": RULES_VERSION})
    builder = (
        SparkSession.builder.appName("Tinix-Silver-Core")
        .master("local[2]")
        .config("spark.ui.enabled", "false")
        .config("spark.driver.host", "127.0.0.1")
        .config("spark.driver.bindAddress", "127.0.0.1")
        .config("spark.sql.shuffle.partitions", "32")
        .config("spark.sql.adaptive.enabled", "false")
    )
    if args.scratch:
        scratch = args.scratch.resolve()
        scratch.mkdir(parents=True, exist_ok=True)
        if scratch == source.parent or source.is_relative_to(scratch):
            raise ValueError("Scratch must not contain the source")
        builder = builder.config("spark.local.dir", str(scratch))
    spark = builder.getOrCreate()
    spark.sparkContext.setLogLevel("WARN")
    cache = []
    try:
        raw = spark.read.parquet(source.as_posix())
        if raw.columns != SOURCE_FIELDS:
            raise ValueError("Schema names/order changed; stop for review")
        if args.limit:
            raw = raw.orderBy("id").limit(args.limit)
        row_count = raw.count()
        if not args.limit and row_count != 606878:
            raise ValueError("Full source count differs")
        print(f"SOURCE {row_count:,} rows; fingerprinting exact 13 fields", flush=True)
        payload = F.to_json(
            F.struct(*[F.col(c) for c in SOURCE_FIELDS if c != "id"]), {"ignoreNullFields": "false"}
        )
        identities = raw.select("id", F.sha2(payload, 256).alias("content_fingerprint"))
        identities = identities.persist(StorageLevel.MEMORY_AND_DISK)
        cache.append(identities)
        groups = identities.groupBy("content_fingerprint").agg(
            F.min("id").alias("representative_id"), F.count("*").alias("duplicate_count")
        )
        lineage = identities.join(groups, "content_fingerprint").withColumn(
            "source_record_id", F.concat(F.lit(f"tinix:{REVISION}:"), F.col("id"))
        )
        lineage = lineage.persist(StorageLevel.MEMORY_AND_DISK)
        cache.append(lineage)
        group_count = groups.count()
        if not args.limit and group_count != 576595:
            raise ValueError("Exact dedup differs from baseline; inspect before proceeding")
        representatives = raw.join(
            F.broadcast(
                lineage.filter(F.col("id") == F.col("representative_id")).select(
                    "id", "representative_id", "content_fingerprint", "duplicate_count"
                )
            ),
            "id",
        )
        transform = F.udf(normalize_record, schema(), useArrow=False)
        jobs = representatives.withColumn(
            "normalized",
            transform(
                "job_title",
                "company_name",
                "location",
                "job_industry",
                "experience_level",
                "salary",
                "job_type",
                "education_level",
                "job_position",
            ),
        )
        jobs = (
            jobs.withColumn("source_revision", F.lit(REVISION))
            .withColumn("source_record_id", F.concat(F.lit(f"tinix:{REVISION}:"), F.col("id")))
            .withColumn("rules_version", F.lit(RULES_VERSION))
            .withColumn("recruitment_status", F.lit("unknown"))
            .withColumn("company_identity_status", F.lit("source_label_unverified"))
            .withColumn("skill_processing_status", F.lit("pending_dictionary_review"))
            .withColumn("search_eligible", F.col("normalized.title").isNotNull())
        )
        # Local workers write partitions; driver receives metadata, never full row results.
        jobs = jobs.repartition(args.export_partitions, "id")
        files = {}
        print(f"NORMALIZE {group_count:,} representative contents", flush=True)
        files["jobs.parquet"] = export_parquet(jobs, output / "jobs.parquet")
        files["lineage.parquet"] = export_parquet(
            lineage.repartition(16, "id"), output / "lineage.parquet", 2000
        )
        # Re-read persisted output through Spark: checks are on what was written.
        saved = spark.read.parquet(
            *[
                (output / "jobs.parquet" / part["name"]).as_posix()
                for part in files["jobs.parquet"]["parts"]
            ]
        )
        counts = (
            saved.agg(
                F.count("*").alias("jobs"),
                F.countDistinct("id").alias("distinct_ids"),
                F.sum(F.col("search_eligible").cast("long")).alias("search_eligible"),
                F.sum("duplicate_count").alias("source_rows_via_duplicates"),
            )
            .first()
            .asDict()
        )
        saved_lineage = spark.read.parquet(
            *[
                (output / "lineage.parquet" / part["name"]).as_posix()
                for part in files["lineage.parquet"]["parts"]
            ]
        )
        lineage_count = saved_lineage.count()
        dangling = saved_lineage.join(
            saved.select(F.col("id").alias("representative_id")), "representative_id", "left_anti"
        ).count()
        if (
            counts["jobs"] != group_count
            or counts["distinct_ids"] != group_count
            or lineage_count != row_count
            or dangling
            or counts["source_rows_via_duplicates"] != row_count
        ):
            raise ValueError("Saved output integrity failed")

        def distribution(column):
            return [
                r.asDict(recursive=True)
                for r in saved.groupBy(F.col(column).alias("value"))
                .count()
                .orderBy(F.desc("count"))
                .collect()
            ]

        quality = {
            "rows_raw": row_count,
            "representative_contents": group_count,
            "duplicate_extra_rows": row_count - group_count,
            "counts": counts,
            "lineage_rows": lineage_count,
            "dangling_lineage": dangling,
            "source_nulls": raw.agg(
                *[F.sum(F.col(c).isNull().cast("long")).alias(c) for c in SOURCE_FIELDS]
            )
            .first()
            .asDict(),
            "representative_distributions": {
                c: distribution(c)
                for c in [
                    "year",
                    "normalized.salary.status",
                    "normalized.salary.fx_status",
                    "normalized.salary.pay_period",
                    "normalized.locations.status",
                    "normalized.industries.status",
                    "normalized.experience.status",
                ]
            },
        }
        json_write(output / "quality.json", quality)
        json_write(
            output / "rules.json",
            {
                "version": RULES_VERSION,
                "industry_aliases": INDUSTRIES,
                "location_aliases": LOCATION_ALIASES,
                "location_separator": ";",
                "location_codes": (
                    "internal historical source-label IDs, not official administrative codes"
                ),
                "fx_policy": "USD preserved; conversion pending explicit rate confirmation",
                "skill_policy": (
                    "not extracted in core run; no invented required/preferred/proficiency"
                ),
            },
        )
        if sha(source) != RAW_HASH:
            raise ValueError("Raw changed during run")
        for name in ["quality.json", "rules.json"]:
            files[name] = {"sha256": sha(output / name), "bytes": (output / name).stat().st_size}
        manifest = {
            "status": "validated_silver_core",
            "publishable": False,
            "not_complete": [
                "skill extraction/evaluation",
                "full geographic/entity resolution",
                "graph export/import",
                "API/UI integration",
                "USD conversion",
            ],
            "source": {"path": str(source), "sha256": RAW_HASH, "revision": REVISION},
            "run_id": output.name,
            "rules_version": RULES_VERSION,
            "scope": "pilot" if args.limit else "full_source",
            "source_rows": row_count,
            "representative_contents": group_count,
            "files": files,
            "raw_unchanged": True,
            "database_written": False,
            "spark_version": spark.version,
            "python_version": platform.python_version(),
            "java_version": spark.sparkContext._jvm.java.lang.System.getProperty("java.version"),
            "writer": "PyArrow local worker partitions; driver receives metadata only",
            "export_partitions": args.export_partitions,
            "scratch": str(args.scratch.resolve()) if args.scratch else "JVM default temp",
            "duration_seconds": round(time.monotonic() - start, 3),
            "completed_at": datetime.now(ZoneInfo("Asia/Ho_Chi_Minh")).isoformat(),
        }
        json_write(output / "manifest.json", manifest)
        print(
            json.dumps(
                {
                    "status": manifest["status"],
                    "output": str(output),
                    "rows": group_count,
                    "seconds": manifest["duration_seconds"],
                },
                ensure_ascii=False,
            ),
            flush=True,
        )
    except Exception as error:
        json_write(
            output / "failure.json",
            {
                "status": "failed_unpublished",
                "error_type": type(error).__name__,
                "message": str(error)[:2000],
                "traceback": traceback.format_exc(),
            },
        )
        raise
    finally:
        for item in cache:
            item.unpersist()
        spark.stop()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input", type=Path, default=ROOT / "DATA_/tinix/data/raw/tinix_Data.parquet"
    )
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--scratch", type=Path, help="Explicit Spark spill/shuffle directory")
    parser.add_argument(
        "--export-partitions",
        type=int,
        default=32,
        help="Number of output partitions written directly by local workers",
    )
    parser.add_argument(
        "--limit", type=int, help="Pilot prefix by source ID; not representative quality evaluation"
    )
    args = parser.parse_args()
    if args.limit is not None and args.limit <= 0:
        parser.error("--limit must be positive")
    if args.export_partitions <= 0:
        parser.error("--export-partitions must be positive")
    if not os.environ.get("PYSPARK_PYTHON"):
        parser.error("Set PYSPARK_PYTHON to the same environment as the driver")
    run(args)


if __name__ == "__main__":
    main()
