import httpx
import pytest

from app.database import AuditLog, CandidateProfile
from app.routers import visibility
from tests.conftest import auth

URL = "/api/talent/visibility"
BODY = {
    "consent": True, "graduation_year": 2027, "availability": "internship",
    "skills": ["Python", "python", "FastAPI"],
    "projects": ["Library system, 2023 - 2027"], "experience": [], "education": ["B.Tech"],
}


def put(client, token="student", **changes):
    return client.put(URL, json={**BODY, **changes}, headers=auth(token))


def actions(db):
    return [(a.action, a.outcome) for a in db.query(AuditLog).order_by(AuditLog.id)]


def test_students_are_hidden_until_they_consent(client):
    body = client.get(URL, headers=auth("student")).json()
    assert body["visible"] is False and body["profile"] is None
    assert body["consent_history"] == []


def test_consent_saves_the_profile_with_timestamps_and_audit(client, db):
    r = put(client)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["visible"] is True
    assert body["profile"]["name"] == "Asha Verma"          # from the login, not the request
    assert body["profile"]["skills"] == ["python", "fastapi"]
    assert body["consent_history"][0]["granted_at"]
    assert body["consent_history"][0]["withdrawn_at"] is None
    assert actions(db) == [("consent.granted", "allowed"), ("profile.saved", "allowed")]


def test_saving_again_does_not_create_a_second_consent(client):
    put(client)
    assert len(put(client, availability="both").json()["consent_history"]) == 1


def test_new_policy_version_is_consented_again(client, monkeypatch):
    put(client)
    monkeypatch.setattr(visibility, "POLICY_VERSION", "next")
    history = put(client).json()["consent_history"]
    assert [c["policy_version"] for c in history] == ["next", "2026-12"]
    assert history[1]["withdrawn_at"]


def test_withdrawal_deletes_the_profile_and_keeps_history(client, db):
    put(client)
    body = client.delete(URL, headers=auth("student")).json()
    assert body["visible"] is False and body["profile"] is None
    assert body["consent_history"][0]["withdrawn_at"]
    assert db.get(CandidateProfile, 7) is None
    assert ("consent.withdrawn", "allowed") in actions(db)
    assert client.delete(URL, headers=auth("student")).status_code == 200   # safe to repeat
    assert actions(db).count(("consent.withdrawn", "allowed")) == 1


def test_students_only_touch_their_own_record(client):
    put(client)
    assert client.get(URL, headers=auth("other")).json()["profile"] is None
    client.delete(URL, headers=auth("other"))
    assert client.get(URL, headers=auth("student")).json()["visible"] is True


@pytest.mark.parametrize("changes", [
    {"consent": False},
    {"verified_skills": ["python"]},
    {"user_id": 8},
    {"availability": "whenever"},
    {"projects": ["mail me at asha@example.com"]},
    {"experience": ["call +91 98765 43210"]},
    {"projects": ["x" * 601]},
])
def test_invalid_or_unsafe_input_is_rejected(client, db, changes):
    assert put(client, **changes).status_code == 422
    assert db.query(CandidateProfile).count() == 0


@pytest.mark.parametrize("headers,status", [
    ({}, 401), (auth("expired"), 401), (auth("recruiter"), 403), (auth("admin"), 403),
])
def test_unauthorised_access_is_rejected_and_logged(client, db, headers, status):
    assert client.get(URL, headers=headers).status_code == status
    assert actions(db) == [("access.denied", "denied")]


def test_auth_service_down_fails_closed(client, monkeypatch):
    def down(*args, **kwargs):
        raise httpx.ConnectError("down")

    monkeypatch.setattr(httpx, "get", down)
    assert put(client).status_code == 503
