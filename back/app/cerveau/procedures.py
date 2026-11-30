"""Procedures: parse procedures/*.md, load the hand-written fallback (secours.json)."""

import json
import logging
import re
from functools import lru_cache
from pathlib import Path

from .. import config
from ..contract import Procedure

logger = logging.getLogger(__name__)

PROCEDURES_DIR = config.REPO_ROOT / "procedures"
SECOURS_PATH = Path(__file__).with_name("secours.json")

TRAM_BREAKDOWN_ID = "proc_tram_breakdown"


@lru_cache(maxsize=1)
def load_secours() -> dict:
    """The hand-written fallback: {"procedure": {...}, "actions": [...]}."""
    return json.loads(SECOURS_PATH.read_text(encoding="utf-8"))


def _section(text: str, heading: str) -> str:
    match = re.search(rf"^## {re.escape(heading)}\s*$(.*?)(?=^## |\Z)", text, re.S | re.M)
    return match.group(1) if match else ""


def parse_procedure_md(text: str) -> dict:
    """{procedure_id, title, questions, steps} from one procedures/*.md file.

    Raises ValueError when the file does not have the expected shape.
    """
    title = re.search(r"^# (.+)$", text, re.M)
    pid = re.search(r"`procedure_id:\s*([a-z0-9_]+)`", text)
    questions = re.findall(r"^\d+\.\s+(.+?)\s*$", _section(text, "Questions to ask the driver"), re.M)
    steps = re.findall(r"^\d+\.\s+\*\*(.+?)\*\*", _section(text, "Steps"), re.M)
    if not (title and pid and questions and steps):
        raise ValueError("procedure markdown has no title / id / questions / steps")
    return {
        "procedure_id": pid.group(1),
        "title": title.group(1).strip(),
        "questions": questions,
        "steps": steps,
    }


def load_procedure_texts() -> dict[str, str]:
    """procedure_id -> raw markdown, for every procedures/*.md (used to answer questions)."""
    texts: dict[str, str] = {}
    for path in sorted(PROCEDURES_DIR.glob("*.md")):
        text = path.read_text(encoding="utf-8")
        match = re.search(r"`procedure_id:\s*([a-z0-9_]+)`", text)
        if match:
            texts[match.group(1)] = text
    return texts


def procedure_index() -> dict[str, dict]:
    """procedure_id -> {"title", "steps"} for every procedures/*.md; `steps` is how many numbered
    steps a reference may point at (the 'Steps' section, else every numbered bold item of the
    file, which is how signal_pass_request.md lists its recovery steps)."""
    index: dict[str, dict] = {}
    for pid, text in load_procedure_texts().items():
        title = re.search(r"^# (.+)$", text, re.M)
        numbered = r"^\d+\.\s+\*\*"
        steps = len(re.findall(numbered, _section(text, "Steps"), re.M)) or len(re.findall(numbered, text, re.M))
        if title:
            index[pid] = {"title": title.group(1).strip(), "steps": steps}
    return index


def procedure_catalog() -> list[dict]:
    """[{procedure_id, title, summary}] for every procedures/*.md; `summary` is the first sentence
    of its Purpose section (what the writer shows Claude to score the fit of each procedure)."""
    catalog = []
    for pid, text in load_procedure_texts().items():
        title = re.search(r"^# (.+)$", text, re.M)
        purpose = " ".join(_section(text, "Purpose").split())
        first = re.split(r"(?<=[.!?])\s", purpose, maxsplit=1)[0] if purpose else ""
        if title:
            catalog.append({"procedure_id": pid, "title": title.group(1).strip(), "summary": first[:240]})
    return catalog


def fallback_procedure(answers: list[str | None] | None = None) -> Procedure:
    data = dict(load_secours()["procedure"])
    size = len(data["questions"])
    given = list(answers or [])[:size]
    data["answers"] = given + [None] * (size - len(given))
    return Procedure.model_validate(data)


def base_procedure(
    summary: str | None = None,
    facts: list[str] | None = None,
    severity: str | None = None,
    answers: list[str | None] | None = None,
) -> Procedure:
    """proc_tram_breakdown with questions/steps read verbatim from the markdown.

    Falls back to secours.json for everything if the markdown cannot be parsed
    or disagrees in size with the hand-written fallback. `summary`, `facts` and `severity`
    (already validated by the writer) replace the fallback ones when given. `answers` is
    always sized like `questions` (None = not answered).
    """
    fallback = load_secours()["procedure"]
    data = dict(fallback)
    try:
        path = PROCEDURES_DIR / "tram_breakdown.md"
        parsed = parse_procedure_md(path.read_text(encoding="utf-8"))
        if parsed["procedure_id"] == TRAM_BREAKDOWN_ID and parsed["questions"] and parsed["steps"]:
            data.update(
                title=parsed["title"],
                questions=parsed["questions"],
                steps=parsed["steps"],
            )
    except Exception:
        logger.exception("procedures/tram_breakdown.md unreadable, using secours.json")
        data = dict(fallback)
    if summary:
        data["summary"] = summary
    if facts:
        data["facts"] = facts
    if severity:
        data["severity"] = severity
    size = len(data["questions"])
    given = list(answers or [])[:size]
    data["answers"] = given + [None] * (size - len(given))
    data["status"] = "proposed"
    return Procedure.model_validate(data)
