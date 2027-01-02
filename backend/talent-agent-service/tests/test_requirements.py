from datetime import date

import httpx
import pytest

from app.agent.requirements import read_criteria, split_preferred
from tests.conftest import auth

URL = "/api/talent/agent/requirements"
TODAY = date(2027, 1, 2)
KNOWN = ("python", "fastapi", "sql", "docker", "aws", "java")


@pytest.fixture(autouse=True)
def fake_resume_service(monkeypatch):
    def post(url, json, headers, timeout):
        words = json["resume_text"].lower().replace(",", " ").split()
        return httpx.Response(200, request=httpx.Request("POST", url),
                              json={"detected_skills": sorted(s for s in KNOWN if s in words)})

    monkeypatch.setattr(httpx, "post", post)


@pytest.mark.parametrize("text,required,preferred", [
    ("Know Python and SQL. Preferably Docker", "Python and SQL", "Docker"),
    ("Need Python, Docker is a plus", "Python", "Docker"),
    ("Docker, AWS and Java are a plus", "", "Docker AWS Java"),
    ("Must know Python; AWS preferred", "Python", "AWS"),
    ("Requirements:\n- Python\nNice to have:\n- Docker", "Python", "Docker"),
    ("Python needed, Java is not required", "Python", ""),
])
def test_required_and_preferred_are_separated(text, required, preferred):
    got_required, got_preferred = split_preferred(text)
    for words, got in ((required, got_required), (preferred, got_preferred)):
        assert all(w in got for w in words.replace(" and ", " ").split())
    assert "Docker" not in got_required and "Java" not in got_required


def test_dotted_names_are_not_split():
    assert "Node.js" in split_preferred("Know Node.js and React.")[0]


@pytest.mark.parametrize("text,year", [
    ("final-year students", 2027), ("pre-final year students", 2028),
    ("2026 batch", 2026), ("final year, batch of 2028", 2028), ("any students", None),
])
def test_graduation_year(text, year):
    assert read_criteria(text, TODAY)["graduation_year"] == year


def test_final_year_after_june_means_next_year():
    assert read_criteria("final year", date(2027, 8, 1))["graduation_year"] == 2028


def test_other_criteria():
    c = read_criteria("Top 5 for a full-time role with internship experience, verified, "
                      "at least one relevant project", TODAY)
    assert (c["limit"], c["availability"], c["prefer_verified"], c["requires_project"]) == (5, "full_time", True, True)
    assert read_criteria("top 500 interns", TODAY)["limit"] == 50


def test_protected_attributes_are_refused_with_a_note():
    assert "never used" in " ".join(read_criteria("only female candidates", TODAY)["notes"])


def test_endpoint_returns_editable_criteria(client):
    r = client.post(URL, headers=auth("recruiter"), json={
        "text": "Top 10 final-year students for a Python internship. Know FastAPI and SQL. Preferably Docker."})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["required_skills"] == ["fastapi", "python", "sql"]
    assert body["preferred_skills"] == ["docker"]
    assert body["availability"] == "internship" and body["limit"] == 10


def test_resume_service_down_is_reported(client, monkeypatch):
    def down(*args, **kwargs):
        raise httpx.ConnectError("down")

    monkeypatch.setattr(httpx, "post", down)
    assert client.post(URL, json={"text": "Python"}, headers=auth("recruiter")).status_code == 503


@pytest.mark.parametrize("token,status", [("student", 403), ("admin", 403), ("nobody", 401)])
def test_only_recruiters(client, token, status):
    assert client.post(URL, json={"text": "Python"}, headers=auth(token)).status_code == status
