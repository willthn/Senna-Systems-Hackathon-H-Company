"""Readable agent steps: one H tool call -> one short English line for the action card.

A real H session reports each decision as a tool call (`tool_name` + `args`), e.g.
`click_web(x=0.176, y=0.026, element='Régulation menu item in the top navigation bar')`,
`write(x=0.289, y=0.283, text='10')`, `go_to_web(url='https://saeiv…/?agent=1&action=retenue…')`,
`press_keys_web(keys=['ctrl', 'a'])`, `select_option(x=…, option='10')`,
`answer(content='The task is complete. I: …')`. The cockpit shows "Click Régulation menu item in the
top navigation bar", "Type 10", "Open SAEIV (pre-filled: hold)", "Press Ctrl+A", "Select 10",
"Agent reports the task done". Never the full URL, never coordinates. Unknown tools pass through as
`name(args)`, cut to ~100 characters. The back's own steps ("Request confirmation", the
timeout/refusal lines) never go through here.
"""

import re
from urllib.parse import parse_qs, urlparse

from .. import config

MAX_RAW = 100  # unknown tool calls
MAX_TEXT = 60  # typed text, option, element
MAX_ANSWER = 80  # first sentence of the agent's answer

# SAEIV agent-mode `action=` values (contrat/libelles-saeiv.md section 6)
_SAEIV_ACTIONS = {
    "retenue": "hold",
    "retenue_quai": "hold",
    "terminus": "partial terminus",
    "terminus_partiel": "partial terminus",
    "annuler": "cancel order",
    "annuler_ordre": "cancel order",
    "franchissement": "pass order",
}
_KEYS = {
    "ctrl": "Ctrl", "control": "Ctrl", "cmd": "Cmd", "command": "Cmd", "meta": "Cmd",
    "alt": "Alt", "option": "Alt", "shift": "Shift", "enter": "Enter", "return": "Enter",
    "esc": "Escape", "escape": "Escape", "tab": "Tab", "backspace": "Backspace",
    "delete": "Delete", "del": "Delete", "space": "Space", "pagedown": "Page Down",
    "pageup": "Page Up", "home": "Home", "end": "End",
}
_DONE = re.compile(r"\b(task|it)\b.*\b(is|was|has been)\b.*\b(complete|completed|done|finished)\b", re.I)


def cut(text: str, limit: int) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def _first(args: dict, *keys: str) -> str:
    for key in keys:
        value = args.get(key)
        if value not in (None, ""):
            return str(value)
    return ""


def _raw(name: str, args) -> str:
    detail = ", ".join(f"{k}={v!r}" for k, v in args.items()) if isinstance(args, dict) else ""
    return cut(f"{name}({detail})", MAX_RAW)


def _under(url, base: str) -> bool:
    b = urlparse(base)
    return url.netloc == b.netloc and url.path.startswith(b.path.rstrip("/"))


def describe_url(url: str) -> str:
    """'Open SAEIV (pre-filled: hold)', 'Open the SIV page', 'Open example.com'. Never the URL."""
    u = urlparse(str(url).strip())
    query = {k: v[0] for k, v in parse_qs(u.query).items()}
    if _under(u, config.SAEIV_URL):
        action = _SAEIV_ACTIONS.get(query.get("action", "").strip().lower())
        return f"Open SAEIV (pre-filled: {action})" if action else "Open the SAEIV page"
    if _under(u, config.SIV_URL):
        if query.get("texte") or query.get("ligne"):
            return "Open SIV (pre-filled: passenger message)"
        return "Open the SIV page"
    if _under(u, config.MC_URL):
        if u.path.rstrip("/").endswith("/evenements/nouveau") and len(query) > 1:
            return "Open the main courante (pre-filled: new event)"
        if u.path.rstrip("/").endswith("/login"):
            return "Open the main courante login page"
        return "Open the main courante page"
    return f"Open {u.netloc}" if u.netloc else "Open a page"


def _keys(value) -> str:
    if isinstance(value, str):
        value = re.split(r"[+\s]+", value.strip())
    parts = []
    for key in value or []:
        k = str(key).strip()
        if not k:
            continue
        parts.append(_KEYS.get(k.lower().replace("_", ""), k.upper() if len(k) == 1 else k.capitalize()))
    return "+".join(parts)


