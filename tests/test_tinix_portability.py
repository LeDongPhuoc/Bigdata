"""Verify copied outputs without changing their original manifest bytes."""

import hashlib
import json

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from pipelines.tinix.verify import verify


def retained_run(tmp_path):
    base = tmp_path / "full-original"
    base.mkdir()
    marker = b'{"source":"retained"}\n'
    (base / "manifest.json").write_bytes(marker)
    run = tmp_path / "processed-copy"
    run.mkdir()
    files = {}
    for name, rows, schema in [
        ("jobs.parquet", [{"id": 1}], None),
        ("vertices.parquet", [{"_key": "j1"}], None),
        ("edges.parquet", [], pa.schema([("_from", pa.string()), ("_to", pa.string())])),
    ]:
        directory = run / name
        directory.mkdir()
        path = directory / "part-00000.parquet"
        pq.write_table(pa.Table.from_pylist(rows, schema=schema), path)
        parts = [
            {
                "name": path.name,
                "rows": len(rows),
                "bytes": path.stat().st_size,
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            }
        ]
        files[name] = {
            "format": "parquet_dataset",
            "parts": parts,
            "rows": len(rows),
            "sha256": hashlib.sha256(json.dumps(parts, sort_keys=True).encode()).hexdigest(),
        }
    quality = {
        "graph": {
            "vertices": 1,
            "edges": 0,
            "edges_by_collection": [],
            "duplicate_vertices": 0,
            "duplicate_edges": 0,
            "missing_from": 0,
            "missing_to": 0,
            "invalid_vertex_keys": 0,
        },
        "counts": {"rows": 1, "distinct_ids": 1, "positive_skill_pairs": 0},
    }
    (run / "quality.json").write_text(json.dumps(quality))
    manifest = {
        "status": "validated_enriched_graph",
        "rows": 1,
        "files": files,
        "base": r"Z:\old-computer\full-original",
        "base_manifest_sha256": hashlib.sha256(marker).hexdigest(),
    }
    (run / "manifest.json").write_text(json.dumps(manifest))
    return base, run


def test_verify_relocated_parquet_without_rewriting_manifest(tmp_path):
    _, run = retained_run(tmp_path)
    original = (run / "manifest.json").read_bytes()
    result = verify(run)
    assert result["hashes_and_counts_verified"] and result["parts_checked"] == 3
    assert (run / "manifest.json").read_bytes() == original


def test_verify_relocated_run_rejects_changed_base(tmp_path):
    base, run = retained_run(tmp_path)
    (base / "manifest.json").write_text('{"source":"different"}')
    with pytest.raises(ValueError, match="Matching base manifest"):
        verify(run)
