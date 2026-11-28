"""Plan or create a review ZIP with explicit data and documentation scope."""

import argparse
import hashlib
import json
import os
import re
import stat
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
EXCLUDED_DIRS = {
    ".git",
    ".aws",
    ".codex",
    ".agents",
    ".venv",
    ".audit-venv",
    "venv",
    "node_modules",
    "__pycache__",
    ".pytest_cache",
    ".ruff_cache",
    ".mypy_cache",
    "build",
    "dist",
    "backups",
    "test-results",
    "playwright-report",
    ".idea",
}
SOURCE_DIRS = {"backend", "database", "frontend", "pipelines", "scripts", "tests", "docker"}
ROOT_FILES = {
    "README.md",
    "AGENTS.md",
    ".env.example",
    ".dockerignore",
    ".gitignore",
    ".gitattributes",
    "compose.yaml",
    "Dockerfile",
    "pyproject.toml",
    "requirements.lock",
}
CORE_DOCS = {
    "README.md",
    "nhat-ky-chinh-sua.md",
    "api.openapi.json",
}
SUBMISSION_OMIT = {
    "AGENTS.md", "docs", "tests", "frontend/scripts",
    "scripts/start-rehearsal.ps1",
    "scripts/docker-project.ps1", "scripts/docker-project-engine.sh",
    "scripts/build_final_submission.py", "scripts/render_database_docs.py",
    "scripts/draw_tinix_architecture.py", "scripts/research_job_datasets.py",
    "scripts/check_http.py",
}
READY_RUNS = {"full-20261022-04", "processed-20261022-02", "market-20261025-01"}
RAW = "DATA_/tinix/data/raw/tinix_Data.parquet"
LEGACY_RAW = "DATA_/vietjobs-network/data/raw/vietjobs/VietJobs.csv"
REVISION = "679c3a17347ff6ce769d9bf510c122a087493cf6"
OFFICE_INPUTS = {
    "DATA_/BigData_Nhom20.docx",
    "DATA_/Bigdata_DoAn.pptx",
    "DATA_/NguyenThanhNam_LeDongPhuoc.pptx",
}
TEXT_SUFFIXES = {
    ".py",
    ".ts",
    ".tsx",
    ".js",
    ".mjs",
    ".cjs",
    ".json",
    ".md",
    ".txt",
    ".yaml",
    ".yml",
    ".toml",
    ".xml",
    ".html",
    ".ini",
    ".ps1",
    ".sh",
    ".svg",
}


def selected(relative, profile="submission", data="none"):
    parts = relative.parts
    name = relative.name
    if profile == "submission" and relative.parts[0] == "scripts" and relative.name not in {
        "init_env.py", "provision_runtime.py", "provision_tinix_reader.py",
        "run_tinix_processing.ps1", "start-spark-demo.ps1",
    }:
        return False
    if profile == "submission" and any(
        relative.as_posix() == entry or relative.as_posix().startswith(entry + "/")
        for entry in SUBMISSION_OMIT
    ):
        return False
    if any(p in EXCLUDED_DIRS or p.endswith(".egg-info") for p in parts):
        return False
    if name.startswith(".env") and name != ".env.example":
        return False
    if "credentials" in name.casefold() or name.casefold() == "login.json":
        return False
    if relative.suffix.lower() in {".pyc", ".pyo", ".tar", ".zip", ".7z", ".bak", ".pem", ".key"}:
        return False
    if len(parts) == 1:
        return name in ROOT_FILES
    if parts[0] in SOURCE_DIRS:
        return True
    if parts[0] == "docs":
        if profile == "source":
            return True
        return (len(parts) == 2 and name in CORE_DOCS) or (
            len(parts) > 2 and parts[1] in {"ky-thuat", "database", "assets"}
        )
    if profile == "source" and relative.as_posix() in OFFICE_INPUTS:
        return True
    if data != "ready":
        return False
    if relative.as_posix() in {RAW, f"DATA_/tinix/data/raw/{REVISION}/source.json"}:
        return True
    prefix = ("DATA_", "tinix", "data", "raw", "tinix_normalized")
    return parts[:5] == prefix and len(parts) > 6 and parts[5] in READY_RUNS


def collect_files(root, profile="submission", data="none"):
    root = root.resolve()
    result = []
    for directory, dirs, files in os.walk(root, followlinks=False):
        dirs[:] = [
            name
            for name in dirs
            if name not in EXCLUDED_DIRS
            and not name.endswith(".egg-info")
            and not (getattr((Path(directory) / name).lstat(), "st_file_attributes", 0) & 0x400)
            and not (Path(directory) / name).is_symlink()
        ]
        for name in files:
            path = Path(directory) / name
            info = path.lstat()
            if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
                continue
            if path.is_file() and selected(path.relative_to(root), profile, data):
                result.append(path)
    return sorted(result)


def local_secrets(root):
    values = set()
    for name in [".env", ".env.presentation"]:
        path = root / name
        if not path.exists():
            continue
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            key, sep, value = line.partition("=")
            value = value.strip().strip("\"'")
            if sep and any(word in key.upper() for word in ("PASSWORD", "SECRET", "TOKEN")):
                if len(value) >= 8:
                    values.add(value.encode())
    return values


def scan_secrets(files, secrets):
    patterns = [
        re.compile(rb"(?<![A-Za-z0-9])" + re.escape(s) + rb"(?![A-Za-z0-9])") for s in secrets
    ]
    for path in files:
        if path.suffix.lower() in TEXT_SUFFIXES or path.name in {".env.example", "Dockerfile"}:
            content = path.read_bytes()
            if any(pattern.search(content) for pattern in patterns):
                raise ValueError("Local credential literal found in " + path.name)


