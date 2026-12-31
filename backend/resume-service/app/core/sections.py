"""Split resume text into projects, experience and education.

Heuristic: a section starts at a line that is a known heading and runs until the
next known heading. Unusual headings or multi-column layouts can be misread, so
callers should let the student review the result before saving it.
"""
import re
import unicodedata

MAX_LINES = 40
MAX_LINE_CHARS = 600
WRAPPED_LINE_CHARS = 60  # a bullet line this long was probably wrapped by the PDF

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
_BULLETS = "•●▪◦‣∙·*-–—>\ufffd"


def _is_bullet_char(ch: str) -> bool:
    # PDF bullet glyphs often arrive as private-use, control or symbol characters.
    return ch in _BULLETS or unicodedata.category(ch) in ("Co", "Cc", "Cf", "So")


def _strip_bullet(line: str) -> tuple[bool, str]:
    start = 0
    while start < len(line) and (line[start].isspace() or _is_bullet_char(line[start])):
        start += 1
    return any(not c.isspace() for c in line[:start]), line[start:]


def _heading(line: str):
    """Return (is_heading, section_name, text_after_the_colon)."""
    head, colon, rest = line.partition(":")
    if not colon and line.endswith("."):  # the last word of a wrapped sentence
        return False, None, ""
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
    return " ".join(redact_contacts(line).split()).strip(" |")[:MAX_LINE_CHARS]


def _join(first: str, second: str) -> str:
    gap = "" if first.endswith("-") else " "
    return (first + gap + second)[:MAX_LINE_CHARS]


def split_sections(text: str) -> dict[str, list[str]]:
    """Return one entry per title, date or bullet point, with wrapped bullets rejoined."""
    out: dict[str, list[str]] = {name: [] for name in WANTED}
    current = None
    bullet_length = None  # length of the latest line of an open bullet point
    bullet_pending = False  # a bullet glyph extracted on a line of its own
    for raw in text.splitlines():
        line = raw.strip()
        is_bullet, body = _strip_bullet(line)
        is_heading, name, rest = _heading(body)
        if is_heading:
            current, body, is_bullet = name, rest, False
            bullet_length, bullet_pending = None, False
        if current is None:
            continue
        cleaned = _clean(body)
        if not cleaned:
            bullet_pending = bullet_pending or is_bullet
            continue
        is_bullet, bullet_pending = is_bullet or bullet_pending, False
        entries = out[current]
        continues = (
            not is_bullet
            and bullet_length is not None
            and not entries[-1].endswith((".", "!", "?"))
            and (cleaned[0].islower() or bullet_length >= WRAPPED_LINE_CHARS)
        )
        if continues:
            entries[-1] = _join(entries[-1], cleaned)
            bullet_length = len(line)
        elif len(entries) < MAX_LINES:
            entries.append(cleaned)
            bullet_length = len(line) if is_bullet else None
        else:
            bullet_length = None
    # Trim separators only now: a comma at a line break belongs to the sentence.
    return {name: [e.strip(" ,;") for e in entries] for name, entries in out.items()}
