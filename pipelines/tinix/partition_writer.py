"""Create-only Parquet commit for Spark local mode, never a cluster filesystem sink."""

import hashlib
import json
import shutil
import uuid
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq


def file_hash(path):
    with Path(path).open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def write_attempt(index, rows, directory, arrow_schema, batch_size, attempt_id):
    directory = Path(directory)
    name = f"part-{index:05d}-attempt-{attempt_id}-{uuid.uuid4().hex}.parquet"
    final = directory / name
    partial = final.with_suffix(".parquet.part")
    count, batch = 0, []
    with (
        partial.open("xb") as handle,
        pq.ParquetWriter(handle, arrow_schema, compression="zstd") as writer,
    ):
        for row in rows:
            batch.append(row.asDict(recursive=True))
            if len(batch) >= batch_size:
                if shutil.disk_usage(directory).free < 1024**3:
                    raise OSError("Less than 1 GiB free on output drive")
                writer.write_table(pa.Table.from_pylist(batch, schema=arrow_schema))
                count += len(batch)
                batch.clear()
        if batch:
            writer.write_table(pa.Table.from_pylist(batch, schema=arrow_schema))
            count += len(batch)
    with pq.ParquetFile(partial) as parquet:
        if parquet.metadata.num_rows != count:
            raise ValueError("Attempt count differs")
    partial.rename(final)
    return {
        "partition": index,
        "attempt_file": name,
        "rows": count,
        "bytes": final.stat().st_size,
        "sha256": file_hash(final),
    }


def commit_attempts(target, attempts, metadata, partitions, arrow_schema):
    target, attempts = Path(target), Path(attempts)
    staging = target.with_name(target.name + ".part")
    if target.exists() or staging.exists():
        raise FileExistsError(target)
    if len(metadata) != partitions or {m["partition"] for m in metadata} != set(range(partitions)):
        raise ValueError("Missing or duplicate partition commits")
    # Validate every selected attempt before moving anything. Other attempts stay outside dataset.
    for item in metadata:
        name = item["attempt_file"]
        if Path(name).name != name:
            raise ValueError("Attempt must be a filename")
        path = attempts / name
        with pq.ParquetFile(path) as parquet:
            if (
                parquet.metadata.num_rows != item["rows"]
                or path.stat().st_size != item["bytes"]
                or file_hash(path) != item["sha256"]
                or not parquet.schema_arrow.equals(arrow_schema)
            ):
                raise ValueError("Attempt integrity differs")
    staging.mkdir()
    files = []
    for item in sorted(metadata, key=lambda m: m["partition"]):
        name = f"part-{item['partition']:05d}.parquet"
        (attempts / item["attempt_file"]).rename(staging / name)
        files.append({"name": name, **{k: item[k] for k in ["rows", "bytes", "sha256"]}})
    staging.rename(target)
    return {
        "format": "parquet_dataset",
        "rows": sum(m["rows"] for m in files),
        "bytes": sum(m["bytes"] for m in files),
        "parts": files,
        "sha256": hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest(),
    }


def export_partitioned(frame, target, arrow_schema, batch_size=500):
    if not frame.sparkSession.sparkContext.master.startswith("local["):
        raise ValueError("Local partition writer requires one shared local machine")
    target = target.resolve()
    attempts = target.with_name(target.name + ".attempts")
    if target.exists() or target.with_name(target.name + ".part").exists():
        raise FileExistsError(target)
    attempts.mkdir()  # create-only; a failed run must use a new output directory
    rdd = frame.rdd
    partitions = rdd.getNumPartitions()

    def write(index, rows):
        from pyspark import TaskContext

        yield write_attempt(
            index, rows, str(attempts), arrow_schema, batch_size, TaskContext.get().taskAttemptId()
        )

    metadata = rdd.mapPartitionsWithIndex(write).collect()  # only small per-task metadata
    result = commit_attempts(target, attempts, metadata, partitions, arrow_schema)
    print(f"EXPORT {target.name}: {result['rows']:,} rows / {partitions} parts", flush=True)
    return result
