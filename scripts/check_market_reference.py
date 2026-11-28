"""Read-only, single-process reference for the published Spark market aggregates.

This checks computational results with PyArrow/Python. It is not a replacement
pipeline or a controlled performance comparison with Spark/other databases.
"""

import argparse
import hashlib
import json
import time
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path

import pyarrow
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "DATA_/tinix/data/raw/tinix_normalized/processed-20261022-02"
MARKET = SOURCE.parent / "market-20261025-01"


def sha(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    report_path = args.report.resolve()
    if not report_path.is_relative_to(ROOT / "build") or report_path.exists():
        raise ValueError("Use a new report path under project build")
    started = time.monotonic()
    manifest = json.loads((SOURCE / "manifest.json").read_text(encoding="utf-8"))
    receipt = json.loads((MARKET / "manifest.json").read_text(encoding="utf-8"))
    expected = json.loads((MARKET / "market.json").read_text(encoding="utf-8"))
    source_version = sha(SOURCE / "manifest.json")
    assert manifest["status"] == "validated_enriched_graph"
    assert receipt["status"] == "validated_market_v1"
    assert receipt["source_manifest_sha256"] == source_version
    assert receipt["market_sha256"] == sha(MARKET / "market.json")
    parts = manifest["files"]["jobs.parquet"]["parts"]
    for part in parts:
        assert sha(SOURCE / "jobs.parquet" / part["name"]) == part["sha256"]
    integrity_seconds = time.monotonic() - started
    computation_started = time.monotonic()
    seen, groups, global_skills, pairs = set(), Counter(), Counter(), Counter()
    skills_by_group = defaultdict(Counter)
    for part in parts:
        parquet = pq.ParquetFile(SOURCE / "jobs.parquet" / part["name"])
        for batch in parquet.iter_batches(
            batch_size=8192,
            columns=["id", "year", "normalized_v2.industries.ids", "positive_skill_ids"],
        ):
            for row in batch.to_pylist():
                record_id = row["id"]
                assert record_id not in seen, "Distinct job IDs are required"
                seen.add(record_id)
                industries = set(row["normalized_v2"]["industries"]["ids"] or [])
                skills = sorted(set(row["positive_skill_ids"] or []))
                global_skills.update(skills)
                pairs.update(combinations(skills, 2))
                for industry in industries:
                    group = (industry, int(row["year"]))
                    groups[group] += 1
                    skills_by_group[group].update(skills)
    calculation_seconds = time.monotonic() - computation_started
    actual = {
        "source_manifest_sha256": source_version,
        "source_run": SOURCE.name,
        "denominator": len(seen),
        "industry_year": [
            {
                "industry": industry,
                "year": year,
                "jobs": jobs,
                "skills": [
                    {"id": skill, "count": count}
                    for skill, count in sorted(
                        skills_by_group[(industry, year)].items(),
                        key=lambda item: (-item[1], item[0]),
                    )
                ],
            }
            for (industry, year), jobs in sorted(groups.items())
        ],
        "skill_counts": dict(global_skills),
        "co_mentions": [
            {
                "a": a,
                "b": b,
                "count": count,
                "jaccard": count / (global_skills[a] + global_skills[b] - count),
            }
            for (a, b), count in sorted(pairs.items())
        ],
    }
    assert len(seen) == receipt["source_rows"] == 576595
    assert actual == expected, "Reference aggregates differ from published Spark output"
    report = {
        "engine": "Single-process Python + PyArrow",
        "pyarrow_version": pyarrow.__version__,
        "scope": (
            "Market aggregates only, reads already normalized data; no raw normalization rerun"
        ),
        "source_version": source_version,
        "source_parts_verified": len(parts),
        "rows_and_distinct_ids": len(seen),
        "industry_year_groups": len(groups),
        "skill_pairs": len(pairs),
        "all_market_values_equal": True,
        "accounting_2025": groups[("accounting", 2025)],
        "administration_2025": groups[("administration", 2025)],
        "integrity_verification_seconds": round(integrity_seconds, 3),
        "read_and_calculation_seconds": round(calculation_seconds, 3),
        "total_seconds": round(time.monotonic() - started, 3),
        "spark_receipt_application_id": receipt["application_id"],
        "source_or_database_written": False,
        "performance_conclusion": (
            "One reference run, different execution path/cache/day; no speedup or scale claim"
        ),
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    with report_path.open("x", encoding="utf-8") as handle:
        handle.write(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(report))


if __name__ == "__main__":
    main()
