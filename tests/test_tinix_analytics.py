"""Real AQL/API tests on an isolated dataset; application fixture is isolated too."""

from uuid import uuid4

import pytest
from arango import ArangoClient
from fastapi.testclient import TestClient

from backend.app import create_app
from backend.core.config import AppSettings
from backend.core.security import hash_password
from backend.modules.auth.repository import AuthRepository

VERSION = "a" * 64


@pytest.fixture
def dataset_db(settings):
    client = ArangoClient(hosts=settings.url)
    system = client.db("_system", username=settings.username, password=settings.password)
    name = "tinix_test_" + uuid4().hex
    try:
        system.create_database(name)
        dataset = client.db(name, username=settings.username, password=settings.password)
        for collection in [
            "tn_import_runs",
            "tn_jobs",
            "tn_analytics",
            "tn_skills",
            "tn_locations",
            "tn_industries",
            "tn_company_labels",
        ]:
            dataset.create_collection(collection)
        for edge in [
            "tn_job_skills",
            "tn_job_locations",
            "tn_job_industries",
            "tn_job_company_labels",
        ]:
            dataset.create_collection(edge, edge=True)
        dataset.collection("tn_import_runs").insert(
            {
                "_key": "source",
                "status": "validated",
                "dataset_run": "fixture",
                "manifest_sha256": VERSION,
            }
        )
        dataset.collection("tn_jobs").add_index(
            {"type": "persistent", "fields": ["year", "_key"], "name": "idx_tinix_year_keys"}
        )
        dataset.collection("tn_skills").insert({"_key": "python", "label": "Python"})
        for key in ["a", "b"]:
            dataset.collection("tn_locations").insert({"_key": key, "label": key})
        for key in ["it", "sales"]:
            dataset.collection("tn_industries").insert({"_key": key, "label": key})
        for key, year, regions in [
            ("j1", 2024, ["a", "b"]),
            ("j2", 2024, ["b"]),
            ("j3", 2025, ["a"]),
        ]:
            dataset.collection("tn_jobs").insert(
                {
                    "_key": key,
                    "year": year,
                    "job_title": key,
                    "company_name": None,
                    "location_ids": regions,
                    "industry_ids": ["it", "sales"],
                    "skill_ids": ["python"],
                    "duplicate_count": 1,
                    "normalized_v2": {
                        "locations": {"display": "a; b"},
                        "salary": {"min_original": "9999999999999999.99"},
                    },
                    "salary_min_minor": 999999999999999999,
                }
            )
            for edge, target, values in [
                ("tn_job_locations", "tn_locations", regions),
                ("tn_job_industries", "tn_industries", ["it", "sales"]),
                ("tn_job_skills", "tn_skills", ["python"]),
            ]:
                for value in values:
                    dataset.collection(edge).insert(
                        {"_from": "tn_jobs/" + key, "_to": target + "/" + value}
                    )
        for name_ in ["statistics", "quality"]:
            dataset.collection("tn_analytics").insert(
                {
                    "_key": name_,
                    "dataset_run": "fixture",
                    "data": {
                        "denominator": 3,
                        "years": [{"value": 2024, "count": 2}, {"value": 2025, "count": 1}],
                        "locations": [],
                        "industries": [],
                        "skills": [{"value": "python", "count": 3}],
                        "salary_cohorts": ["not publishable"],
                    },
                }
            )
        yield dataset
    finally:
        assert name.startswith("tinix_test_") and len(name) == 43
        if system.has_database(name):
            system.delete_database(name)
        client.close()


@pytest.fixture
def api_client(db, dataset_db, settings):
    app = create_app(AppSettings(database=settings, jwt_secret="x" * 48), db=db)
    with TestClient(app) as client:
        app.state.tinix_db = dataset_db
        actor = db.collection("users").get("demo_a")
        AuthRepository(db).insert(
            {
                "user_id": actor["_id"],
                "password_hash": hash_password("Isolated test password 2026!"),
            }
        )
        login = client.post(
            "/api/v1/auth/login",
            json={"email": actor["email"], "password": "Isolated test password 2026!"},
        )
        assert login.status_code == 200
        client.headers["Authorization"] = "Bearer " + login.json()["access_token"]
        yield client, app


