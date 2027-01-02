"""Turn a recruiter's sentence or job description into search criteria.

Rules only, so it works without an LLM and gives the same answer every time.
"""
import re
from datetime import date

# "preferably Docker": what follows the word is preferred.
_LEADING = re.compile(r"\b(?:preferably|prefer(?:red)?\s*:|prefer|ideally|bonus(?: points)?(?: for| if)?\s*:?|"
                      r"nice to have\s*:|good to have\s*:|optionally)\b", re.I)
# "Docker is a plus": what comes before the words is preferred.
_TRAILING = re.compile(r"\b(?:(?:is|are|would be|will be)\s+(?:a\s+)?(?:big\s+|strong\s+)?"
                       r"(?:plus|bonus|preferred|nice to have|optional|advantage)\b|"
                       r"(?:preferred|nice to have|a plus)\s*$)", re.I)
_REQUIRED_WORD = re.compile(r"\b(?:know|knows|need|needs|must|require[sd]?|with|should|looking for)\b", re.I)
_NOT_NEEDED = re.compile(r"\b(?:not (?:required|needed|necessary)|no need (?:for|to know))\b", re.I)
_PREFERRED_HEADING = re.compile(r"^(?:preferred|nice to have|good to have|bonus)[\w ]{0,30}:?$", re.I)
_REQUIRED_HEADING = re.compile(r"^(?:required|requirements|must have|minimum)[\w ]{0,30}:?$", re.I)
_PROTECTED = re.compile(r"\b(?:male|female|men|women|boys?|girls?|gender|age[d]?|years? old|religion|"
                        r"hindu|muslim|christian|sikh|caste|married|unmarried|nationality)\b", re.I)


def split_preferred(text: str) -> tuple[str, str]:
    """Split into (required text, preferred text)."""
    required, preferred = [], []
    under_preferred = False
    # A full stop ends a sentence only before a space, so "Node.js" stays whole.
    for sentence in re.split(r"[\n;!?]+|\.(?=\s|$)", text):
        sentence = sentence.strip(" -•*\t")
        if not sentence:
            continue
        if _PREFERRED_HEADING.match(sentence):
            under_preferred = True
        elif _REQUIRED_HEADING.match(sentence):
            under_preferred = False
        elif _NOT_NEEDED.search(sentence):
            head, comma, _ = sentence[:_NOT_NEEDED.search(sentence).start()].rpartition(",")
            required.append(head)
        elif under_preferred:
            preferred.append(sentence)
        elif leading := _LEADING.search(sentence):
            required.append(sentence[:leading.start()])
            preferred.append(sentence[leading.end():])
        elif trailing := _TRAILING.search(sentence):
            before = sentence[:trailing.start()]
            head, _, last = before.rpartition(",")
            if head and _REQUIRED_WORD.search(head):
                required.append(head)
                preferred.append(last)
            else:
                preferred.append(before)
            required.append(sentence[trailing.end():])
        else:
            required.append(sentence)
    # One sentence per line keeps list context for the skill matcher.
    return "\n".join(filter(None, required)), "\n".join(filter(None, preferred))


def read_criteria(text: str, today: date) -> dict:
    """Everything except skills."""
    low = text.lower()
    notes: list[str] = []

    year = None
    # A batch stated outright wins over "final year".
    stated = re.search(r"\b(?:batch of|class of|graduating(?: in)?|passing out in)\s*(20\d\d)\b|\b(20\d\d)\s*(?:batch|graduates?|passouts?)\b", low)
    if stated:
        year = int(stated.group(1) or stated.group(2))
    elif re.search(r"\b(?:pre[- ]?final|final)[- ]year\b", low):
        final = today.year if today.month <= 6 else today.year + 1
        year = final + 1 if re.search(r"\bpre[- ]?final", low) else final
        notes.append(f"Read the year of study as graduating in {year}, assuming courses end mid-year.")

    role_text = re.sub(r"\b(?:internship|intern) experience\b", "", low)
    availability = None
    if re.search(r"\bfull[- ]?time\b", role_text):
        availability = "full_time"
    elif re.search(r"\bintern(?:ship|s)?\b", role_text):
        availability = "internship"

    top = re.search(r"\b(?:top|best|shortlist)\s+(\d{1,3})\b", low)
    limit = min(max(int(top.group(1)), 1), 50) if top else 10

    if _PROTECTED.search(low):
        notes.append("Personal attributes such as gender, age or religion are never used to search or rank.")
    if re.search(r"\b\d+\+?\s*(?:years?|yrs)\b(?!\s*old)", low):
        notes.append("Years of experience are not checked: profiles do not record them.")

    return {
        "graduation_year": year,
        "availability": availability,
        "requires_project": bool(re.search(r"\b(?:one|1|a|relevant)\s+(?:\w+\s+)?project\b", low)),
        "prefer_verified": "verified" in low,
        "limit": limit,
        "notes": notes,
    }
