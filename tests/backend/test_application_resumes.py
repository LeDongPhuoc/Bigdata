"""The submitted CV is an immutable snapshot with the application's consent scope."""


def test_submitted_cv_snapshot_ownership_and_revocation(client, register, login, db):
    candidate, user = register()
    other, _ = register()
    recruiter = login("demo_c")
    employee = login("demo_r")
    resume = client.post(
        "/api/v1/workspace/resumes",
        headers=candidate,
        json={
            "name": "CV Python",
            "full_name": "Applicant",
            "skills": ["Python"],
            "summary": "Original content",
        },
    )
    assert resume.status_code == 201, resume.text
    resume_id = resume.json()["id"]
    assert (
        client.post(
            "/api/v1/jobs/demo_backend/applications",
            headers=other,
            json={"consent": True, "resume_id": resume_id},
        ).status_code
        == 404
    )
    assert db.collection("application_resumes").count() == 0
    assert (
        client.post(
            "/api/v1/jobs/demo_backend/applications",
            headers=candidate,
            json={"consent": False, "resume_id": resume_id},
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/v1/jobs/demo_backend/applications",
            headers=candidate,
            json={"consent": True, "resume_ref": "resume_documents/" + resume_id},
        ).status_code
        == 422
    )
    submitted = client.post(
        "/api/v1/jobs/demo_backend/applications",
        headers=candidate,
        json={"consent": True, "resume_id": resume_id},
    )
    assert submitted.status_code == 201, submitted.text
    assert submitted.json()["has_resume"] is True
    path = "/api/v1/applications/" + submitted.json()["id"]
    for headers in [candidate, recruiter]:
        snapshot = client.get(path + "/resume", headers=headers)
        assert snapshot.status_code == 200, snapshot.text
        assert snapshot.json()["data"]["summary"] == "Original content"
    for headers in [other, employee]:
        assert client.get(path + "/resume", headers=headers).status_code == 404
    updated = client.put(
        "/api/v1/workspace/resumes/" + resume_id,
        headers={**candidate, "If-Match": resume.headers["ETag"]},
        json={"name": "Changed", "summary": "Changed content"},
    )
    assert updated.status_code == 200, updated.text
    assert (
        client.get(path + "/resume", headers=recruiter).json()["data"]["summary"]
        == "Original content"
    )
    assert (
        client.delete(
            "/api/v1/workspace/resumes/" + resume_id,
            headers={**candidate, "If-Match": updated.headers["ETag"]},
        ).status_code
        == 204
    )
    assert client.get(path + "/resume", headers=recruiter).status_code == 200
    stale = client.post(path + "/withdraw", headers={**candidate, "If-Match": '"outdated"'})
    assert stale.status_code == 412 and db.collection("application_resumes").count() == 1
    reviewing = client.patch(
        path + "/status",
        headers={**recruiter, "If-Match": submitted.headers["ETag"]},
        json={"status": "reviewing"},
    )
    assert reviewing.status_code == 200, reviewing.text
    withdrawn = client.post(
        path + "/withdraw", headers={**candidate, "If-Match": reviewing.headers["ETag"]}
    )
    assert withdrawn.status_code == 200 and withdrawn.json()["has_resume"] is False
    assert db.collection("application_resumes").count() == 0
    assert client.get(path + "/resume", headers=candidate).status_code == 404
    assert client.get(path, headers=recruiter).status_code == 404


def test_managed_jobs_follow_verified_membership(client, register, login):
    candidate, _ = register()
    manager = login("demo_c")
    employee = login("demo_r")
    assert client.get("/api/v1/jobs/managed", headers=candidate).json()["items"] == []
    assert client.get("/api/v1/jobs/managed", headers=employee).json()["items"] == []
    result = client.get("/api/v1/jobs/managed", headers=manager)
    assert result.status_code == 200, result.text
    assert "demo_backend" in {row["id"] for row in result.json()["items"]}


def test_rejected_application_can_revoke_cv_without_changing_status(client, register, login, db):
    owner, _ = register()
    other, _ = register()
    recruiter = login("demo_c")
    resume = client.post("/api/v1/workspace/resumes", headers=owner, json={"name": "CV"})
    created = client.post(
        "/api/v1/jobs/demo_backend/applications",
        headers=owner,
        json={"consent": True, "resume_id": resume.json()["id"]},
    )
    assert created.status_code == 201, created.text
    path = "/api/v1/applications/" + created.json()["id"]
    rejected = client.patch(
        path + "/status",
        headers={**recruiter, "If-Match": created.headers["ETag"]},
        json={"status": "rejected"},
    )
    assert rejected.status_code == 200, rejected.text
    assert (
        client.post(
            path + "/revoke-consent", headers={**other, "If-Match": rejected.headers["ETag"]}
        ).status_code
        == 404
    )
    result = client.post(
        path + "/revoke-consent", headers={**owner, "If-Match": rejected.headers["ETag"]}
    )
    assert result.status_code == 200, result.text
    assert (
        result.json()["status"] == "rejected"
        and result.json()["has_resume"] is False
        and result.json()["consent"] is False
    )
    assert db.collection("application_resumes").count() == 0
    assert client.get(path + "/resume", headers=recruiter).status_code == 404
