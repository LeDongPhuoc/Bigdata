"""Read-only verification of retained Tinix outputs; no Spark session needed."""

import argparse
import hashlib
import json
from pathlib import Path, PureWindowsPath

import pyarrow.parquet as pq

from pipelines.tinix.partition_writer import file_hash


def retained_base(run, manifest):
    """Resolve retained runs after extraction without rewriting hash-pinned manifests."""
    original = manifest["base"]
    name = PureWindowsPath(original).name if "\\" in original else Path(original).name
    if not name or name in {".", ".."}:
        raise ValueError("Invalid base run name")
    for candidate in [run.parent / name, Path(original)]:
        marker = candidate / "manifest.json"
        if marker.is_file() and file_hash(marker) == manifest["base_manifest_sha256"]:
            return candidate
    raise ValueError("Matching base manifest is missing; retain the complete Silver run")


def verify(run):
    run = run.resolve(strict=True)
    manifest = json.loads((run / "manifest.json").read_text(encoding="utf-8"))
    if manifest["status"] not in {"validated_silver_core", "validated_enriched_graph"}:
        raise ValueError("Run is not validated")
    parts_checked = 0
    for name, metadata in manifest["files"].items():
        path = (run / name).resolve(strict=True)
        if not path.is_relative_to(run):
            raise ValueError("Artifact path escapes run")
        if metadata.get("format") == "parquet_dataset":
            parts = metadata["parts"]
            if {p["name"] for p in parts} != {p.name for p in path.iterdir()}:
                raise ValueError("Unexpected or missing dataset files")
            for part in parts:
                part_path = (path / part["name"]).resolve(strict=True)
                if not part_path.is_relative_to(path):
                    raise ValueError("Part path escapes dataset")
                if (
                    file_hash(part_path) != part["sha256"]
                    or part_path.stat().st_size != part["bytes"]
                ):
                    raise ValueError("Part hash/size mismatch")
                with pq.ParquetFile(part_path) as parquet:
                    if parquet.metadata.num_rows != part["rows"]:
                        raise ValueError("Part rows mismatch")
                parts_checked += 1
            if sum(p["rows"] for p in parts) != metadata["rows"]:
                raise ValueError("Dataset count mismatch")
            if (
                hashlib.sha256(json.dumps(parts, sort_keys=True).encode()).hexdigest()
                != metadata["sha256"]
            ):
                raise ValueError("Dataset metadata hash mismatch")
        elif file_hash(path) != metadata["sha256"]:
            raise ValueError("File hash mismatch")
    quality = json.loads((run / "quality.json").read_text(encoding="utf-8"))
    if manifest["status"] == "validated_silver_core":
        if (
            quality["dangling_lineage"]
            or quality["counts"]["distinct_ids"] != manifest["representative_contents"]
            or quality["lineage_rows"] != manifest["source_rows"]
        ):
            raise ValueError("Silver integrity mismatch")
    else:
        graph = quality["graph"]
        edge_groups = {r["value"]: r["count"] for r in graph["edges_by_collection"]}
        if (
            graph["vertices"] != manifest["files"]["vertices.parquet"]["rows"]
            or graph["edges"] != manifest["files"]["edges.parquet"]["rows"]
            or edge_groups.get("tn_job_skills", 0) != quality["counts"]["positive_skill_pairs"]
        ):
            raise ValueError("Graph totals or job-skill coverage mismatch")
        if (
            quality["counts"]["rows"] != manifest["rows"]
            or quality["counts"]["distinct_ids"] != manifest["rows"]
            or any(
                graph[k]
                for k in [
                    "duplicate_vertices",
                    "duplicate_edges",
                    "missing_from",
                    "missing_to",
                    "invalid_vertex_keys",
                ]
            )
        ):
            raise ValueError("Enriched graph integrity mismatch")
        retained_base(run, manifest)
    return {
        "run": run.name,
        "status": manifest["status"],
        "parts_checked": parts_checked,
        "hashes_and_counts_verified": True,
        "database_written": False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    args = parser.parse_args()
    print(json.dumps(verify(args.run)))


if __name__ == "__main__":
    main()
