from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


def test_health() -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_login_and_me() -> None:
    response = client.post("/api/auth/login", json={"email": "admin@perform.local", "password": "password"})
    assert response.status_code == 200
    token = response.json()["access_token"]
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["role"] == "Admin"


def test_dashboard_module() -> None:
    response = client.get("/api/dashboard/overview")
    data = response.json()
    assert response.status_code == 200
    assert data["current_star"] >= 1
    assert data["predicted_star"] >= 1
    assert data["domains"]
    assert data["impacting_measures"]


def test_measure_module_and_drilldown() -> None:
    response = client.get("/api/measures?classification=hedis")
    data = response.json()
    assert response.status_code == 200
    assert data["total"] > 0
    measure_id = data["items"][0]["id"]
    detail = client.get(f"/api/measures/{measure_id}")
    assert detail.status_code == 200
    assert "providers" in detail.json()
    assert "members" in detail.json()


def test_provider_module() -> None:
    response = client.get("/api/providers")
    data = response.json()
    assert response.status_code == 200
    assert data["total"] > 0
    provider_id = data["items"][0]["id"]
    detail = client.get(f"/api/providers/{provider_id}")
    assert detail.status_code == 200
    assert "gaps" in detail.json()


def test_member_module() -> None:
    response = client.get("/api/members?risk_tier=high")
    data = response.json()
    assert response.status_code == 200
    assert data["total"] > 0
    member_id = data["items"][0]["id"]
    detail = client.get(f"/api/members/{member_id}")
    assert detail.status_code == 200
    assert "provider" in detail.json()


def test_eoy_prediction() -> None:
    reference = client.get("/api/reference").json()
    plan_id = reference["plans"][0]["id"]
    response = client.get(f"/api/predictions/eoy/{plan_id}")
    assert response.status_code == 200
    assert response.json()["confidence"] >= 0.8


def test_phase_two_focus_filters_goals_and_exports() -> None:
    focus = client.get("/api/measures/focus-recommendations")
    assert focus.status_code == 200
    assert focus.json()["total"] > 0

    filtered = client.get("/api/measures?star_range=1-3&rate_range=0.4-0.9")
    assert filtered.status_code == 200

    saved = client.post("/api/filters/save", json={"name": "High Risk", "scope": "members", "filters": {"risk_tier": "high"}})
    assert saved.status_code == 200
    assert client.get("/api/filters/saved?scope=members").json()["total"] == 1

    goals = client.get("/api/goals")
    assert goals.status_code == 200
    assert goals.json()["total"] > 0

    export = client.get("/api/export/measures.csv")
    assert export.status_code == 200
    assert "measure_id" in export.text

    report = client.get("/api/reports/dashboard.pdf")
    assert report.status_code == 200
    assert report.headers["content-type"] == "application/pdf"

