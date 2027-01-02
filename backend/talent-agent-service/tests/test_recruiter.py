import httpx
import jwt
import pytest

from app.clients import blockchain
from app.database import AuditLog, ShortlistEntry
from app.routers import visibility
from app import services
from tests.conftest import auth

BASE = "/api/talent/recruiter"
GRANT_SECRET = "grant-secret-for-tests-at-least-32-characters"


def consent(client, token="student", **changes):
    body = {"consent": True, "graduation_year": 2027, "availability": "internship",
            "skills": ["python", "fastapi", "java"],
            "projects": ["Library API in FastAPI and JavaScript"], "experience": [],
            "education": ["B.Tech"], **changes}
    assert client.put("/api/talent/visibility", json=body, headers=auth(token)).status_code == 200


def get(client, path, token="recruiter", **params):
    return client.get(BASE + path, params=params, headers=auth(token))


@pytest.fixture()
def chain(monkeypatch):
    """Stand in for the blockchain service; records the grants it was shown."""
    state = {"grants": [], "status": 200, "verified": ["Python"]}
    me = httpx.get

    def fake(url, headers, timeout):
        if "/internal/" not in url:
            return me(url, headers=headers, timeout=timeout)
        token = headers["Authorization"].removeprefix("Bearer ")
        state["grants"].append(jwt.decode(token, GRANT_SECRET, algorithms=["HS256"]))
        return httpx.Response(state["status"], request=httpx.Request("GET", url), json={
            "user_id": "7", "verified_skills": state["verified"], "credentials": [{
                "credential_id": "c1", "certificate_name": "Cert", "certificate_type": None,
                "issued_at": "2026-12-01T00:00:00", "status": "VERIFIED", "issuer": "0xabc",
                "skills": state["verified"]}]})

    monkeypatch.setattr(httpx, "get", fake)
    monkeypatch.setattr(blockchain, "CREDENTIAL_GRANT_SECRET", GRANT_SECRET)
    return state


def test_only_consenting_students_appear(client):
    assert get(client, "/candidates").json() == {"total": 0, "candidates": []}
    consent(client)
    body = get(client, "/candidates").json()
    assert [c["candidate_id"] for c in body["candidates"]] == [7]
    client.delete("/api/talent/visibility", headers=auth("student"))
    assert get(client, "/candidates").json()["total"] == 0
    assert get(client, "/candidates/7").status_code == 404


def test_consent_under_an_old_policy_hides_the_profile(client, monkeypatch):
    consent(client)
    monkeypatch.setattr(services, "POLICY_VERSION", "next")
    assert get(client, "/candidates").json()["total"] == 0


@pytest.mark.parametrize("params,expected", [
    ({"skills": "Python,fastapi"}, [7]),
    ({"skills": "python,rust"}, []),
    ({"graduation_year": 2027}, [7]),
    ({"graduation_year": 2026}, [8]),
    ({"availability": "internship"}, [7]),
    ({"availability": "full_time"}, [8]),
    ({"keyword": "library"}, [7]),
    ({"has_experience": True}, [8]),
])
def test_filters(client, params, expected):
    consent(client)
    consent(client, "other", graduation_year=2026, availability="full_time",
            skills=["go"], projects=[], experience=["Intern"])
    ids = [c["candidate_id"] for c in get(client, "/candidates", **params).json()["candidates"]]
    assert ids == expected


def test_not_looking_is_left_out_unless_asked_for(client):
    consent(client, availability="not_looking")
    assert get(client, "/candidates").json()["total"] == 0
    assert get(client, "/candidates", availability="not_looking").json()["total"] == 1


def test_profile_separates_verified_mentioned_and_claimed_skills(client, chain):
    consent(client)
    body = get(client, "/candidates/7").json()
    assert body["verified_skills"] == ["python"]
    assert body["mentioned_in_work"] == ["fastapi"]
    assert body["self_reported_only"] == ["java"]          # not matched inside "JavaScript"
    assert body["credential_check"] == "ok"
    grant = chain["grants"][0]
    assert (grant["sub"], grant["actor"], grant["exp"] - grant["iat"]) == ("7", "3", 60)
    assert "email" not in body


def test_chain_failure_never_counts_as_verified(client, chain):
    consent(client)
    chain["status"] = 503
    body = get(client, "/candidates/7").json()
    assert body["credential_check"] == "unavailable"
    assert body["verified_skills"] == [] and body["credentials"] == []


def test_no_grant_is_signed_without_consent(client, chain):
    assert get(client, "/candidates/7").status_code == 404
    assert chain["grants"] == []


def test_views_and_denials_are_audited(client, chain, db):
    consent(client)
    get(client, "/candidates")
    get(client, "/candidates/7")
    get(client, "/candidates/999")
    log = [(a.action, a.candidate_id, a.outcome) for a in db.query(AuditLog).filter_by(actor_id=3)]
    assert ("candidate.listed", 7, "allowed") in log
    assert ("candidate.viewed", 7, "allowed") in log
    assert ("candidate.viewed", 999, "denied") in log
    activity = get(client, "/activity").json()
    assert activity[0]["outcome"] == "denied"


def test_shortlist_and_removal_on_withdrawal(client, db):
    consent(client)
    url = BASE + "/shortlist/7"
    assert client.put(url, json={"note": "Call"}, headers=auth("recruiter")).status_code == 204
    assert client.put(url, json={"note": "Call Monday"}, headers=auth("recruiter")).status_code == 204
    assert [(i["candidate_id"], i["note"]) for i in get(client, "/shortlist").json()] == [(7, "Call Monday")]
    assert get(client, "/candidates").json()["candidates"][0]["shortlisted"] is True
    client.delete("/api/talent/visibility", headers=auth("student"))
    assert get(client, "/shortlist").json() == []
    assert db.query(ShortlistEntry).count() == 0
    assert client.put(url, json={}, headers=auth("recruiter")).status_code == 404


def test_organization_profile(client):
    url = BASE + "/organization"
    assert get(client, "/organization").json() is None
    body = {"organization": "Acme", "website": "https://acme.example"}
    assert client.put(url, json=body, headers=auth("recruiter")).status_code == 200
    assert get(client, "/organization").json()["organization"] == "Acme"
    bad = {"organization": "Acme", "website": "javascript:alert(1)"}
    assert client.put(url, json=bad, headers=auth("recruiter")).status_code == 422


@pytest.mark.parametrize("token", ["student", "admin"])
@pytest.mark.parametrize("method,path", [
    ("get", "/candidates"), ("get", "/candidates/7"), ("get", "/shortlist"),
    ("put", "/shortlist/7"), ("delete", "/shortlist/7"), ("get", "/activity"),
    ("get", "/organization"),
])
def test_only_recruiters_may_call_recruiter_routes(client, token, method, path):
    kwargs = {"json": {}} if method == "put" else {}
    assert getattr(client, method)(BASE + path, headers=auth(token), **kwargs).status_code == 403
