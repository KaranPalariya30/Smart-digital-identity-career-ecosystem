"""Answer questions about a saved ranking.

Code writes every answer from the stored scores. The optional LLM only picks a
question type when the rules cannot, and rewords the finished answer. It is
given "Candidate N" labels, never names or resume text.
"""
import re

from app.agent import llm
from app.services import named_in

_INTENTS = (  # first match wins
    ("compare", r"\bcompare\b|\bdifference between\b|\bvs\b"),
    ("missing", r"\bmissing\b|\black(?:s|ing)?\b|\bgaps?\b|\bweak"),
    ("projects", r"\b(?:stronger|more|better|most|find)\b.*\bprojects?\b"),
    ("why", r"\bwhy\b|\bexplain\b|\brank(?:ed)?\b|\bscore"),
    ("verified", r"verif|blockchain|credential"),
)
_NUMBERS = {"two": 2, "three": 3, "four": 4, "five": 5}
_ORDINALS = ["first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth", "ninth", "tenth"]
HELP = ("I can answer: why a candidate is ranked where they are, compare the top few, "
        "what skills someone is missing, who has verified credentials, and who shows "
        "particular skills in projects.")


def classify(question: str) -> str:
    low = question.lower()
    return next((name for name, pattern in _INTENTS if re.search(pattern, low)), "unknown")


def mentioned(question: str, results: list[dict], candidate_id: int | None) -> list[int]:
    """Positions (0-based) of the candidates the question refers to."""
    low = question.lower()
    names = [r["name"].lower() for r in results]
    found = [i for i, n in enumerate(names) if named_in(n, [low])]
    if not found:
        firsts = [n.split()[0] for n in names]
        found = [i for i, n in enumerate(firsts) if firsts.count(n) == 1 and named_in(n, [low])]
    if found:
        return found
    numbers = [int(n) for n in re.findall(r"(?:#|\brank |\bnumber |\bcandidate )(\d+)", low)]
    numbers += [i + 1 for i, word in enumerate(_ORDINALS) if re.search(rf"\b{word}\b", low)]
    if numbers:
        return [n - 1 for n in dict.fromkeys(numbers) if 0 < n <= len(results)]
    return [i for i, r in enumerate(results) if r["candidate_id"] == candidate_id]


def _label(position: int) -> str:
    return f"Candidate {position + 1}"


def _list(items: list[str]) -> str:
    return ", ".join(items) if items else "none"


def _explain(i: int, r: dict) -> str:
    points = "; ".join(
        f"{s['signal']} {s['points']:g}/{s['weight']:g}" + (f" ({s['note']})" if s["note"] else "")
        for s in r["breakdown"])
    return f"{_label(i)} is ranked {i + 1} with {r['score']:g}. {r['summary']} Points: {points}."


def _build(intent, question, picked, results, criteria, profiles, detect) -> tuple[str, list[int]]:
    """Return (answer using labels, positions it is about)."""
    if intent == "why":
        shown = picked or [0]
        return "\n".join(_explain(i, results[i]) for i in shown), shown

    if intent == "compare":
        top = re.search(r"\btop (\d+|two|three|four|five)\b", question.lower())
        count = _NUMBERS.get(top.group(1)) or int(top.group(1)) if top else 3
        shown = picked if len(picked) > 1 else list(range(min(max(count, 2), 5, len(results))))
        return "\n".join(_explain(i, results[i]) for i in shown), shown

    if intent == "missing":
        shown = picked or [0]
        lines = []
        for i in shown:
            by_signal = {s["signal"]: s for s in results[i]["breakdown"]}
            line = f"{_label(i)} is missing these required skills: {_list(by_signal['required']['missing'])}."
            if "preferred" in by_signal:
                line += f" Preferred skills missing: {_list(by_signal['preferred']['missing'])}."
            lines.append(line)
        return "\n".join(lines), shown

    if intent == "verified":
        shown = [i for i, r in enumerate(results) if r["verified_skills"]]
        lines = []
        for i in shown:
            checked = next(s for s in results[i]["breakdown"] if s["signal"] == "verified")
            lines.append(f"{_label(i)}: verified required skills: {_list(checked['matched'])}.")
        if any(r["credential_check"] == "unavailable" for r in results):
            lines.append("Some credentials could not be checked when this search ran.")
        return "\n".join(lines) or "No candidate in these results has a verified skill.", shown

    if intent == "projects":
        skills = detect(question) or criteria["required_skills"]
        hits = {i: [s for s in skills if named_in(s, profiles[r["candidate_id"]].projects)]
                for i, r in enumerate(results)}
        shown = sorted((i for i in hits if hits[i]), key=lambda i: (-len(hits[i]), i))
        lines = [f"{_label(i)}: projects mention {len(hits[i])} of {len(skills)} ({_list(hits[i])})." for i in shown]
        none = f"No project in these results mentions {_list(skills)}."
        return "\n".join(lines) or none, shown

    return HELP, []


def answer(question: str, candidate_id: int | None, search: dict, profiles: dict, detect) -> dict:
    results = search["results"]
    if not results:
        return {"intent": "unknown", "answer": "This search has no candidates to discuss.", "candidate_ids": []}

    picked = mentioned(question, results, candidate_id)
    labelled = question
    for i, r in enumerate(results):  # names never reach the LLM
        for name in [r["name"], *r["name"].split()]:
            labelled = re.sub(rf"\b{re.escape(name)}\b", _label(i), labelled, flags=re.IGNORECASE)

    intent = classify(question)
    if intent == "unknown":
        guess = llm.generate(
            "Classify the recruiter's question. Reply with one word from: "
            f"why, compare, missing, verified, projects, unknown.\nQuestion: {labelled}")
        if guess and guess.lower().strip(" .") in {name for name, _ in _INTENTS}:
            intent = guess.lower().strip(" .")

    text, shown = _build(intent, question, picked, results, search["criteria"], profiles, detect)
    narrative = None
    if shown:
        narrative = llm.generate(
            "Rewrite these facts for a recruiter in at most four sentences. Keep every "
            "candidate label and number exact. Add nothing and give no hiring advice.\n\n" + text)
        # Reject wording that brings in numbers the facts do not contain.
        if narrative and not set(re.findall(r"\d+(?:\.\d+)?", narrative)) <= set(re.findall(r"\d+(?:\.\d+)?", text)):
            narrative = None

    def named(value: str | None) -> str | None:
        if value is None:
            return None
        return re.sub(r"Candidate (\d+)", lambda m: (
            f"#{m[1]} {results[int(m[1]) - 1]['name']}" if 0 < int(m[1]) <= len(results) else m[0]), value)

    return {"intent": intent, "answer": named(text), "narrative": named(narrative),
            "candidate_ids": [results[i]["candidate_id"] for i in shown]}
