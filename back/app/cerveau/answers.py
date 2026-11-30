"""Answers to the driver questions, found by coded rules in what the driver says (no LLM).

The driver's turns are scripted (audio/1022/script.json) and their text is in the call, so the
rules are deterministic. A question is matched by a keyword of its text (so the list in
procedures/tram_breakdown.md can be re-ordered); each question is answered at most once, the
first answer found wins.
"""

import re

# question keyword -> topic. Questions without a known keyword are never answered.
TOPICS = {
    "where": "location",
    "passengers": "passengers",
    "injur": "injuries",
    "doors": "doors",
    "reset": "reset",
}

_PLACE = r"([A-ZÀ-Ý][\wÀ-ÿ'-]*(?: [A-ZÀ-Ý][\wÀ-ÿ'-]*)*)"
_NUMBER_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}


def _count(raw: str) -> int | None:
    raw = raw.lower()
    return int(raw) if raw.isdigit() else _NUMBER_WORDS.get(raw)


def _location(text: str) -> str | None:
    match = re.search(rf"\bbetween {_PLACE} and {_PLACE}", text)
    return f"Between {match[1]} and {match[2]}" if match else None


def _passengers(text: str) -> str | None:
    match = re.search(r"\b(\d{1,4}) (?:passengers|people|persons)\b", text, re.I)
    return f"{match[1]} passengers" if match else None


def _injuries(text: str) -> str | None:
    low = text.lower()
    if re.search(r"\bno (?:one|body)? ?(?:is |was |are )?(?:injur|hurt)|\bnobody (?:is |was )?(?:injured|hurt)|\bno injur", low):
        return "No injuries"
    match = re.search(r"\b(\d+|one|two|three|four|five|six|seven|eight|nine|ten) (?:passengers? |people |persons? )?(?:is |are |was |were )?(?:injured|hurt)\b", low)
    if match and (n := _count(match[1])):
        return f"{n} injured"
    if re.search(r"\b(?:someone|a passenger|passengers?) (?:is |are |was |were )?(?:injured|hurt)\b", low):
        return "Injuries reported"
    return None


def _doors(text: str) -> str | None:
    low = text.lower()
    if re.search(r"\bdoors? (?:are |is |were |have been |remain |remained )?(?:still )?(?:closed|shut)\b|\bclosed doors\b", low):
        return "Doors closed"
    if re.search(r"\bdoors? (?:are |is |were |have been )?(?:still )?open(?:ed)?\b|\bopen doors\b", low):
        return "Doors open"
    return None


def _reset(text: str) -> str | None:
    low = text.lower()
    if re.search(r"\b(?:no|not|haven't|have not|didn't|did not|never)\b[^.!?]{0,20}\b(?:tried|attempt\w*|did)\b[^.!?]{0,12}\breset\b", low):
        return "No reset attempted"
    if re.search(r"\b(?:tried|attempted|did|made|done) (?:a |the )?(?:reset|restart)\b|\breset (?:was )?(?:tried|attempted)\b", low):
        if re.search(r"won't|will not|wont|doesn't|does not|didn't|did not|failed|no luck|not working|nothing", low):
            return "Reset failed"
        return "Reset attempted"
    return None


_RULES = {
    "location": _location,
    "passengers": _passengers,
    "injuries": _injuries,
    "doors": _doors,
    "reset": _reset,
}


def detect(text: str) -> dict[str, str]:
    """topic -> short answer, for every topic the driver's text answers."""
    found = {}
    for topic, rule in _RULES.items():
        answer = rule(text or "")
        if answer:
            found[topic] = answer
    return found


def topic_of(question: str) -> str | None:
    low = question.lower()
    return next((topic for keyword, topic in TOPICS.items() if keyword in low), None)


def for_questions(questions: list[str], found: dict[str, str]) -> list[str | None]:
    """One entry per question, same order: its answer or None."""
    return [found.get(topic_of(q) or "") for q in questions]
