"""Read-only Spark readiness check; no normalization or database writes."""

import argparse
import hashlib
import json
import platform
from datetime import datetime
from pathlib import Path

from pyspark.sql import SparkSession
from pyspark.sql import functions as F

ROOT = Path(__file__).resolve().parents[1]
EXPECTED_HASH = "4d5e11b58490edc40900386986de71e844cd9f0f3a5fc714418747f66462f834"


def digest(path):
    result = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            result.update(block)
    return result.hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input", type=Path, default=ROOT / "DATA_/tinix/data/raw/tinix_Data.parquet"
    )
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(args.output)
    path = args.input.resolve(strict=True)
    before = digest(path)
    if before != EXPECTED_HASH:
        raise ValueError("Input differs from pinned Tinix source; stop for review")
    scratch = ROOT / "build/tinix-spark-smoke/tmp"
    scratch.mkdir(parents=True, exist_ok=True)
    spark = (
        SparkSession.builder.appName("Tinix-ReadOnly-Smoke")
        .master("local[2]")
        .config("spark.ui.enabled", "false")
        .config("spark.driver.host", "127.0.0.1")
        .config("spark.driver.bindAddress", "127.0.0.1")
        .config("spark.sql.shuffle.partitions", "8")
        .config("spark.local.dir", str(scratch))
        .getOrCreate()
    )
    try:
        spark.sparkContext.setLogLevel("WARN")
        # Exercise Python workers as well as the JVM Parquet reader.
        worker_result = spark.sparkContext.parallelize([1, 2], 2).map(lambda x: x + 1).collect()
        assert worker_result == [2, 3]
        frame = spark.read.parquet(path.as_posix())
        frame.printSchema()
        assert len(frame.columns) == 14
        stats = (
            frame.agg(
                F.count("*").alias("rows"),
                F.countDistinct("id").alias("distinct_ids"),
                F.sum(F.length("job_description")).alias("description_characters"),
                F.sum(F.col("company_name").isNull().cast("long")).alias("null_company"),
            )
            .first()
            .asDict()
        )
        assert stats["rows"] == stats["distinct_ids"] == 606878
        assert stats["null_company"] == 106
        years = [row.asDict() for row in frame.groupBy("year").count().orderBy("year").collect()]
        assert {row["year"]: row["count"] for row in years} == {
            2022: 111033,
            2023: 129674,
            2024: 159049,
            2025: 160386,
            2026: 46736,
        }
        assert digest(path) == before
        result = {
            "checked_at": datetime.now().astimezone().isoformat(),
            "input": str(path),
            "sha256": before,
            "spark_version": spark.version,
            "python_version": platform.python_version(),
            "java_version": spark.sparkContext._jvm.java.lang.System.getProperty("java.version"),
            "master": spark.sparkContext.master,
            "python_workers_passed": True,
            "schema": frame.schema.jsonValue(),
            "statistics": stats,
            "years": years,
            "raw_unchanged": True,
            "scope": "read-only smoke; not Silver/Gold ETL, import or UI integration",
        }
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("x", encoding="utf-8") as handle:
            json.dump(result, handle, ensure_ascii=False, indent=2)
        print(json.dumps(result, ensure_ascii=False, indent=2), flush=True)
    finally:
        spark.stop()


if __name__ == "__main__":
    main()