def test_intersection_counts_and_cursor(api_client):
    client, _ = api_client
    params = {
        "version": VERSION,
        "year": 2024,
        "location": "a",
        "industry": "it",
        "skill": "python",
    }
    data = client.get("/api/v1/tinix/summary", params=params).json()
    assert data["total"] == 1  # multi-label content counted once, intersection not marginal sum
    assert data["years"] == [{"value": 2024, "count": 1}]
    first = client.get("/api/v1/tinix/jobs", params={"version": VERSION, "limit": 2}).json()
    second = client.get(
        "/api/v1/tinix/jobs", params={"version": VERSION, "limit": 2, "after": first["next"]}
    ).json()
    assert [d["id"] for d in first["items"] + second["items"]] == ["j1", "j2", "j3"]
    assert second["next"] is None


def test_discovery_search_graph_and_saved_resume(api_client, dataset_db):
    from pipelines.tinix.serving import configure_search

    client, _ = api_client
    assert configure_search(dataset_db) == 3
    result = client.get(
        "/api/v1/tinix/discover", params={"version": VERSION, "keyword": "j1", "location": "a"}
    )
    assert result.status_code == 200, result.text
    assert [r["id"] for r in result.json()["items"]] == ["j1"]
    assert (
        client.get(
            "/api/v1/tinix/discover", params={"version": VERSION, "keyword": "not-present"}
        ).json()["items"]
        == []
    )
    similar = client.get("/api/v1/tinix/jobs/j1/similar", params={"version": VERSION})
    assert similar.status_code == 200, similar.text
    assert {r["id"] for r in similar.json()["items"]} == {"j2", "j3"}
    assert all(r["score"] == 1 for r in similar.json()["items"])
    saved = client.post("/api/v1/workspace/saved", json={"job_id": "j1", "version": VERSION})
    assert saved.status_code == 201, saved.text
    repeated = client.post("/api/v1/workspace/saved", json={"job_id": "j1", "version": VERSION})
    assert repeated.json()["id"] == saved.json()["id"]
    resume = client.post(
        "/api/v1/workspace/resumes", json={"name": "Test CV", "skills": ["Python"]}
    )
    assert resume.status_code == 201, resume.text
    path = "/api/v1/workspace/saved/" + saved.json()["id"]
    updated = client.patch(
        path,
        headers={"If-Match": saved.headers["ETag"]},
        json={"stage": "preparing", "note": "Improve CV", "resume_id": resume.json()["id"]},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["resume_id"] == resume.json()["id"]
    assert (
        client.delete(
            "/api/v1/workspace/resumes/" + resume.json()["id"],
            headers={"If-Match": resume.headers["ETag"]},
        ).status_code
        == 204
    )
    final = client.get("/api/v1/workspace/saved").json()["items"]
    assert len(final) == 1 and final[0]["resume_id"] is None
    assert client.delete(path, headers={"If-Match": updated.headers["ETag"]}).status_code == 412
    assert (
        client.delete(path, headers={"If-Match": '"' + final[0]["revision"] + '"'}).status_code
        == 204
    )
    assert (
        client.get("/api/v1/tinix/summary", params={"version": VERSION, "skill": "python"}).json()[
            "total"
        ]
        == 3
    )
    assert (
        client.get("/api/v1/tinix/summary", params={"version": VERSION, "skill": "missing"}).json()[
            "total"
        ]
        == 0
    )


def test_version_auth_validation_and_incomplete(api_client, dataset_db):
    client, app = api_client
    assert client.get("/api/v1/tinix/summary", params={"version": "b" * 64}).status_code == 409
    assert (
        client.get(
            "/api/v1/tinix/jobs", params={"version": VERSION, "after": "' OR true"}
        ).status_code
        == 422
    )
    assert (
        client.get("/api/v1/tinix/jobs", params={"version": VERSION, "limit": 51}).status_code
        == 422
    )
    dataset_db.collection("tn_import_runs").update({"_key": "source", "status": "loading"})
    assert client.get("/api/v1/tinix/metadata").status_code == 503
    app.dependency_overrides.clear()
    client.headers.pop("Authorization")
    assert client.get("/api/v1/tinix/metadata").status_code == 401


def test_metadata_and_exact_detail(api_client):
    client, _ = api_client
    meta = client.get("/api/v1/tinix/metadata").json()
    assert meta["version"] == VERSION
    assert "salary_cohorts" not in meta["statistics"]
    data = client.get("/api/v1/tinix/jobs/j1", params={"version": VERSION}).json()
    assert data["job"]["normalized_v2"]["salary"]["min_original"] == "9999999999999999.99"
    assert "salary_min_minor" not in data["job"]
    assert client.get("/api/v1/tinix/jobs/j999", params={"version": VERSION}).status_code == 404


def test_cohort_skills_and_real_graph(api_client, dataset_db):
    client, _ = api_client
    full = client.get("/api/v1/tinix/cohort-skills", params={"version": VERSION}).json()
    assert full["denominator"] == 3 and full["skills"] == [{"value": "Python", "count": 3}]
    assert full["engine"] == "Spark persisted aggregates"
    params = {"version": VERSION, "year": 2024, "location": "a"}
    result = client.get("/api/v1/tinix/cohort-skills", params=params)
    assert result.status_code == 200, result.text
    assert result.json()["denominator"] == 1
    assert result.json()["skills"] == [{"value": "Python", "count": 1}]
    # Repeated evidence edges must not count the same content twice.
    dataset_db.collection("tn_job_skills").insert(
        {"_from": "tn_jobs/j1", "_to": "tn_skills/python"}
    )
    assert (
        client.get("/api/v1/tinix/cohort-skills", params=params).json()["skills"][0]["count"] == 1
    )
    empty = client.get(
        "/api/v1/tinix/cohort-skills", params={"version": VERSION, "skill": "missing"}
    ).json()
    assert empty["denominator"] == 0 and empty["skills"] == []
    graph = client.get("/api/v1/tinix/jobs/j1/graph", params={"version": VERSION})
    assert graph.status_code == 200, graph.text
    data = graph.json()
    ids = {node["id"] for node in data["nodes"]}
    assert ids == {
        "tn_jobs/j1",
        "tn_skills/python",
        "tn_locations/a",
        "tn_locations/b",
        "tn_industries/it",
        "tn_industries/sales",
    }
    assert all(e["source"] in ids and e["target"] in ids for e in data["edges"])
    assert not data["truncated"]
    for i in range(90):
        key = f"test_skill_{i}"
        dataset_db.collection("tn_skills").insert({"_key": key, "label": key})
        dataset_db.collection("tn_job_skills").insert(
            {"_from": "tn_jobs/j1", "_to": "tn_skills/" + key}
        )
    limited = client.get("/api/v1/tinix/jobs/j1/graph", params={"version": VERSION}).json()
    assert limited["truncated"] and len(limited["nodes"]) == 81 and len(limited["edges"]) == 80
    # Cross a batch boundary using actual AQL; repeated evidence still counts once.
    large = [{"_key": f"j{100000 + i}", "year": 2099} for i in range(20001)]
    dataset_db.collection("tn_jobs").insert_many(large)
    pairs = [{"_from": "tn_jobs/" + row["_key"], "_to": "tn_skills/python"} for row in large]
    dataset_db.collection("tn_job_skills").insert_many(pairs)
    dataset_db.collection("tn_job_skills").insert_many(pairs)
    batched = client.get("/api/v1/tinix/cohort-skills", params={"version": VERSION, "year": 2099})
    assert batched.status_code == 200, batched.text
    assert batched.json()["denominator"] == 20001
    assert batched.json()["skills"] == [{"value": "Python", "count": 20001}]
    assert (
        client.get("/api/v1/tinix/jobs/j999/graph", params={"version": VERSION}).status_code == 404
    )
    assert (
        client.get("/api/v1/tinix/cohort-skills", params={"version": "b" * 64}).status_code == 409
    )
    client.headers.pop("Authorization")
    assert client.get("/api/v1/tinix/jobs/j1/graph", params={"version": VERSION}).status_code == 401


def test_profile_matches_preserve_unknown_and_canonical_skill(api_client, dataset_db):
    client, app = api_client
    data = client.get("/api/v1/tinix/profile-matches", params={"version": VERSION}).json()
    assert {row["id"] for row in data["items"]} == {"j1", "j2", "j3"}
    assert data["exhaustive_ranking"] is False
    assert "sql" in data["unmapped_skills"]
    before = app.state.db.collection("skills").get("demo_python")["_rev"]
    result = client.post(
        "/api/v1/profiles/me/skills",
        json={"name": "Python", "canonical_id": "python", "proficiency": 4, "years_experience": 2},
    )
    assert result.status_code == 200
    assert result.json()["skill_id"] == "demo_python"
    assert app.state.db.collection("skills").get("demo_python")["_rev"] == before
    custom = client.post(
        "/api/v1/profiles/me/skills",
        json={"name": "Kỹ thuật canh tác hữu cơ", "proficiency": 3, "years_experience": 2},
    )
    assert custom.status_code == 200
    data = client.get("/api/v1/tinix/profile-matches", params={"version": VERSION}).json()
    assert "Kỹ thuật canh tác hữu cơ" in data["unmapped_skills"]
    user = app.state.db.collection("users").get("demo_a")
    profile = {**user["profile"], "industry": "Bảo tồn di sản"}
    app.state.db.collection("users").update({"_key": "demo_a", "profile": profile})
    unknown = client.get("/api/v1/tinix/profile-matches", params={"version": VERSION}).json()
    assert unknown["industry_status"] == "not_mapped" and unknown["items"] == []
    dataset_db.collection("tn_analytics").insert(
        {"_key": "rules", "data": {"sectors": {"it": ["Ngành thử"]}}}
    )
    app.state.db.collection("users").update(
        {"_key": "demo_a", "profile": {**profile, "industry": "Ngành thử"}}
    )
    known = client.get("/api/v1/tinix/profile-matches", params={"version": VERSION}).json()
    assert known["industry_status"] == "matched" and len(known["items"]) == 3


def test_profile_matches_recount_skills_after_candidate_cap(api_client, dataset_db):
    client, _ = api_client
    dataset_db.collection("tn_skills").insert({"_key": "sql", "label": "SQL"})
    # SQL's first 5,000 edges exclude the best match. Python still selects it.
    # Ranking must count both actual skills, not only its one retained pool vote.
    fillers = [
        {
            "_key": f"j0{i:05d}",
            "job_title": "SQL reference",
            "company_name": None,
            "year": 2025,
            "skill_ids": ["sql"],
            "salary": None,
            "normalized_v2": {"locations": {"display": None}},
        }
        for i in range(5000)
    ]
    best = {
        **fillers[0],
        "_key": "j9999999",
        "job_title": "Python and SQL reference",
        "skill_ids": ["python", "sql"],
    }
    dataset_db.collection("tn_jobs").insert_many([*fillers, best])
    dataset_db.collection("tn_job_skills").insert_many(
        [{"_from": "tn_jobs/" + row["_key"], "_to": "tn_skills/sql"} for row in fillers]
        + [
            {"_from": "tn_jobs/j9999999", "_to": "tn_skills/python"},
            {"_from": "tn_jobs/j9999999", "_to": "tn_skills/sql"},
        ]
    )
    result = client.get("/api/v1/tinix/profile-matches", params={"version": VERSION})
    assert result.status_code == 200, result.text
    response = result.json()
    assert response["candidate_limit_per_skill"] == 5000
    assert response["exhaustive_ranking"] is False
    assert response["items"][0]["id"] == "j9999999"
    assert response["items"][0]["overlap"] == 2
    assert all(row["overlap"] == len(row["matched"]) for row in response["items"])
