"""Owner isolation and revision semantics on disposable application databases."""


def test_resume_lifecycle_and_ownership(client, register):
    owner, _ = register()
    other, _ = register()
    created = client.post(
        "/api/v1/workspace/resumes",
        headers=owner,
        json={
            "name": "CV kế toán",
            "skills": ["Excel", "Excel", "Kế toán thuế"],
            "experience": [{"organization": "A", "role": "Kế toán"}],
        },
    )
    assert created.status_code == 201, created.text
    resume = created.json()
    assert resume["skills"] == ["Excel", "Kế toán thuế"]
    assert "user_id" not in resume
    path = "/api/v1/workspace/resumes/" + resume["id"]
    assert client.get(path, headers=other).status_code == 404
    assert client.get("/api/v1/workspace/resumes", headers=other).json()["items"] == []
    assert client.put(path, headers=owner, json={"name": "CV mới"}).status_code == 428
    assert (
        client.put(
            path, headers={**owner, "If-Match": '"outdated"'}, json={"name": "CV mới"}
        ).status_code
        == 412
    )
    changed = client.put(
        path, headers={**owner, "If-Match": created.headers["ETag"]}, json={"name": "CV mới"}
    )
    assert changed.status_code == 200, changed.text
    assert (
        client.delete(path, headers={**other, "If-Match": changed.headers["ETag"]}).status_code
        == 404
    )
    assert (
        client.delete(path, headers={**owner, "If-Match": changed.headers["ETag"]}).status_code
        == 204
    )
    assert client.get(path, headers=owner).status_code == 404


def test_resume_limits_and_validation(client, register):
    headers, _ = register()
    assert (
        client.post(
            "/api/v1/workspace/resumes", headers=headers, json={"name": "CV", "skills": [" "]}
        ).status_code
        == 422
    )
    for i in range(5):
        result = client.post("/api/v1/workspace/resumes", headers=headers, json={"name": f"CV {i}"})
        assert result.status_code == 201, result.text
    assert (
        client.post(
            "/api/v1/workspace/resumes", headers=headers, json={"name": "Sixth"}
        ).status_code
        == 409
    )
