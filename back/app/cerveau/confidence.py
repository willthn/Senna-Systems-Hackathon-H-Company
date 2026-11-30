"""Confidence of the proposed procedure: the coded rule (no LLM) used as fallback and to grow it.

Claude scores the procedure once, in the proposal (writer.py). When Claude fails, and each time a
new driver answer arrives afterwards, the score comes from this transparent rule:

    confidence = 60 + 35 x (answered questions / questions), rounded     -> 60 (nothing known) to 95 (all)

so it never reports a number without a rule, and a score only ever goes up during a call.
"""

from .procedures import TRAM_BREAKDOWN_ID, procedure_index

CONFIDENCE_MIN_CODED = 60
CONFIDENCE_MAX_CODED = 95
ALTERNATIVE_FIXED = 10  # score of the other procedures when Claude did not score them
WHY_MAX = 140


def cap_text(text: str, limit: int = WHY_MAX) -> str:
    """One line, at most `limit` characters (cut at a word, '…' added)."""
    one = " ".join((text or "").split())
    if len(one) <= limit:
        return one
    cut = one[: limit - 1].rsplit(" ", 1)[0].rstrip(" ,;:-")
    return (cut or one[: limit - 1]) + "…"


def coded_confidence(answers: list[str | None]) -> tuple[int, str]:
    """(score, why) from how many of the questions are answered, and what the answers say."""
    total = len(answers) or 1
    known = [a for a in answers if a]
    score = CONFIDENCE_MIN_CODED + round((CONFIDENCE_MAX_CODED - CONFIDENCE_MIN_CODED) * len(known) / total)
    if known:
        why = f"{len(known)} of {total} facts confirmed: {', '.join(known)}"
    else:
        why = "Chosen from the SAEIV alarm only, nothing confirmed by the driver yet"
    return score, cap_text(why)


def coded_alternatives(exclude: str = TRAM_BREAKDOWN_ID) -> list[dict]:
    """The other procedures of procedures/*.md at the fixed low score."""
    return [
        {"procedure_id": pid, "title": info["title"], "confidence": ALTERNATIVE_FIXED}
        for pid, info in procedure_index().items()
        if pid != exclude
    ]
