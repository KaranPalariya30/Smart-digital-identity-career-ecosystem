"""Section splitting, privacy and access rules for /api/v1/extract."""
import time
from dataclasses import replace

import jwt
import pytest
from fastapi.testclient import TestClient

from app import auth as auth_module
from app.config import settings
from app.core.sections import split_sections
from app.main import app

SECRET = "shared-secret-that-is-at-least-32-characters"
URL = "/api/v1/extract"

RESUME = """Asha Verma
asha@example.com | +91 98765 43210 | github.com/asha

TECHNICAL SKILLS
Languages: Python, SQL

EXPERIENCE
Backend Intern, Acme (06.2025 - 08.2025)
\u2022 Built REST APIs with FastAPI

Projects:
- Library system using PostgreSQL https://github.com/asha/library

Education
B.Tech Computer Science, 2023 - 2027

Declaration
I declare the above is true.
"""


def headers(role="STUDENT"):
    claims = {"sub": "7", "role": role, "purpose": "access", "exp": int(time.time()) + 600}
    return {"Authorization": "Bearer " + jwt.encode(claims, SECRET, algorithm="HS256")}


@pytest.fixture()
def secured(monkeypatch):
    monkeypatch.setattr(auth_module, "settings", replace(settings, auth_enabled=True, jwt_secret=SECRET))
    with TestClient(app) as c:
        yield c


def pdf_bytes(lines):
    """A minimal one-page text PDF, so the upload path is tested for real."""
    body = "BT /F1 11 Tf 50 750 Td 14 TL " + " ".join(f"({x}) '" for x in lines) + " ET"
    objects = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        "/Resources << /Font << /F1 5 0 R >> >> >>",
        f"<< /Length {len(body)} >>\nstream\n{body}\nendstream",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    pdf, offsets = "%PDF-1.4\n", []
    for number, obj in enumerate(objects, 1):
        offsets.append(len(pdf))
        pdf += f"{number} 0 obj\n{obj}\nendobj\n"
    xref = len(pdf)
    pdf += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n"
    pdf += "".join(f"{o:010d} 00000 n \n" for o in offsets)
    pdf += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF"
    return pdf.encode()


def test_sections_are_split_and_dates_survive():
    out = split_sections(RESUME)
    assert out["experience"] == ["Backend Intern, Acme (06.2025 - 08.2025)", "Built REST APIs with FastAPI"]
    assert out["projects"] == ["Library system using PostgreSQL"]
    assert out["education"] == ["B.Tech Computer Science, 2023 - 2027"]


def test_response_has_no_contact_details_or_raw_text(secured):
    r = secured.post(URL, data={"resume_text": RESUME}, headers=headers())
    assert r.status_code == 200, r.text
    for private in ("asha@example.com", "98765", "github.com", "Asha Verma", "I declare"):
        assert private not in r.text
    assert {"python", "sql", "fastapi"} <= set(r.json()["skills"])
    assert r.json()["missing_sections"] == []


def test_pdf_upload(secured):
    data = pdf_bytes(["Projects", "Chat app using Python", "Education", "B.Tech 2023 - 2027"])
    r = secured.post(URL, files={"resume_file": ("cv.pdf", data, "application/pdf")}, headers=headers())
    assert r.status_code == 200, r.text
    assert r.json()["projects"] == ["Chat app using Python"]
    assert r.json()["missing_sections"] == ["experience"]


def test_bad_file_is_rejected(secured):
    r = secured.post(URL, files={"resume_file": ("cv.pdf", b"not a pdf")}, headers=headers())
    assert r.status_code == 400


def test_login_is_required(secured):
    assert secured.post(URL, data={"resume_text": RESUME}).status_code == 401


@pytest.mark.parametrize("role", ["RECRUITER", "ADMIN"])
def test_only_students_may_extract(secured, role):
    r = secured.post(URL, data={"resume_text": RESUME}, headers=headers(role))
    assert r.status_code == 403


def test_closed_when_auth_is_off():
    with TestClient(app) as c:
        assert c.post(URL, data={"resume_text": RESUME}).status_code == 503


@pytest.mark.parametrize("bullet", ["\u2022", "\uf0b7", "\x7f", "\ufffd"])
def test_wrapped_bullets_are_rejoined(bullet):
    out = split_sections(f"""Projects
Health App - Python, Flask
Aug 2025
{bullet} Cleaned and preprocessed patient data to prepare inputs, then integrated a
Random Forest classifier that reached good accuracy in predicting
risk.
{bullet} Built the API for a multi-
generational history
Chat App - Python
""")
    assert out["projects"] == [
        "Health App - Python, Flask",
        "Aug 2025",
        "Cleaned and preprocessed patient data to prepare inputs, then integrated a "
        "Random Forest classifier that reached good accuracy in predicting risk.",
        "Built the API for a multi-generational history",
        "Chat App - Python",
    ]


def test_wrapped_word_that_looks_like_a_heading_stays_in_its_section():
    out = split_sections("Experience\n- Mentored new joiners and shared my\nexperience.\n- Wrote tests")
    assert out["experience"] == ["Mentored new joiners and shared my experience.", "Wrote tests"]


def test_comma_at_a_line_break_is_kept():
    out = split_sections(
        "Projects\n- Implemented persistence with Spring Data JPA on PostgreSQL, modeling employees,\n"
        "departments, and payroll records.\nPayroll App,"
    )
    assert out["projects"] == [
        "Implemented persistence with Spring Data JPA on PostgreSQL, modeling employees, "
        "departments, and payroll records.",
        "Payroll App",
    ]
