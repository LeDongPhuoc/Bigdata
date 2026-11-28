"""Download a pinned original Tinix Parquet, validating upstream size and SHA-256."""

import hashlib
import json
import urllib.request
from pathlib import Path

REPO = "tinixai/vietnamese-job-descriptions"
REVISION = "679c3a17347ff6ce769d9bf510c122a087493cf6"
ROOT = Path(__file__).resolve().parents[1]
DIRECTORY = ROOT / "DATA_/tinix/data/raw" / REVISION


def digest(path):
    value = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            value.update(block)
    return value.hexdigest()


def main():
    metadata_url = f"https://huggingface.co/api/datasets/{REPO}/tree/{REVISION}"
    with urllib.request.urlopen(metadata_url, timeout=30) as response:
        metadata = json.load(response)
    entry = next(item for item in metadata if item["path"] == "data.parquet")
    expected_hash = entry["lfs"]["oid"]
    expected_size = entry["size"]
    url = f"https://huggingface.co/datasets/{REPO}/resolve/{REVISION}/data.parquet"
    DIRECTORY.mkdir(parents=True, exist_ok=True)
    target = DIRECTORY / "data.parquet"
    if not target.exists():
        partial = DIRECTORY / "data.parquet.part"
        if partial.exists():
            raise SystemExit(
                f"Partial download exists; preserve or move it before retrying: {partial}"
            )
        print(f"Downloading {expected_size} bytes to {target}", flush=True)
        with urllib.request.urlopen(url, timeout=90) as response, partial.open("xb") as output:
            total = 0
            checkpoint = 0
            while block := response.read(1024 * 1024):
                output.write(block)
                total += len(block)
                if total - checkpoint >= 32 * 1024 * 1024:
                    print(f"Downloaded {total / 1024**2:.0f} MiB", flush=True)
                    checkpoint = total
        if partial.stat().st_size != expected_size or digest(partial) != expected_hash:
            raise SystemExit("Download verification failed; partial file preserved")
        if target.exists():
            raise SystemExit("Target appeared during download; refusing to replace it")
        partial.rename(target)
    if target.stat().st_size != expected_size or digest(target) != expected_hash:
        raise SystemExit("Existing raw file differs from upstream; refusing to overwrite")
    manifest = {
        "dataset": REPO,
        "revision": REVISION,
        "url": url,
        "metadata_url": metadata_url,
        "bytes": expected_size,
        "sha256": expected_hash,
        "license_declared_by_dataset": "cc-by-nc-4.0",
        "verification": "matched upstream LFS SHA-256 and file size",
        "spark_processed": False,
        "database_imported": False,
    }
    receipt = DIRECTORY / "source.json"
    if not receipt.exists():
        with receipt.open("x", encoding="utf-8") as output:
            json.dump(manifest, output, ensure_ascii=False, indent=2)
            output.write("\n")
    print(json.dumps(manifest, indent=2), flush=True)


if __name__ == "__main__":
    main()