def _first_sentence(text: str) -> str:
    text = " ".join(str(text).split())
    match = re.match(r"(.+?[.!?])(\s|$)", text)
    return match.group(1) if match else text


def _answer(text: str) -> str:
    sentence = _first_sentence(text)
    if not sentence:
        return "Agent answers"
    if _DONE.search(sentence):
        return "Agent reports the task done"
    return f"Agent reports: {cut(sentence, MAX_ANSWER)}"


def readable_step(name: str, args) -> str:
    """One H tool call (`tool_name`, `args`) -> a short English line."""
    tool = str(name or "action")
    if not isinstance(args, dict):
        dump = getattr(args, "model_dump", None)  # SDK objects are pydantic models
        args = dump() if callable(dump) else {}
    base = tool.lower().removesuffix("_web")
    element = cut(_first(args, "element", "target", "description", "label"), MAX_TEXT)

    if base in ("click", "left_click", "double_click", "right_click", "hover"):
        verb = {"double_click": "Double-click", "right_click": "Right-click", "hover": "Hover"}.get(base, "Click")
        return f"{verb} {element}" if element else f"{verb} on the page"
    if base in ("write", "type", "type_text", "input_text", "fill"):
        text = _first(args, "text", "content", "value")
        shown = cut(text, MAX_TEXT)
        return f'Type "{shown}"' if " " in shown else f"Type {shown}" if shown else "Type text"
    if base in ("go_to", "goto", "navigate", "open_url", "visit", "go_to_url"):
        url = _first(args, "url", "href", "address")
        return describe_url(url) if url else "Open a page"
    if base in ("press_keys", "press_key", "key", "keys", "hotkey"):
        keys = _keys(args.get("keys", args.get("key", "")))
        return f"Press {keys}" if keys else "Press a key"
    if base in ("select_option", "select"):
        option = cut(_first(args, "option", "value", "text", "label"), MAX_TEXT)
        return f"Select {option}" if option else "Select an option"
    if base in ("scroll", "scroll_page"):
        direction = _first(args, "direction")
        return f"Scroll {direction.lower()}" if direction else "Scroll the page"
    if base in ("wait", "sleep"):
        seconds = _first(args, "seconds", "duration", "time_s")
        return f"Wait {seconds} s" if seconds else "Wait"
    if base in ("go_back", "back"):
        return "Go back"
    if base in ("refresh", "reload"):
        return "Reload the page"
    if base in ("answer", "final_answer", "done", "finish"):
        return _answer(_first(args, "content", "text", "answer", "message"))
    return _raw(tool, args)


# ------------------------------------------------------------------ what the agent did on a screen

_KIND = {
    "click": "click", "left_click": "click", "double_click": "click", "right_click": "click",
    "select_option": "click", "select": "click",
    "write": "type", "type": "type", "type_text": "type", "input_text": "type", "fill": "type",
    "scroll": "scroll", "scroll_page": "scroll",
    "wait": "wait", "sleep": "wait",
    "go_to": "open", "goto": "open", "navigate": "open", "open_url": "open", "visit": "open",
    "go_to_url": "open",
    "press_keys": "key", "press_key": "key", "key": "key", "keys": "key", "hotkey": "key",
    "answer": "answer", "final_answer": "answer", "done": "answer", "finish": "answer",
}


def _unit(value) -> float | None:
    """A normalized (0 to 1) screen coordinate, else None (missing, not a number, or in pixels)."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return round(number, 4) if 0 <= number <= 1 else None


def describe_action(name: str, args) -> dict:
    """One H tool call -> {"kind", "label", "x", "y"}: what the agent did on the screen it just saw.

    kind: click | type | scroll | wait | open | key | answer | other; label: `readable_step`;
    x, y: the normalized coordinates of the call's args (click, write, select_option, move_mouse), else None.
    """
    if not isinstance(args, dict):
        dump = getattr(args, "model_dump", None)
        args = dump() if callable(dump) else {}
    base = str(name or "action").lower().removesuffix("_web")
    x, y = _unit(args.get("x")), _unit(args.get("y"))
    if x is None or y is None:
        x = y = None
    return {"kind": _KIND.get(base, "other"), "label": readable_step(name, args), "x": x, "y": y}