def ensure_required(root, files, data):
    available = {path.relative_to(root).as_posix() for path in files}
    required = {
        "compose.yaml",
        "database/seed.py",
        "requirements.lock",
        "frontend/package-lock.json",
        "README.md",
        "docker/build-wheels/setuptools-84.0.0-py3-none-any.whl",
    }
    if data == "ready":
        required |= {RAW}
        for run in READY_RUNS:
            required.add(f"DATA_/tinix/data/raw/tinix_normalized/{run}/manifest.json")
    if required - available:
        raise ValueError("Missing package inputs: " + ", ".join(sorted(required - available)))


def report_for(root, files, profile, data):
    sizes = [(path.stat().st_size, path.relative_to(root).as_posix()) for path in files]
    return {
        "status": "application_bundle_requires_database_provisioning",
        "profile": profile,
        "data": data,
        "file_count": len(files),
        "source_bytes": sum(n for n, _ in sizes),
        "source_mib": round(sum(n for n, _ in sizes) / 1024**2, 2),
        "contains_live_database": False,
        "credential_check": "local_env_literals_in_selected_text_only",
        "contains_draft_office_inputs": any(path.suffix.lower() in {".docx", ".pptx"} for path in files),
        "compressed_size": "Only known after writing the ZIP",
        "data_scope": "Retained raw, Silver/lineage, enriched graph and market"
        if data == "ready"
        else "Source only; datasets must be supplied separately",
        "excluded_directories": sorted(EXCLUDED_DIRS),
        "omitted_documents": [
            "historical reports/screenshots",
            "old rendered Word/PPT/PDF copies",
            "research alternatives",
        ]
        if profile == "submission"
        else [],
        "largest_files": [
            {"path": path, "mib": round(size / 1024**2, 2)}
            for size, path in sorted(sizes, reverse=True)[:12]
        ],
        "files": [path for _, path in sizes],
    }


def write_archive(root, files, output):
    output = output.resolve()
    destination = root.resolve() / "dist"
    if not output.is_relative_to(destination) or output.exists():
        raise ValueError("Choose a new ZIP path inside the project dist directory")
    output.parent.mkdir(parents=True, exist_ok=True)
    created = False
    try:
        with zipfile.ZipFile(
            output, "x", compression=zipfile.ZIP_DEFLATED, compresslevel=6
        ) as archive:
            created = True
            for path in files:
                archive.write(path, "bigdata/" + path.relative_to(root).as_posix())
        with zipfile.ZipFile(output) as archive:
            if archive.testzip() is not None:
                raise ValueError("ZIP CRC verification failed")
            if set(archive.namelist()) != {
                "bigdata/" + p.relative_to(root).as_posix() for p in files
            }:
                raise ValueError("ZIP inventory differs from the approved selection")
        value = hashlib.sha256()
        with output.open("rb") as handle:
            for block in iter(lambda: handle.read(1024 * 1024), b""):
                value.update(block)
        digest = value.hexdigest()
        return {
            "archive": str(output.relative_to(root)),
            "archive_bytes": output.stat().st_size,
            "archive_sha256": digest,
            "crc_passed": True,
        }
    except BaseException:
        if created and output.exists():
            output.unlink()  # Only this newly-created file, never another archive.
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=["submission", "source"], default="submission")
    parser.add_argument("--data", choices=["none", "ready"], default="none")
    parser.add_argument(
        "--write", action="store_true", help="Without this flag only write an inventory"
    )
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    files = collect_files(ROOT, args.profile, args.data)
    ensure_required(ROOT, files, args.data)
    scan_secrets(files, local_secrets(ROOT))
    report = report_for(ROOT, files, args.profile, args.data)
    if args.write and args.data == "ready":
        from pipelines.tinix.verify import verify

        base = ROOT / "DATA_/tinix/data/raw/tinix_normalized"
        enriched = json.loads((base / "processed-20261022-02/manifest.json").read_text(encoding="utf-8"))
        market = json.loads((base / "market-20261025-01/manifest.json").read_text(encoding="utf-8"))
        def digest(path):
            value = hashlib.sha256()
            with path.open("rb") as handle:
                for block in iter(lambda: handle.read(1024 * 1024), b""):
                    value.update(block)
            return value.hexdigest()
        if digest(ROOT / RAW) != enriched["source_raw_sha256"]:
            raise ValueError("Raw source hash mismatch")
        if (market["status"] != "validated_market_v1"
            or market["source_raw_sha256"] != enriched["source_raw_sha256"]
            or market["source_manifest_sha256"] != digest(base / "processed-20261022-02/manifest.json")
            or market["market_sha256"] != digest(base / "market-20261025-01/market.json")):
            raise ValueError("Market lineage or payload hash mismatch")
        report["raw_and_market_hashes_verified"] = True
        report["data_verification"] = [
            verify(ROOT / "DATA_/tinix/data/raw/tinix_normalized" / run)
            for run in sorted(READY_RUNS)
            if not run.startswith("market-")
        ]
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid4().hex[:8]
    if args.write:
        output = args.output or ROOT / "dist/submission" / f"bigdata-{args.data}-review-{stamp}.zip"
        report.update(write_archive(ROOT, files, output))
    target = ROOT / "dist/submission" / f"package-plan-{args.data}-{stamp}.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("x", encoding="utf-8") as handle:
        json.dump(report, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    print(
        json.dumps(
            {key: value for key, value in report.items() if key != "files"},
            ensure_ascii=False,
            indent=2,
        )
    )
    print("Inventory: " + str(target.relative_to(ROOT)))


if __name__ == "__main__":
    main()
