from types import SimpleNamespace

import pytest

from app.agent import orchestrator
from app.agent.scoring import is_eligible, score
from app.config import SCORE_WEIGHTS
from app.database import AgentSearch
from app.schemas import CredentialReport, SearchCriteria
from tests.conftest import auth

URL = "/api/talent/agent/search"
CRITERIA = {"required_skills": ["python", "rest api"], "preferred_skills": ["docker"]}


def profile(**changes):
    return SimpleNamespace(**{"graduation_year": 2027, "availability": "internship",
                              "skills": ["python", "rest api", "docker"],
                              "projects": ["REST APIs in Python"], "experience": ["Python intern, REST APIs"],
                              **changes})


def rate(p, verified=frozenset({"python", "rest api"}), **changes):
    return score(p, None if verified is None else set(verified),
                 SearchCriteria(**{**CRITERIA, **changes}), SCORE_WEIGHTS)


def test_full_match_scores_100():
    assert rate(profile())["score"] == 100


def test_points_follow_the_weights_and_gaps_are_named():
    result = rate(profile(skills=["python"], projects=["Python script"], experience=[]), verified=set())
    points = {s["signal"]: s["points"] for s in result["breakdown"]}
    assert points == {"required": 17.5, "projects": 10, "experience": 0, "verified": 0, "preferred": 0}
    assert result["breakdown"][2]["note"] == "not provided"
    assert "Missing: rest api" in result["summary"]


def test_a_skill_shown_in_work_is_not_reported_missing():
    result = rate(profile(skills=["python"]), verified=set())
    assert result["breakdown"][0]["missing"] == []


def test_no_preferred_skills_costs_nothing():
    assert rate(profile(), preferred_skills=[])["score"] == 100


def test_unchecked_credentials_are_labelled():
    result = rate(profile(), verified=None)
    assert result["score"] == 85 and result["breakdown"][3]["note"] == "credentials could not be checked"


@pytest.mark.parametrize("changes,criteria,eligible", [
    ({}, {"graduation_year": 2027}, True),
    ({}, {"graduation_year": 2026}, False),
    ({"availability": "both"}, {"availability": "full_time"}, True),
    ({}, {"availability": "full_time"}, False),
    ({"availability": "not_looking"}, {}, False),
    ({"projects": []}, {"requires_project": True}, False),
])
def test_eligibility(changes, criteria, eligible):
    assert is_eligible(profile(**changes), SearchCriteria(**CRITERIA, **criteria)) is eligible


def consent(client, token, skills, **changes):
    body = {"consent": True, "graduation_year": 2027, "availability": "internship",
            "skills": skills, **changes}
    assert client.put("/api/talent/visibility", json=body, headers=auth(token)).status_code == 200


@pytest.fixture()
def credentials(monkeypatch):
    """candidate id -> verified skills; None means the chain is down."""
    state = {7: [], 8: ["Python"]}

    def read(candidate_id, recruiter_id):
        skills = state[candidate_id]
        return None if skills is None else CredentialReport(verified_skills=skills, credentials=[])

    monkeypatch.setattr(orchestrator, "read_credentials", read)
    return state


def run(client, **changes):
    return client.post(URL, json={**CRITERIA, **changes}, headers=auth("recruiter"))


def test_ranking_is_ordered_repeatable_and_saved(client, credentials):
    consent(client, "student", ["python"])
    consent(client, "other", ["python"])
    first, second = run(client).json(), run(client).json()
    assert [r["candidate_id"] for r in first["results"]] == [8, 7]
    assert first["results"] == second["results"]
    saved = client.get(f"/api/talent/agent/searches/{first['search_id']}", headers=auth("recruiter")).json()
    assert saved["results"] == first["results"]


def test_limit_and_outage_warning(client, credentials):
    consent(client, "student", ["python"])
    consent(client, "other", ["python"])
    credentials[7] = None
    body = run(client, limit=1).json()
    assert body["eligible"] == 2 and len(body["results"]) == 1
    assert "could not be checked" in body["warnings"][0]


def test_withdrawal_removes_saved_results(client, credentials, db):
    consent(client, "student", ["python"])
    search_id = run(client).json()["search_id"]
    client.delete("/api/talent/visibility", headers=auth("student"))
    assert db.get(AgentSearch, search_id).results == []
    assert run(client).json()["results"] == []


@pytest.mark.parametrize("changes", [{"required_skills": []}, {"verified_skills": ["x"]}, {"limit": 500}])
def test_bad_criteria(client, credentials, changes):
    assert run(client, **changes).status_code == 422


def test_access(client, credentials):
    assert client.post(URL, json=CRITERIA, headers=auth("student")).status_code == 403
    assert client.get("/api/talent/agent/searches/999", headers=auth("recruiter")).status_code == 404
