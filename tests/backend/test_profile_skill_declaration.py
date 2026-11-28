def test_custom_profession_skill_without_dataset(client, login, db):
    headers = login()
    seed_revision = db.collection("skills").get("demo_python")["_rev"]
    original_count = db.collection("skills").count()
    body = {"name": "  Kế toán thuế  ", "proficiency": 4, "years_experience": 3}
    first = client.post("/api/v1/profiles/me/skills", headers=headers, json=body)
    assert first.status_code == 200
    assert first.json()["verified"] is False
    again = client.post(
        "/api/v1/profiles/me/skills", headers=headers, json={**body, "name": "KẾ TOÁN THUẾ"}
    )
    assert again.status_code == 200
    assert again.json()["skill_id"] == first.json()["skill_id"]
    assert db.collection("skills").count() == original_count + 1
    assert db.collection("skills").get("demo_python")["_rev"] == seed_revision
    profile = client.get("/api/v1/profiles/me", headers=headers).json()
    assert any(row["name"] == "Kế toán thuế" for row in profile["skills"])
    assert (
        client.post(
            "/api/v1/profiles/me/skills", headers=headers, json={**body, "verified": True}
        ).status_code
        == 422
    )
    assert client.post("/api/v1/profiles/me/skills", json=body).status_code == 401


def test_custom_skill_validation_and_distinct_specialties(client, login):
    headers = login()
    body = {"name": "Kiểm toán nội bộ", "proficiency": 2, "years_experience": 1}
    a = client.post("/api/v1/profiles/me/skills", headers=headers, json=body)
    b = client.post(
        "/api/v1/profiles/me/skills", headers=headers, json={**body, "name": "Kiểm toán thuế"}
    )
    assert a.status_code == b.status_code == 200
    assert a.json()["skill_id"] != b.json()["skill_id"]
    assert (
        client.post(
            "/api/v1/profiles/me/skills", headers=headers, json={**body, "name": "   "}
        ).status_code
        == 422
    )


def test_industry_and_summary_free_form_not_dataset_enum(client, login, db):
    headers = login()
    me = client.get("/api/v1/users/me", headers=headers)
    profile = {
        **me.json()["profile"],
        "industry": "Bảo tồn di sản và phục hồi hiện vật",
        "professional_summary": "Chuyên phục hồi đồ gốm, mong muốn làm việc tại bảo tàng.",
        "headline": "Chuyên viên phục hồi hiện vật",
    }
    response = client.patch(
        "/api/v1/profiles/me", headers={**headers, "If-Match": me.headers["ETag"]}, json=profile
    )
    assert response.status_code == 200
    assert response.json()["profile"]["industry"] == profile["industry"]
    assert (
        db.collection("users").get("demo_a")["profile"]["professional_summary"]
        == profile["professional_summary"]
    )
