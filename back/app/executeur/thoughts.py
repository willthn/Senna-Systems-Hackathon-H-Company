"""What an H agent thinks and says, cleaned for the cockpit (event `action.thought`).

A `policy_event` of an H session carries `reasoning_content` (what the agent thinks) and `content`
(what it says), next to the `tool_reqs` it decided on. Both are free text written for a model:
markdown, tool-call syntax, JSON. `clean_thought` turns one of them into a short plain sentence or
two for the regulator, and never lets the raw payload of `request_confirmation` through.
"""

import re
from typing import Any

MAX_THOUGHT_CHARS = 600
ELLIPSIS = "…"

# <tool_call>…</tool_call> (an unclosed one eats the rest), then any other tag
_TOOL_BLOCK = re.compile(r"<(tool_call|tool_calls|function_call|tool_use)\b.*?(?:</\1>|\Z)", re.S | re.I)
_TAG = re.compile(r"</?[A-Za-z][^>\n]{0,80}>")
_FENCE = re.compile(r"```.*?(?:```|\Z)", re.S)
# click(x=12, y=30) / request_confirmation(summary="…", fields={…}): no space before "(", arguments with
# an "=", a quote or a brace (so "the form (pre-filled)" and "Valider(s)" stay)
_CALL = re.compile(r"\b[a-z][a-z0-9_]*\((?=[^()]*[=\"'{])(?:[^()]|\([^()]*\))*\)")
_LINK = re.compile(r"!?\[([^\]]*)\]\([^)]*\)")
_HEADING = re.compile(r"^\s{0,3}#{1,6}\s*", re.M)
_QUOTE = re.compile(r"^\s{0,3}>\s?", re.M)
_BULLET = re.compile(r"^\s*(?:[-*+•]|\d{1,2}[.)])\s+", re.M)
_RULE = re.compile(r"^\s*(?:[-=_*]\s*){3,}$", re.M)
_EMPHASIS = re.compile(r"(\*{1,3}|`+)")
_UNDERSCORE_EMPHASIS = re.compile(r"(?<!\w)_{1,3}(?=\S)|(?<=\S)_{1,3}(?!\w)")
_SPACES = re.compile(r"\s+")


def _strip_json(text: str) -> str:
    """Remove every `{…}` / `[{…}]` JSON-looking span: a `{` followed by a quote. Balanced when it
    closes, up to the end of the text when it was cut short."""
    out: list[str] = []
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        if ch == "{" and re.match(r"\{\s*[\"']", text[i : i + 6]):
            depth, j, quote = 0, i, None
            while j < n:
                c = text[j]
                if quote:
                    if c == "\\":
                        j += 1
                    elif c == quote:
                        quote = None
                elif c in "\"'":
                    quote = c
                elif c == "{":
                    depth += 1
                elif c == "}":
                    depth -= 1
                    if depth == 0:
                        break
                j += 1
            i = j + 1  # past the closing brace (or the end)
            out.append(" ")
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def _flatten(value: Any) -> str:
    """`content` is a string, or a list of parts ({"type": "text", "text": …} or plain strings)."""
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        return _flatten(value.get("text") or value.get("content"))
    if isinstance(value, (list, tuple)):
        return " ".join(part for part in (_flatten(v) for v in value) if part)
    return ""


def clean_thought(value: Any, limit: int = MAX_THOUGHT_CHARS) -> str:
    """Plain text of an agent's reasoning or answer: no markdown, no tool-call syntax, no JSON,
    whitespace collapsed, at most `limit` characters (cut at a word, ending with an ellipsis).
    Empty string when nothing readable is left. Idempotent."""
    text = _flatten(value)
    if not text:
        return ""
    text = _TOOL_BLOCK.sub(" ", text)
    text = _FENCE.sub(" ", text)
    text = _TAG.sub(" ", text)
    text = _strip_json(text)
    text = _CALL.sub(" ", text)
    text = _LINK.sub(r"\1", text)
    text = _RULE.sub(" ", text)
    text = _HEADING.sub("", text)
    text = _QUOTE.sub("", text)
    text = _BULLET.sub("", text)
    text = _EMPHASIS.sub("", text)
    text = _UNDERSCORE_EMPHASIS.sub("", text)
    text = _SPACES.sub(" ", text).strip()
    if len(text) > limit:
        cut = text[: limit - len(ELLIPSIS)]
        space = cut.rfind(" ")
        if space > limit // 2:
            cut = cut[:space]
        text = cut.rstrip(" ,;:.-") + ELLIPSIS
    return text


def thoughts_of(reasoning: Any, content: Any) -> list[tuple[str, str]]:
    """[("thinking", text), ("saying", text)] for one policy step, empty parts dropped. A `saying`
    identical to the `thinking` of the same step is dropped too."""
    out: list[tuple[str, str]] = []
    thinking = clean_thought(reasoning)
    saying = clean_thought(content)
    if thinking:
        out.append(("thinking", thinking))
    if saying and saying != thinking:
        out.append(("saying", saying))
    return out
