"""Export a source duplicate group and its existing normalized representative, read-only."""

import argparse
import json
from pathlib import Path

import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "DATA_/tinix/data/raw"
CORE = DATA / "tinix_normalized/full-20261022-04"
FINAL = DATA / "tinix_normalized/processed-20261022-02"


def records(run, dataset, columns):
    manifest = json.loads((run / "manifest.json").read_text(encoding="utf-8"))
    for part in manifest["files"][dataset]["parts"]:
        with pq.ParquetFile(run / dataset / part["name"]) as parquet:
            for batch in parquet.iter_batches(batch_size=500, columns=columns):
                yield from batch.to_pylist()


def review(source_id):
    representative = next(
        (
            r["representative_id"]
            for r in records(CORE, "lineage.parquet", ["id", "representative_id"])
            if r["id"] == source_id
        ),
        None,
    )
    if representative is None:
        raise ValueError("Source ID not found in lineage")
    lineage = [
        r
        for r in records(
            CORE,
            "lineage.parquet",
            ["id", "representative_id", "duplicate_count", "content_fingerprint"],
        )
        if r["representative_id"] == representative
    ]
    ids = {r["id"] for r in lineage}
    raw_rows = []
    with pq.ParquetFile(DATA / "tinix_Data.parquet") as raw:
        fields = [name for name in raw.schema_arrow.names if name != "id"]
        for batch in raw.iter_batches(batch_size=500):
            values = batch.column(batch.schema.get_field_index("id")).to_pylist()
            positions = [i for i, value in enumerate(values) if value in ids]
            for position in positions:
                raw_rows.append(
                    {
                        name: batch.column(i)[position].as_py()
                        for i, name in enumerate(batch.schema.names)
                    }
                )
            if len(raw_rows) == len(ids):
                break
    if len(fields) != 13 or len(raw_rows) != len(ids):
        raise ValueError("Source schema/member count mismatch")
    differences = [
        name for name in fields if any(row[name] != raw_rows[0][name] for row in raw_rows)
    ]
    if differences:
        raise ValueError(
            "Unexpected differences in exact duplicate group: " + ", ".join(differences)
        )
    normalized = next(
        (
            r
            for r in records(
                FINAL,
                "jobs.parquet",
                ["id", "duplicate_count", "normalized", "normalized_v2", "positive_skill_ids"],
            )
            if r["id"] == representative
        ),
        None,
    )
    if normalized is None or normalized["duplicate_count"] != len(ids):
        raise ValueError("Normalized representative/member count mismatch")
    return {
        "requested_source_id": source_id,
        "representative_id": representative,
        "source_ids": sorted(ids),
        "source_rows_in_group": len(ids),
        "extra_duplicate_rows": len(ids) - 1,
        "all_13_source_fields_equal": True,
        "compared_fields": fields,
        "lineage": sorted(lineage, key=lambda r: r["id"]),
        "raw_rows": sorted(raw_rows, key=lambda r: r["id"]),
        "normalized_representative": normalized,
        "interpretation": (
            "All source members map to this existing normalization; raw is preserved. "
            "No Spark rerun or database write."
        ),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--id", type=int, required=True, help="Any source ID, including a duplicate"
    )
    parser.add_argument(
        "--output", type=Path, help="New JSON file; existing files are never overwritten"
    )
    args = parser.parse_args()
    result = review(args.id)
    target = args.output or FINAL / f"duplicate_review_{result['representative_id']}.json"
    target = target.resolve()
    if not target.is_relative_to(ROOT) or target.suffix.lower() != ".json":
        parser.error("Output must be a JSON file inside the workspace")
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("x", encoding="utf-8") as handle:
        json.dump(result, handle, ensure_ascii=False, indent=2, default=str)
        handle.write("\n")
    print(
        json.dumps(
            {
                "output": str(target),
                "source_ids": result["source_ids"],
                "representative_id": result["representative_id"],
                "all_13_source_fields_equal": True,
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
