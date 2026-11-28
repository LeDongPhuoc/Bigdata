"""Read-only interactive Spark session over the actual source and published Parquet."""

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import urlopen
from uuid import uuid4

from pyspark.sql import SparkSession
from pyspark.sql import functions as F

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "DATA_/tinix/data/raw/tinix_normalized/processed-20261022-02"
manifest = json.loads((SOURCE / "manifest.json").read_text(encoding="utf-8"))
if manifest["status"] != "validated_enriched_graph" or manifest["scope"] != "full_source":
    raise ValueError("A validated full source is required")
scratch = Path(os.environ["SPARK_LOCAL_DIRS"]).resolve()
if not scratch.is_relative_to(ROOT / "build"):
    raise ValueError("Spark scratch must stay inside project build")
spark = (
    SparkSession.builder.master("local[2]")
    .appName("Career-Data-Live-Demo")
    .config("spark.ui.enabled", "true")
    .config("spark.ui.port", "4040")
    .config("spark.ui.bindAddress", "127.0.0.1")
    .config("spark.driver.host", "127.0.0.1")
    .config("spark.driver.bindAddress", "127.0.0.1")
    .config("spark.sql.shuffle.partitions", "8")
    .config("spark.sql.adaptive.enabled", "false")
    .config("spark.driver.maxResultSize", "16m")
    .config("spark.local.dir", str(scratch))
    .getOrCreate()
)
spark.sparkContext.setLogLevel("WARN")
raw = spark.read.parquet((ROOT / "DATA_/tinix/data/raw/tinix_Data.parquet").as_posix())
jobs = spark.read.parquet(
    *[
        (SOURCE / "jobs.parquet" / p["name"]).as_posix()
        for p in manifest["files"]["jobs.parquet"]["parts"]
    ]
).select(
    "id",
    "year",
    "job_title",
    "company_name",
    F.col("salary").alias("salary_raw"),
    F.col("location").alias("location_raw"),
    F.col("normalized_v2.salary").alias("salary_normalized"),
    F.col("normalized_v2.locations.display").alias("location_display"),
    F.col("normalized_v2.industries.ids").alias("industry_ids"),
    F.col("positive_skill_ids").alias("skill_ids"),
)
jobs.createOrReplaceTempView("jobs_normalized")
industry_counts = (
    jobs.select("id", "year", F.explode("industry_ids").alias("industry"))
    .groupBy("industry", "year")
    .agg(F.countDistinct("id").alias("jobs"))
)


def top_skills(industry="accounting", year=2025):
    return (
        jobs.where((F.col("year") == year) & F.array_contains("industry_ids", industry))
        .select("id", F.explode("skill_ids").alias("skill"))
        .groupBy("skill")
        .agg(F.countDistinct("id").alias("jobs"))
        .orderBy(F.desc("jobs"), "skill")
    )


def show_change(record_id=14803):
    raw.where(F.col("id") == record_id).select("id", "salary", "location", "job_industry").show(
        truncate=90
    )
    jobs.where(F.col("id") == record_id).select(
        "id", "salary_normalized", "location_display", "industry_ids", "skill_ids"
    ).show(truncate=90)


def check():
    raw_rows, normalized_rows = raw.count(), jobs.count()
    result = industry_counts.where(
        (F.col("industry") == "accounting") & (F.col("year") == 2025)
    ).first()
    assert raw_rows == 606878 and normalized_rows == 576595 and result.jobs == 13273
    ui = spark.sparkContext.uiWebUrl
    assert urlopen(ui, timeout=5).status == 200
    report = {
        "spark_version": spark.version,
        "application_id": spark.sparkContext.applicationId,
        "master": spark.sparkContext.master,
        "spark_ui": ui,
        "raw_rows": raw_rows,
        "normalized_rows": normalized_rows,
        "accounting_2025": result.jobs,
        "source_unchanged": True,
        "scope": "Read-only interactive analytical demonstration; not a normalization rerun",
    }
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    target = ROOT / "build/tinix-normalization" / f"spark-live-demo-{stamp}-{uuid4().hex[:8]}.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("x", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2)
        handle.write("\n")
    print(json.dumps(report), flush=True)
    return report


print("\nSpark is ready. UI: " + str(spark.sparkContext.uiWebUrl), flush=True)
print(
    "Try: raw.printSchema(); jobs.count(); show_change(); top_skills().show(10); "
    'industry_counts.explain("formatted")',
    flush=True,
)
print("Read-only demo. Finish with: spark.stop(); exit()", flush=True)
