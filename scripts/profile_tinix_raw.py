"""Whole-file, read-only Tinix profiling; this is not a Spark ETL or import."""

import argparse
import hashlib
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "build/tinix-profiling-deps"))
import duckdb  # noqa: E402

RAW = ROOT / "DATA_/tinix/data/raw/679c3a17347ff6ce769d9bf510c122a087493cf6/data.parquet"
DEFAULT_OUTPUT = ROOT / "docs/nghien-cuu-du-lieu/reports/tinix-profile-2026-10-22.json"


def file_hash(path):
    value = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            value.update(block)
    return value.hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, default=RAW)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    if args.output.exists():
        raise SystemExit("Choose a new output path; earlier reports are preserved")
    started = time.perf_counter()
    sha_before = file_hash(args.input)
    receipt = json.loads(args.input.with_name("source.json").read_text(encoding="utf-8"))
    if sha_before != receipt["sha256"]:
        raise SystemExit("Raw differs from the downloaded source receipt")
    temp = ROOT / "build/tinix-profile-tmp"
    temp.mkdir(parents=True, exist_ok=True)
    db = duckdb.connect(
        config={
            "memory_limit": "768MB",
            "threads": 2,
            "temp_directory": str(temp),
            "max_temp_directory_size": "2GB",
        }
    )
    # A fixed local path is SQL-quoted; no external or user-controlled SQL is executed.
    quoted_path = "'" + str(args.input.resolve()).replace("'", "''") + "'"
    db.execute("CREATE VIEW raw AS SELECT * FROM read_parquet(" + quoted_path + ")")

    def query(sql):
        cursor = db.execute(sql)
        names = [field[0] for field in cursor.description]
        return [dict(zip(names, row, strict=True)) for row in cursor.fetchall()]

    schema = query("DESCRIBE raw")
    columns = [row["column_name"] for row in schema]
    rows = query("SELECT count(*) n FROM raw")[0]["n"]
    report = {
        "client_date": "2026-10-22",
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "scope": "all rows in original Parquet; read-only diagnostic rules, not cleaned data",
        "engine": "duckdb",
        "engine_version": duckdb.__version__,
        "limits": {"memory_limit": "768MB", "threads": 2, "temp_disk_limit": "2GB"},
        "source": receipt,
        "source_sha256": sha_before,
        "source_bytes": args.input.stat().st_size,
        "rows": rows,
        "schema": schema,
        "column_profiles": [],
        "spark_processed": False,
        "database_imported": False,
    }
    for field in columns:
        col = '"' + field.replace('"', '""') + '"'
        text = f"CAST({col} AS VARCHAR)"
        metrics = query(f"""
            SELECT count(*) FILTER (WHERE {col} IS NULL) nulls,
              count(*) FILTER (WHERE {col} IS NOT NULL AND trim({text})='') empty_strings,
              count(DISTINCT sha256({text})) distinct_nonnull,
              max(length({text})) max_length,
              quantile_cont(length({text}),0.5) median_length,
              quantile_cont(length({text}),0.95) p95_length
            FROM raw""")[0]
        metrics["field"] = field
        report["column_profiles"].append(metrics)
    print("Full schema/missing/distinct profiles complete", flush=True)
    report["identity"] = query("""SELECT count(DISTINCT id) distinct_ids,
        count(*) FILTER (WHERE id IS NULL) missing_ids, min(id) min_id, max(id) max_id,
        count(*) FILTER (WHERE year < 2000 OR year > 2026 OR year IS NULL) unusual_years
        FROM raw""")[0]
    report["distributions"] = {}
    for field in (
        "year",
        "job_type",
        "experience_level",
        "education_level",
        "job_position",
        "job_industry",
        "salary",
        "location",
        "company_name",
    ):
        report["distributions"][field] = query(
            f'SELECT "{field}" label,count(*) count FROM raw '
            f'GROUP BY "{field}" ORDER BY count DESC,label LIMIT 60'
        )
    report["placeholder_counts"] = {}
    for field in columns[1:-1]:
        report["placeholder_counts"][field] = query(f"""
            SELECT lower(trim("{field}")) label,count(*) count FROM raw
            WHERE lower(trim("{field}")) IN
              ('không','không yêu cầu','không yêu cầu kinh nghiệm','đang cập nhật',
               'chưa xác định','thỏa thuận','thoả thuận','nan','null','none','n/a','na','0','[]')
            GROUP BY 1 ORDER BY count DESC""")
    vn_terms = (
        "việt nam|vietnam|hồ chí minh|ho chi minh|hcm|hà nội|ha noi|hanoi|hải phòng|hai phong|"
        "đà nẵng|da nang|cần thơ|can tho|an giang|bà rịa|bắc giang|bắc kạn|bạc liêu|bắc ninh|"
        "bến tre|bình định|bình dương|bình phước|bình thuận|cà mau|cao bằng|đắk lắk|đắc lắc|"
        "đắk nông|điện biên|đồng nai|đồng tháp|gia lai|hà giang|hà nam|hà tĩnh|hải dương|"
        "hậu giang|hòa bình|hoà bình|hưng yên|khánh hòa|khánh hoà|kiên giang|kon tum|lai châu|"
        "lâm đồng|lạng sơn|lào cai|long an|nam định|nghệ an|ninh bình|ninh thuận|phú thọ|"
        "phú yên|quảng bình|quảng nam|quảng ngãi|quảng ninh|quảng trị|sóc trăng|sơn la|"
        "tây ninh|thái bình|thái nguyên|thanh hóa|thanh hoá|huế|tiền giang|trà vinh|"
        "tuyên quang|vĩnh long|vĩnh phúc|yên bái"
    )
    foreign_terms = (
        "nhật bản|japan|singapore|thái lan|thailand|philippines|campuchia|cambodia|"
        "đài loan|taiwan|trung quốc|china|hàn quốc|korea|united states|united kingdom|"
        "canada|australia|nước ngoài|overseas|malaysia|indonesia|germany|new zealand"
    )
    db.execute(
        "CREATE VIEW geo AS SELECT *, regexp_matches(lower(coalesce(location,'')), '"
        + vn_terms
        + "') vn_signal, regexp_matches(lower(coalesce(location,'')), '"
        + foreign_terms
        + "') foreign_signal FROM raw"
    )
    report["geography"] = {
        "rules": "location substring diagnostics; not authoritative country validation",
        "vn_terms": vn_terms,
        "foreign_terms": foreign_terms,
        "counts": query("""SELECT count(*) FILTER (WHERE vn_signal AND NOT foreign_signal) vn_only,
          count(*) FILTER (WHERE foreign_signal AND NOT vn_signal) foreign_only,
          count(*) FILTER (WHERE vn_signal AND foreign_signal) mixed,
          count(*) FILTER (WHERE NOT vn_signal AND NOT foreign_signal) unresolved FROM geo""")[0],
        "foreign_location_labels": query("""SELECT location label,count(*) count FROM geo
          WHERE foreign_signal GROUP BY location ORDER BY count DESC LIMIT 25"""),
    }
    print("Full category/placeholder/geography scans complete", flush=True)
    fields_no_id = [name for name in columns if name != "id"]
    fields_no_id_year = [name for name in fields_no_id if name != "year"]

    def structure(fields, normalized=False):
        expressions = []
        for field in fields:
            value = '"' + field + '"'
            if normalized:
                value = (
                    "lower(trim(regexp_replace(nfc_normalize(" + value + "), '\\s+', ' ', 'g')))"
                )
            expressions.append('"' + field + '" := ' + value)
        return "to_json(struct_pack(" + ",".join(expressions) + "))"

    key_fields = ["job_title", "company_name", "location", "job_description", "requirements"]
    db.execute(
        "CREATE TEMP TABLE fingerprints AS SELECT id,year, "
        + "sha256("
        + structure(fields_no_id)
        + ") exact_content, "
        + "sha256("
        + structure(fields_no_id_year)
        + ") content_without_year, "
        + "sha256("
        + structure(key_fields, normalized=True)
        + ") normalized_core FROM raw"
    )
    report["duplicates"] = {}
    for name in ("exact_content", "content_without_year", "normalized_core"):
        report["duplicates"][name] = query(f"""SELECT sum(n) rows_in_groups,
            sum(n-1) extra_rows_after_first,count(*) groups,max(n) largest_group
            FROM (SELECT count(*) n FROM fingerprints GROUP BY {name} HAVING count(*)>1)""")[0]
        report["duplicates"][name]["example_groups"] = query(f"""
          SELECT count(*) count,min(id) first_id,max(id) last_id,
            count(DISTINCT year) distinct_years FROM fingerprints
          GROUP BY {name} HAVING count(*)>1 ORDER BY count DESC,first_id LIMIT 8""")
    report["duplicate_definitions"] = {
        "exact_content": "all 13 source fields except id; SHA-256 of typed JSON struct",
        "content_without_year": "all source fields except id and year; not automatic dedup",
        "normalized_core": "five core text fields, NFC+lower+whitespace; candidate repeats only",
    }
    report["salary_diagnostics"] = query("""SELECT
        count(*) FILTER (WHERE regexp_matches(lower(salary),'usd|\\$')) usd_signal,
        count(*) FILTER (WHERE regexp_matches(lower(salary),'triệu|trieu')) million_signal,
        count(*) FILTER (WHERE regexp_matches(lower(salary),'thỏa thuận|thoả thuận')) negotiable,
        count(*) FILTER (WHERE regexp_matches(salary,'[0-9]')) contains_digits,
        count(*) FILTER (WHERE regexp_matches(lower(salary),'năm|year|annual')) annual_signal,
        count(*) FILTER (WHERE regexp_matches(lower(salary),'giờ|hour')) hourly_signal,
        count(*) FILTER (WHERE regexp_matches(lower(salary),'ngày|day')) daily_signal,
        count(*) FILTER (WHERE trim(salary) IN ('0','0 triệu','0.0 triệu')) zero_literal
        FROM raw""")[0]
    report["readiness_counts"] = query("""SELECT
        count(*) FILTER (WHERE trim(coalesce(company_name,''))<>'') nonempty_company,
        count(*) FILTER (WHERE trim(coalesce(job_description,''))<>'') nonempty_description,
        count(*) FILTER (WHERE trim(coalesce(requirements,''))<>'') nonempty_requirements,
        count(*) FILTER (WHERE trim(coalesce(job_description,''))<>''
            OR trim(coalesce(requirements,''))<>'') some_skill_extraction_text
        FROM raw""")[0]
    report["source_sha256_after"] = file_hash(args.input)
    assert report["source_sha256_after"] == sha_before
    report["raw_unchanged"] = True
    report["elapsed_seconds"] = round(time.perf_counter() - started, 3)
    db.close()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as output:
        json.dump(report, output, ensure_ascii=False, indent=2)
        output.write("\n")
    print(
        json.dumps(
            {
                key: report[key]
                for key in ("rows", "identity", "duplicates", "readiness_counts", "elapsed_seconds")
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
