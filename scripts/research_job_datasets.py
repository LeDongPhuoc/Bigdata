"""Bounded public metadata/sample checks; no application database or raw CSV writes."""

import argparse
import csv
import hashlib
import io
import json
import urllib.request
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "docs/reports/dataset-compatibility-check-2026-10-21.json"
MAX_RESPONSE = 16 * 1024 * 1024


def fetch(url):
    request = urllib.request.Request(
        url, headers={"User-Agent": "VietJobs-academic-dataset-review/1.0"}
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        body = response.read(MAX_RESPONSE + 1)
        if len(body) > MAX_RESPONSE:
            raise ValueError("Response exceeds bounded research budget")
        return body


def json_url(url):
    return json.loads(fetch(url))


def profile_csv(repo, filename):
    meta = json_url("https://api.github.com/repos/" + repo)
    revision = json_url(
        "https://api.github.com/repos/" + repo + "/commits/" + meta["default_branch"]
    )["sha"]
    url = f"https://raw.githubusercontent.com/{repo}/{revision}/{filename}"
    raw = fetch(url)
    encoding = "utf-8-sig"
    try:
        text = raw.decode(encoding)
    except UnicodeDecodeError:
        encoding = "cp1252"
        text = raw.decode(encoding)
    reader = csv.DictReader(io.StringIO(text, newline=""))
    fields = reader.fieldnames
    rows = 0
    missing = Counter()
    sites = Counter()
    locations = Counter()
    fingerprints = set()
    duplicate = 0
    for row in reader:
        rows += 1
        for field in fields:
            if not (row.get(field) or "").strip():
                missing[field] += 1
        sites[row.get("site", "not_present")] += 1
        locations[row.get("location") or row.get("Location") or "not_present"] += 1
        digest = hashlib.sha256(json.dumps(row, sort_keys=True).encode()).hexdigest()
        duplicate += digest in fingerprints
        fingerprints.add(digest)
    return {
        "repository": "https://github.com/" + repo,
        "revision": revision,
        "download_url": url,
        "bytes": len(raw),
        "sha256": hashlib.sha256(raw).hexdigest(),
        "decoded_encoding": encoding,
        "rows_profiled": rows,
        "columns": fields,
        "missing_empty_string_counts": dict(missing),
        "exact_duplicate_rows_including_all_columns": duplicate,
        "site_counts": dict(sites),
        "top_location_labels": locations.most_common(10),
        "github_license_metadata": meta.get("license"),
        "scope": "whole public CSV profiled in memory; no raw dataset saved or DB import",
    }


def profile_tinix():
    repo = "tinixai/vietnamese-job-descriptions"
    base = "https://huggingface.co/api/datasets/" + repo
    info = json_url(base)
    files = json_url(base + "/tree/" + info["sha"] + "?recursive=true")
    size = json_url("https://datasets-server.huggingface.co/size?dataset=" + repo)
    preview_url = (
        "https://datasets-server.huggingface.co/rows?dataset="
        + repo
        + "&config=default&split=train&offset=0&length=100"
    )
    preview_raw = fetch(preview_url)
    preview = json.loads(preview_raw)
    rows = [item["row"] for item in preview.get("rows", [])]
    fields = [item["name"] for item in preview.get("features", [])]
    missing = {field: sum(row.get(field) in (None, "") for row in rows) for field in fields}
    important = ("company_name", "job_title", "location", "requirements", "year")
    return {
        "dataset": "https://huggingface.co/datasets/" + repo,
        "revision": info["sha"],
        "gated": info.get("gated"),
        "card_license": info.get("cardData", {}).get("license"),
        "files": [{key: item.get(key) for key in ("path", "size", "type")} for item in files],
        "size_api": size,
        "sample_url": preview_url,
        "sample_response_sha256": hashlib.sha256(preview_raw).hexdigest(),
        "sample_rows": len(rows),
        "reported_total_rows": preview.get("num_rows_total"),
        "fields": fields,
        "sample_missing_null_or_empty": missing,
        "sample_distinct_counts": {
            key: len({str(row.get(key)) for row in rows}) for key in important
        },
        "sample_year_counts": dict(Counter(str(row.get("year")) for row in rows)),
        "sample_location_labels": Counter(str(row.get("location")) for row in rows).most_common(8),
        "scope": "metadata + first 100 viewer rows only; no full download, dedup or import",
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=REPORT)
    args = parser.parse_args()
    if args.output.exists():
        raise SystemExit("Choose a new report name to preserve previous research")
    report = {
        "client_date": "2026-10-21",
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "sources": {},
    }
    checks = {
        "tinix": profile_tinix,
        "vietnam_it_jobs": lambda: profile_csv(
            "SonPhatTranDeveloper/IT-Job-Posting", "job_descriptions.csv"
        ),
        "vietnam_data_jobs": lambda: profile_csv(
            "phuocnguyen90/Data_job_analysis_notebook", "Data_Jobs.csv"
        ),
    }
    for key, check in checks.items():
        try:
            report["sources"][key] = check()
            print(key + ": checked", flush=True)
        except Exception as error:
            report["sources"][key] = {"error": type(error).__name__ + ": " + str(error)}
            print(key + ": " + type(error).__name__, flush=True)
    args.output.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(str(args.output))


if __name__ == "__main__":
    main()
