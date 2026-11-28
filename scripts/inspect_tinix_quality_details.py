"""Supplementary read-only diagnostics; flags are not transformation decisions."""

import hashlib
import json
import re
import sys
from collections import Counter
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "build/tinix-profiling-deps"))
import duckdb  # noqa: E402


def salary_shape(value):
    if value is None or not value.strip():
        return "missing"
    text = value.strip().lower()
    if re.search("thỏa thuận|thoả thuận|đang cập nhật|cạnh tranh", text):
        return "negotiable_or_unspecified"
    patterns = (
        (r"([\d.]+)\s*-\s*([\d.]+)\s*(?:vnd|vnđ|đ)", "vnd_integer_range", False),
        (r"(\d+(?:[.,]\d+)?)\s*-\s*(\d+(?:[.,]\d+)?)\s*triệu", "million_range", True),
        (r"(\d+(?:\.\d+)?)\s*-\s*(\d+(?:\.\d+)?)\s*usd", "usd_range", True),
    )
    for pattern, label, decimal_point in patterns:
        match = re.fullmatch(pattern, text)
        if match:
            values = match.groups()
            if not decimal_point and any(
                not re.fullmatch(r"\d{1,3}(?:\.\d{3})+|\d+", x) for x in values
            ):
                return "ambiguous_numeric_separators"
            numbers = [
                Decimal(x.replace(",", ".") if decimal_point else x.replace(".", ""))
                for x in values
            ]
            if min(numbers) <= 0:
                return label + "_nonpositive"
            if numbers[0] > numbers[1]:
                return label + "_reversed"
            return label
    if re.search(r"trên|dưới|từ|up to|from|tới", text):
        return "one_sided_or_text_bound_review"
    return "other_format_review"


def main():
    folder = ROOT / "docs/nghien-cuu-du-lieu/reports"
    output = folder / "tinix-quality-details-2026-10-22.json"
    if output.exists():
        raise SystemExit("Preserve earlier output; choose a new run")
    base = json.loads((folder / "tinix-profile-2026-10-22.json").read_text(encoding="utf-8"))
    raw = ROOT / "DATA_/tinix/data/raw" / base["source"]["revision"] / "data.parquet"
    db = duckdb.connect(config={"memory_limit": "512MB", "threads": 2})
    path = "'" + str(raw).replace("'", "''") + "'"
    db.execute("CREATE VIEW raw AS SELECT * FROM read_parquet(" + path + ")")

    def query(sql):
        cursor = db.execute(sql)
        return [
            dict(zip([x[0] for x in cursor.description], row, strict=True))
            for row in cursor.fetchall()
        ]

    normalize = "lower(trim(regexp_replace(nfc_normalize(company_name),'\\s+',' ','g')))"
    company = query(
        f"SELECT count(DISTINCT company_name) raw_labels, "
        f"count(DISTINCT {normalize}) nfc_case_whitespace_labels FROM raw"
    )[0]
    company["variant_examples"] = query(f"""SELECT {normalize} normalized_label,
      count(DISTINCT company_name) raw_variants,count(*) rows,
      list(DISTINCT company_name) labels FROM raw WHERE company_name IS NOT NULL
      GROUP BY 1 HAVING count(DISTINCT company_name)>1 ORDER BY rows DESC LIMIT 8""")
    geo_text = (
        "regexp_replace(lower(nfc_normalize(coalesce(location,''))), "
        "'(việt nam|viet nam)\\s*[-–]?\\s*singapore', 'vietnam_industrial_park', 'g')"
    )
    vn = base["geography"]["vn_terms"]
    foreign = base["geography"]["foreign_terms"]
    db.execute(
        f"CREATE VIEW geo2 AS SELECT *, regexp_matches({geo_text},'{vn}') vn, "
        f"regexp_matches({geo_text},'{foreign}') foreign_marker FROM raw"
    )
    geography = query("""SELECT count(*) FILTER(WHERE vn AND NOT foreign_marker) vn_only,
      count(*) FILTER(WHERE NOT vn AND foreign_marker) foreign_only,
      count(*) FILTER(WHERE vn AND foreign_marker) mixed,
      count(*) FILTER(WHERE NOT vn AND NOT foreign_marker) unresolved FROM geo2""")[0]
    # Grouped source labels are reviewed in memory; no contact or description text is exported.
    shapes = Counter()
    for value, count in db.execute("SELECT salary,count(*) FROM raw GROUP BY salary").fetchall():
        shapes[salary_shape(value)] += count
    result = {
        "client_date": "2026-10-22",
        "source_sha256": base["source_sha256"],
        "scope": "all rows; diagnostics only, no persisted normalized dataset",
        "company": company,
        "geography": {
            "counts": geography,
            "rule": "NFC; suppress Vietnam-Singapore industrial-park phrase before country signals",
            "caveat": "not country ground truth; unresolved and mixed require mapping/review",
        },
        "salary_shape_counts": dict(shapes),
        "salary_rule": "strict whole-label range patterns with Decimal; no assumed pay period",
        "salary_caveat": "format diagnostics only; not validated market salary observations",
        "source_unchanged": hashlib.sha256(raw.read_bytes()).hexdigest() == base["source_sha256"],
    }
    assert result["source_unchanged"]
    assert sum(shapes.values()) == base["rows"]
    assert sum(geography.values()) == base["rows"]
    with output.open("x", encoding="utf-8") as handle:
        json.dump(result, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    db.close()
    print(json.dumps(result, ensure_ascii=True, indent=2))


if __name__ == "__main__":
    main()
