"""Grant rules and live status for the candidate credential read."""
import time

import jwt
import pytest

from app.config import get_settings
from app.main import app
from app.routers.internal import optional_blockchain_client
from tests.conftest import SECRET, bearer, make_token

GRANT_SECRET = "grant-secret-for-tests-at-least-32-characters"
BASE = "/api/blockchain/credentials"


def url(user_id="7"):
    return f"/api/blockchain/internal/candidates/{user_id}/credentials"


def grant(sub="7", secret=GRANT_SECRET, lifetime=60, age=0, **extra):
    issued = int(time.time()) - age
    claims = {"purpose": "credential_read", "sub": sub, "actor": "42",
              "iat": issued, "exp": issued + lifetime, **extra}
    return bearer(jwt.encode(claims, secret, algorithm="HS256"))


@pytest.fixture(autouse=True)
def configured(monkeypatch, chain):
    monkeypatch.setattr(get_settings(), "credential_grant_secret", GRANT_SECRET)
    app.dependency_overrides[optional_blockchain_client] = lambda: chain


def issue(client, user_id="7", skills="python", name="Cert"):
    r = client.post(
        f"{BASE}?user_id={user_id}&certificate_name={name}&skills={skills}",
        files={"file": ("c.pdf", name.encode())}, headers=bearer("test-service-token"),
    )
    assert r.status_code == 201, r.text
    return r.json()["credential_id"]


def test_returns_only_that_candidates_verified_credentials(client):
    mine = issue(client, "7", "python,sql")
    issue(client, "8", "rust", "Other")
    r = client.get(url(), headers=grant())
    assert r.status_code == 200, r.text
    body = r.json()
    assert [c["credential_id"] for c in body["credentials"]] == [mine]
    assert body["credentials"][0]["status"] == "VERIFIED"
    assert body["verified_skills"] == ["python", "sql"]
    for private in ("document_hash", "file_path", "blockchain_tx_hash"):
        assert private not in body["credentials"][0]


def test_revoked_credential_supplies_no_skills(client):
    cid = issue(client)
    client.post(f"{BASE}/{cid}/revoke", headers=bearer("test-service-token"))
    body = client.get(url(), headers=grant()).json()
    assert body["credentials"][0]["status"] == "REVOKED"
    assert body["verified_skills"] == []


def test_record_missing_from_chain_is_not_verified(client, chain):
    issue(client)
    chain.ledger.clear()   # what a restarted local chain looks like
    body = client.get(url(), headers=grant()).json()
    assert body["credentials"][0]["status"] == "NOT_FOUND"
    assert body["verified_skills"] == []


def test_chain_failure_is_unverifiable(client, chain, monkeypatch):
    issue(client)

    def down(_):
        raise ConnectionError("chain down")

    monkeypatch.setattr(chain, "get_credential", down)
    body = client.get(url(), headers=grant()).json()
    assert body["credentials"][0]["status"] == "UNVERIFIABLE"
    assert body["verified_skills"] == []


def test_no_client_is_unverifiable(client):
    issue(client)
    app.dependency_overrides[optional_blockchain_client] = lambda: None
    assert client.get(url(), headers=grant()).json()["credentials"][0]["status"] == "UNVERIFIABLE"


def test_grant_for_another_candidate_is_refused_and_logged(client, caplog):
    assert client.get(url("8"), headers=grant(sub="7")).status_code == 403
    assert "credential read rejected" in caplog.text


@pytest.mark.parametrize("headers", [
    {},
    bearer("test-service-token"),
    bearer(make_token(role="ADMIN")),
    grant(secret=SECRET),
    grant(age=120),
    grant(lifetime=3600),
    grant(purpose="access"),
    grant(actor=""),
])
def test_other_tokens_are_refused(client, headers):
    assert client.get(url(), headers=headers).status_code == 401


def test_grant_cannot_issue_or_revoke(client):
    cid = issue(client)
    assert client.post(f"{BASE}/{cid}/revoke", headers=grant()).status_code == 401
    r = client.post(f"{BASE}?user_id=7&certificate_name=x", files={"file": ("x", b"x")}, headers=grant())
    assert r.status_code == 401


@pytest.mark.parametrize("secret", ["", "short", SECRET])
def test_disabled_without_its_own_strong_secret(client, monkeypatch, secret):
    monkeypatch.setattr(get_settings(), "credential_grant_secret", secret)
    assert client.get(url(), headers=grant()).status_code == 503
