"""Package selection and credential/archive protection without touching real data."""

import zipfile

import pytest

from scripts.package_project import collect_files, local_secrets, scan_secrets, write_archive


def put(root, name, content="fixture"):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)
    return path


def test_submission_omits_nested_env_duplicates_and_historical_reports(tmp_path):
    for name in [
        "backend/app.py",
        "frontend/package-lock.json",
        "docs/README.md",
        "docs/ky-thuat/testing.md",
        ".env.example",
        ".env",
        ".env.presentation",
        "frontend/node_modules/module.js",
        "DATA_/vietjobs-network/.venv/package.py",
        "docs/reports/old.json",
        "build/probe.py",
        "dist/old.txt",
        "DATA_/tinix/data/raw/tinix_Data.parquet",
        "DATA_/tinix/data/raw/679c3a17347ff6ce769d9bf510c122a087493cf6/data.parquet",
        "DATA_/tinix/data/raw/tinix_normalized/full-20261022-04/lineage.parquet/part-0.parquet",
    ]:
        put(tmp_path, name)
    selected = {p.relative_to(tmp_path).as_posix() for p in collect_files(tmp_path, data="ready")}
    assert selected == {
        "backend/app.py",
        "frontend/package-lock.json",
        "docs/README.md",
        "docs/ky-thuat/testing.md",
        ".env.example",
        "DATA_/tinix/data/raw/tinix_Data.parquet",
        "DATA_/tinix/data/raw/tinix_normalized/full-20261022-04/lineage.parquet/part-0.parquet",
    }
    assert not any(p.parts[0] == "DATA_" for p in collect_files(tmp_path, data="none"))


def test_local_credential_literals_are_rejected_without_printing_them(tmp_path):
    put(tmp_path, ".env", "ARANGO_PASSWORD=weak0009\n")
    source = put(tmp_path, "backend/example.py", "password = 'weak0009'")
    with pytest.raises(ValueError) as error:
        scan_secrets([source], local_secrets(tmp_path))
    assert "weak0009" not in str(error.value)


def test_zip_inventory_crc_and_existing_archive_preserved(tmp_path):
    source = put(tmp_path, "backend/app.py", "fixture source")
    output = tmp_path / "dist/review.zip"
    result = write_archive(tmp_path, [source], output)
    assert result["crc_passed"]
    with zipfile.ZipFile(output) as archive:
        assert archive.namelist() == ["bigdata/backend/app.py"]
        assert archive.read("bigdata/backend/app.py") == b"fixture source"
    original = output.read_bytes()
    with pytest.raises(ValueError):
        write_archive(tmp_path, [source], output)
    assert output.read_bytes() == original
    with pytest.raises(ValueError):
        write_archive(tmp_path, [source], tmp_path / "outside.zip")
