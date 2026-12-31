"""Split resume text into projects, experience and education.

Heuristic: a section starts at a line that is a known heading and runs until the
next known heading. Unusual headings or multi-column layouts can be misread, so
callers should let the student review the result before saving it.
"""
import re

MAX_LINES = 40
MAX_LINE_CHARS = 300

WANTED = {
    "projects": ("projects", "academic projects", "personal projects", "key projects",
                 "major projects", "minor projects", "technical projects"),
    "experience": ("experience", "work experience", "professional experience",
                   "internship", "internships", "internship experience",
                   "employment", "employment history", "industrial training"),
    "education": ("education", "academic background", "academic qualifications",
                  "educational qualifications", "academics"),
}

# Headings we do not return, listed so that they end the section before them.
OTHER = (
    "skills", "technical skills", "key skills", "core competencies", "summary",
    "professional summary", "profile", "objective", "career objective", "about me",
    "certifications", "certificates", "courses", "coursework", "achievements",
    "awards", "honors", "publications", "extracurricular activities",
    "co curricular activities", "positions of responsibility", "leadership",
    "volunteering", "languages", "interests", "hobbies", "personal details",
    "personal information", "contact", "contact details", "declaration", "references",
)

_HEADINGS = {alias: name for name, aliases in WANTED.items() for alias in aliases}
_HEADINGS.update({alias: None for alias in OTHER})

_EMAIL = re.compile(r"\S+@\S+\.\w+")
_URL = re.compile(r"(?:https?://|www\.)\S+|\b[\w-]+\.(?:com|in|io|dev|me|org|net|app)/\S*", re.I)
_PHONE = re.compile(r"\+?\(?\d[\d ()\-]{8,}\d")
_YEAR = re.compile(r"(?:19|20)\d\d")
_BULLET = re.compile(r"^[\s•●▪◦‣∙·*\-–—>]+")


def _heading(line: str):
    """Return (is_heading, section_name, text_after_the_colon)."""
    head, colon, rest = line.partition(":")
    key = " ".join(re.sub(r"[^a-z ]", " ", head.lower().replace("&", " ")).split())
    if key in _HEADINGS:
        return True, _HEADINGS[key], rest.strip()
    return False, None, ""


def _drop_phone(match: re.Match) -> str:
    text = match.group()
    is_date_range = len(_YEAR.findall(text)) >= 2
    return text if is_date_range or sum(c.isdigit() for c in text) < 10 else ""


def redact_contacts(line: str) -> str:
    """Remove email addresses, links and phone numbers."""
    line = _URL.sub("", _EMAIL.sub("", line))
    return _PHONE.sub(_drop_phone, line)


def _clean(line: str) -> str:
    line = _BULLET.sub("", redact_contacts(line))
    return " ".join(line.split()).strip(" |,;")[:MAX_LINE_CHARS]


def split_sections(text: str) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {name: [] for name in WANTED}
    current = None
    for raw in text.splitlines():
        line = raw.strip()
        is_heading, name, rest = _heading(line)
        if is_heading:
            current, line = name, rest
        if current is None:
            continue
        cleaned = _clean(line)
        if cleaned and len(out[current]) < MAX_LINES:
            out[current].append(cleaned)
    return out
