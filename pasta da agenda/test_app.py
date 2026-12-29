from fastapi.testclient import TestClient

from app import app


def test_event_lifecycle_and_timezone_filter(tmp_path, monkeypatch):
    monkeypatch.setenv("SCHEDULE_DB_PATH", str(tmp_path / "test.db"))
    monkeypatch.setenv("SCHEDULE_API_TOKEN", "test-token")
    headers = {"Authorization": "Bearer test-token"}

    with TestClient(app) as client:
        created = client.post(
            "/events",
            headers=headers,
            json={
                "title": "Consulta",
                "start_at": "2026-12-29T14:00:00-03:00",
                "end_at": "2026-12-29T14:30:00-03:00",
                "location": "Clínica",
            },
        )
        assert created.status_code == 201
        event = created.json()

        listing = client.get(
            "/events",
            headers=headers,
            params={"from": "2026-12-29T16:30:00Z"},
        )
        assert [item["id"] for item in listing.json()] == [event["id"]]

        changed = client.patch(
            f"/events/{event['id']}",
            headers=headers,
            json={"title": "Consulta médica"},
        )
        assert changed.status_code == 200
        assert changed.json()["title"] == "Consulta médica"

        deleted = client.delete(f"/events/{event['id']}", headers=headers)
        assert deleted.status_code == 204
        assert client.get(f"/events/{event['id']}", headers=headers).status_code == 404


def test_rejects_missing_timezone_and_invalid_token(tmp_path, monkeypatch):
    monkeypatch.setenv("SCHEDULE_DB_PATH", str(tmp_path / "test.db"))
    monkeypatch.setenv("SCHEDULE_API_TOKEN", "test-token")

    with TestClient(app) as client:
        no_auth = client.get("/events")
        assert no_auth.status_code in (401, 403)
        invalid_auth = client.get(
            "/events", headers={"Authorization": "Bearer wrong-token"}
        )
        assert invalid_auth.status_code == 401

        invalid_time = client.post(
            "/events",
            headers={"Authorization": "Bearer test-token"},
            json={
                "title": "Sem fuso",
                "start_at": "2026-12-29T14:00:00",
                "end_at": "2026-12-29T15:00:00",
            },
        )
        assert invalid_time.status_code == 422


def test_rejects_null_event_times_on_update(tmp_path, monkeypatch):
    monkeypatch.setenv("SCHEDULE_DB_PATH", str(tmp_path / "test.db"))
    monkeypatch.setenv("SCHEDULE_API_TOKEN", "test-token")
    headers = {"Authorization": "Bearer test-token"}

    with TestClient(app) as client:
        created = client.post(
            "/events",
            headers=headers,
            json={
                "title": "Reunião",
                "start_at": "2026-12-29T14:00:00-03:00",
                "end_at": "2026-12-29T15:00:00-03:00",
            },
        )
        response = client.patch(
            f"/events/{created.json()['id']}",
            headers=headers,
            json={"start_at": None},
        )
        assert response.status_code == 422
