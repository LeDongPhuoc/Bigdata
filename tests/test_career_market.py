"""Contract tests for the persisted Spark market cubes; disposable databases only."""

from tests.test_tinix_analytics import VERSION

pytest_plugins = ["tests.test_tinix_analytics"]


def test_market_denominators_and_published_version(api_client, dataset_db):
    client, _ = api_client
    payload = {
        "source_manifest_sha256": VERSION,
        "denominator": 3,
        "skill_counts": {"python": 3},
        "co_mentions": [],
        "industry_year": [
            {"industry": "it", "year": 2024, "jobs": 2, "skills": [{"id": "python", "count": 2}]},
            {"industry": "it", "year": 2025, "jobs": 1, "skills": [{"id": "python", "count": 1}]},
            {
                "industry": "sales",
                "year": 2024,
                "jobs": 2,
                "skills": [{"id": "python", "count": 2}],
            },
        ],
    }
    receipt = {"source_manifest_sha256": VERSION, "source_rows": 3, "status": "validated_market_v1"}
    for name, data in [("market_v1", payload), ("market_v1_receipt", receipt)]:
        dataset_db.collection("tn_analytics").insert({"_key": name, "data": data})
    all_ = client.get("/api/v1/tinix/market", params={"version": VERSION}).json()
    assert all_["denominator"] == 3 and all_["skills"][0]["count"] == 3
    sector = client.get(
        "/api/v1/tinix/market", params={"version": VERSION, "industry": "it", "year": 2024}
    ).json()
    assert sector["denominator"] == 2 and sector["skills"][0]["count"] == 2
    assert (
        client.get("/api/v1/tinix/market", params={"version": VERSION, "year": 2024}).status_code
        == 422
    )
    assert client.get("/api/v1/tinix/market", params={"version": "b" * 64}).status_code == 409
    dataset_db.collection("tn_analytics").update(
        {"_key": "market_v1_receipt", "data": {**receipt, "source_manifest_sha256": "b" * 64}}
    )
    assert client.get("/api/v1/tinix/market", params={"version": VERSION}).status_code == 503


def test_cv_matching_is_explicit_and_private(api_client):
    client, _ = api_client
    original = client.get("/api/v1/users/me").json()
    resume = client.post(
        "/api/v1/workspace/resumes",
        json={"name": "CV Python", "skills": ["Python", "Private skill"]},
    )
    assert resume.status_code == 201, resume.text
    key = resume.json()["id"]
    matches = client.get(
        "/api/v1/tinix/profile-matches", params={"version": VERSION, "resume_id": key}
    )
    assert matches.status_code == 200, matches.text
    assert matches.json()["basis"] == "resume"
    assert matches.json()["mapped_skills"] == [{"id": "python", "label": "Python"}]
    assert matches.json()["unmapped_skills"] == ["Private skill"]
    assert client.get("/api/v1/users/me").json() == original
    empty = client.post("/api/v1/workspace/resumes", json={"name": "CV empty"}).json()
    empty_matches = client.get(
        "/api/v1/tinix/profile-matches", params={"version": VERSION, "resume_id": empty["id"]}
    ).json()
    assert empty_matches["basis"] == "resume"
    assert empty_matches["profile_skills_count"] == 0
    assert empty_matches["items"] == []  # Do not silently fall back to profile skills.
    other = client.post(
        "/api/v1/auth/register",
        json={
            "email": "other-cv@example.org",
            "display_name": "Other",
            "password": "Separate passphrase 2026!",
        },
    )
    assert other.status_code == 201, other.text
    assert (
        client.get(
            "/api/v1/tinix/profile-matches",
            params={"version": VERSION, "resume_id": key},
            headers={"Authorization": "Bearer " + other.json()["access_token"]},
        ).status_code
        == 404
    )


def test_cv_matching_splits_legacy_entries_and_uses_published_aliases(api_client, dataset_db):
    client, _ = api_client
    for key, label in [("cpp", "C++"), ("csharp", "C#"), ("java", "Java"), ("office", "Office")]:
        dataset_db.collection("tn_skills").insert({"_key": key, "label": label})
    dataset_db.collection("tn_analytics").insert(
        {"_key": "rules", "data": {"skills": {"office": ["MS Office"]}}}
    )
    raw = "Python, Java; C#\nC++; MS Office; Không biết Python"
    created = client.post("/api/v1/workspace/resumes", json={"name": "CV legacy", "skills": [raw]})
    assert created.status_code == 201
    key = created.json()["id"]
    matches = client.get(
        "/api/v1/tinix/profile-matches", params={"version": VERSION, "resume_id": key}
    ).json()
    assert {r["id"] for r in matches["mapped_skills"]} == {
        "python",
        "java",
        "csharp",
        "cpp",
        "office",
    }
    assert matches["unmapped_skills"] == ["Không biết Python"]
    assert {r["id"] for r in matches["items"]} == {"j1", "j2", "j3"}
    assert client.get(f"/api/v1/workspace/resumes/{key}").json()["skills"] == [raw]


def test_cv_matching_is_independent_of_profile_industry(api_client, dataset_db):
    client, app = api_client
    dataset_db.collection("tn_skills").insert({"_key": "excel", "label": "Excel"})
    dataset_db.collection("tn_industries").insert({"_key": "accounting", "label": "Kế toán"})
    dataset_db.collection("tn_analytics").insert(
        {
            "_key": "rules",
            "data": {
                "skills": {"excel": ["MS Excel"]},
                "sectors": {"accounting": ["Kế toán"], "it": ["Công nghệ thông tin"]},
            },
        }
    )
    dataset_db.collection("tn_jobs").insert(
        {
            "_key": "j4",
            "job_title": "Accounting example",
            "year": 2025,
            "company_name": None,
            "skill_ids": ["excel"],
            "salary": None,
            "normalized_v2": {"locations": {"display": None}},
        }
    )
    dataset_db.collection("tn_job_skills").insert({"_from": "tn_jobs/j4", "_to": "tn_skills/excel"})
    dataset_db.collection("tn_job_industries").insert(
        {"_from": "tn_jobs/j4", "_to": "tn_industries/accounting"}
    )
    user = app.state.db.collection("users").get("demo_a")
    app.state.db.collection("users").update(
        {"_key": "demo_a", "profile": {**user["profile"], "industry": "Kế toán"}}
    )
    created = client.post(
        "/api/v1/workspace/resumes", json={"name": "CV accounting", "skills": ["MS Excel"]}
    )
    assert created.status_code == 201
    params = {"version": VERSION, "resume_id": created.json()["id"]}
    matches = client.get("/api/v1/tinix/profile-matches", params=params).json()
    assert matches["basis"] == "resume" and matches["criteria_used"] == ["declared_skill_mentions"]
    assert [r["id"] for r in matches["items"]] == ["j4"]
    app.state.db.collection("users").update(
        {"_key": "demo_a", "profile": {**user["profile"], "industry": "Ngành ngoài danh mục"}}
    )
    mismatch = client.get("/api/v1/tinix/profile-matches", params=params).json()
    assert mismatch["industry_status"] == "not_declared"
    assert mismatch["items"] == matches["items"]
