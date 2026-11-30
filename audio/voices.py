#!/usr/bin/env python3
"""ElevenLabs voices for the demo radio calls.

The API key is read from audio/.env (ELEVENLABS_API_KEY=...) or the
ELEVENLABS_API_KEY environment variable. It is never printed or written.

Usage:
    python3 audio/voices.py compare [--force]
    python3 audio/voices.py generate [--tempo T] [--force]
    python3 audio/voices.py tempo [--force]
    python3 audio/voices.py verify [--no-rules]
    python3 audio/voices.py listen
    python3 audio/voices.py record [--mic N] [--list]
"""

import argparse
import base64
import html
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import time
import unicodedata
import urllib.error
import urllib.request
from pathlib import Path

AUDIO_DIR = Path(__file__).resolve().parent
ENV_FILE = AUDIO_DIR / ".env"
VOICES_FILE = AUDIO_DIR / "voices.json"
COMPARE_DIR = AUDIO_DIR / "_compare"
RAW_DIR = AUDIO_DIR / "_raw"
CONTROLLER_DIR = AUDIO_DIR / "_controller"
GLADIA_CFG_FILE = AUDIO_DIR / "gladia.json"

API_BASE = "https://api.elevenlabs.io/v1"
OUTPUT_FORMAT = "mp3_44100_128"
TIMEOUT_S = 60

GLADIA_API = "https://api.gladia.io"

# ---------------------------------------------------------------------------
# Comparison definitions.
# Each entry: (file, model, voice_id, voice name, script, index, prefix)
#   - script  : folder under audio/ containing script.json (e.g. "1022")
#   - index   : "index" field value of the turn in turns[]
#   - prefix  : prepended to the text read from script.json (e.g. "[tense] " tag)
# ---------------------------------------------------------------------------

# A. Model comparison — turn 1022 index 2, Chris voice.
MODEL_DEFS = [
    ("A1_modele_v4.mp3",              "eleven_v4",              "iP95p4xoKVk53GoZ742B", "Chris", "1022", 2, ""),
    ("A2_modele_v3.mp3",              "eleven_v3",              "iP95p4xoKVk53GoZ742B", "Chris", "1022", 2, ""),
    ("A3_modele_multilingual_v2.mp3", "eleven_multilingual_v2", "iP95p4xoKVk53GoZ742B", "Chris", "1022", 2, ""),
    ("A4_modele_v4_balise.mp3",       "eleven_v4",              "iP95p4xoKVk53GoZ742B", "Chris", "1022", 2, "[tense] "),
    ("A5_modele_v3_balise.mp3",       "eleven_v3",              "iP95p4xoKVk53GoZ742B", "Chris", "1022", 2, "[tense] "),
]

# B. Voice comparison — all eleven_v4, no tag, grouped by character.
VOICE_GROUPS = [
    ("driver_1022", [
        ("B_1022_chris.mp3",  "eleven_v4", "iP95p4xoKVk53GoZ742B", "Chris",  "1022", 2, ""),
        ("B_1022_eric.mp3",   "eleven_v4", "cjVigY5qzO86Huf0OWal", "Eric",   "1022", 2, ""),
        ("B_1022_callum.mp3", "eleven_v4", "N2lVS1w4EtoT3dr4eOWO", "Callum", "1022", 2, ""),
    ]),
    ("driver_1015", [
        ("B_1015_sarah.mp3",   "eleven_v4", "EXAVITQu4vr4xnSDxMaL", "Sarah",   "1015", 0, ""),
        ("B_1015_matilda.mp3", "eleven_v4", "XrExE9yKIg1WjnnlVkGX", "Matilda", "1015", 0, ""),
        ("B_1015_alice.mp3",   "eleven_v4", "Xb7hH8MSUJpSbSDYk0k2", "Alice",   "1015", 0, ""),
    ]),
    ("supervisor", [
        ("B_mercier_bill.mp3",  "eleven_v4", "pqHfZKP75CvOlQylNhV4", "Bill",   "mercier", 1, ""),
        ("B_mercier_brian.mp3", "eleven_v4", "nPczCjzI2devNBz1zQrb", "Brian",  "mercier", 1, ""),
        ("B_mercier_george.mp3", "eleven_v4", "JBFqnCBsd6RMkjVDRZzb", "George", "mercier", 1, ""),
    ]),
    ("senna", [
        ("B_senna_river.mp3",  "eleven_v4", "SAz9YHcvj6GT2YYXdXww", "River",  "recall_1015", 0, ""),
        ("B_senna_lily.mp3",   "eleven_v4", "pFZP5JQG7iQjIQuC4Bku", "Lily",   "recall_1015", 0, ""),
        ("B_senna_daniel.mp3", "eleven_v4", "onwK4e9ZLuTAKqWW03F9", "Daniel", "recall_1015", 0, ""),
    ]),
]

# Character voices: voices.json is authoritative (description, voice, voice_id).

# script (folder) -> turn speaker -> character. Missing speaker = error.
CHARACTERS = {
    "1022":        {"driver": "driver_1022"},
    "1015":        {"driver": "driver_1015"},
    "recall_1015": {"driver": "driver_1015", "senna": "senna"},
    "mercier":     {"supervisor": "supervisor", "senna": "senna"},
}

# Tempo comparison turns: (folder, audio file name).
TEMPO_REPLICAS = [("1022", "02.mp3"), ("1015", "01.mp3"), ("recall_1015", "01.mp3")]
TEMPO_VARIANTS = [(1.00, "×1,00"), (1.10, "×1,10"), (1.15, "×1,15"), (1.20, "×1,20")]

FFMPEG_AF = (
    "silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.05,"
    "areverse,"
    "silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.05,"
    "areverse,"
    "atempo={tempo},"
    "loudnorm=I=-16:TP=-1.5:LRA=11"
)

HTML_CSS = (
    "body{background:#141414;color:#e8e8e8;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;max-width:960px;margin:0 auto;padding:2rem 1.5rem;}\n"
    "h1{font-size:1.5rem;}h2{margin-top:2.5rem;border-bottom:1px solid #333;padding-bottom:.4rem;}h3{color:#9ecbff;margin-top:1.6rem;font-size:1rem;font-weight:600;}\n"
    ".entry{background:#1d1d1d;border:1px solid #2c2c2c;border-radius:8px;padding:.9rem 1.1rem;margin:.8rem 0;}\n"
    ".label{font-weight:600;}.file{color:#666;font-family:ui-monospace,Menlo,monospace;font-size:.8rem;margin-left:.5rem;}\n"
    ".text{color:#a8a8a8;font-size:.9rem;margin:.35rem 0 .6rem;font-style:italic;}\n"
    ".error{color:#ff9090;font-family:ui-monospace,Menlo,monospace;font-size:.8rem;white-space:pre-wrap;}\n"
    "audio{width:100%;height:2.2rem;}\n"
    ".live{color:#888;}.ok{color:#8f8;}.bad{color:#f88;}"
)


def load_dotenv():
    env = {}
    if ENV_FILE.exists():
        for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, _, v = line.partition("=")
                env[k.strip()] = v.strip().strip('"').strip("'")
    return env


def eleven_key():
    return os.environ.get("ELEVENLABS_API_KEY", "").strip() or \
        load_dotenv().get("ELEVENLABS_API_KEY", "")


def gladia_key():
    return os.environ.get("GLADIA_API_KEY", "").strip() or \
        load_dotenv().get("GLADIA_API_KEY", "")


def load_voices():
    """character -> {"description", "voice", "voice_id"} from voices.json."""
    if VOICES_FILE.exists():
        try:
            return json.loads(VOICES_FILE.read_text(encoding="utf-8"))
        except ValueError:
            return {}
    return {}


def voice_info(character):
    """(voice name, voice_id) for a character, from voices.json."""
    info = load_voices()[character]
    return info["voice"], info["voice_id"]


def voice_tempo(character):
    """Character speaking tempo from voices.json (default 1.15)."""
    return load_voices().get(character, {}).get("tempo", 1.15)


def http_request(method, url, headers, data=None):
    """Returns (HTTP status, body). Never log keys."""
    req = urllib.request.Request(url, data=data, method=method)
    for name, value in headers.items():
        req.add_header(name, value)
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_S) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()
    except urllib.error.URLError as e:
        return 0, str(e.reason).encode("utf-8")


def eleven_request(method, url, key, payload=None):
    """ElevenLabs call authenticated with xi-api-key."""
    headers = {"xi-api-key": key}
    data = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    return http_request(method, url, headers, data)


def gladia_request(method, url, key, payload=None, body=None, content_type=None):
    """Gladia call authenticated with x-gladia-key."""
    headers = {"x-gladia-key": key}
    if body is not None:
        data = body
        if content_type:
            headers["Content-Type"] = content_type
    elif payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    else:
        data = None
    return http_request(method, url, headers, data)


def extract_audio(body):
    """Raw mp3 audio, or JSON {"audio_base64": ...} depending on endpoint."""
    if body[:1] != b"{":
        return body
    try:
        data = json.loads(body.decode("utf-8"))
    except ValueError:
        return body
    b64 = data.get("audio_base64") if isinstance(data, dict) else None
    return base64.b64decode(b64) if b64 else body


def synthesize(model, voice_id, text, key):
    """(HTTP status, bytes) — audio bytes if status == 200."""
    if model == "eleven_v4":
        url = f"{API_BASE}/text-to-dialogue?output_format={OUTPUT_FORMAT}"
        payload = {
            "model_id": model,
            "inputs": [{"text": text, "voice_id": voice_id}],
            "language_code": "en",
        }
    else:
        url = f"{API_BASE}/text-to-speech/{voice_id}?output_format={OUTPUT_FORMAT}"
        payload = {"text": text, "model_id": model}
        if model == "eleven_v3":
            payload["language_code"] = "en"
    status, body = eleven_request("POST", url, key, payload)
    return (status, extract_audio(body)) if status == 200 else (status, body)


def subscription_character_count(key):
    status, body = eleven_request("GET", f"{API_BASE}/user/subscription", key)
    if status != 200:
        return None
    try:
        return json.loads(body.decode("utf-8")).get("character_count")
    except ValueError:
        return None


def turn_text(script, index):
    path = AUDIO_DIR / script / "script.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    for turn in data["turns"]:
        if turn.get("index") == index:
            return turn["text"]
    raise RuntimeError(f"turn index={index} not found in {path}")


# ---------------------------------------------------------------------------
# ffmpeg post-processing and API raws (shared by generate and tempo).
# ---------------------------------------------------------------------------

def require_ffmpeg():
    missing = [t for t in ("ffmpeg", "ffprobe") if shutil.which(t) is None]
    if missing:
        sys.exit("ERROR: " + ", ".join(missing) +
                 " not found — install with `brew install ffmpeg`.")


def ffprobe_duration(path):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
        capture_output=True, text=True, check=True)
    return float(out.stdout.strip())


def run_ffmpeg(raw_path, out_path, tempo):
    """Silence trim + tempo + loudnorm, mono 44.1 kHz 128 kbps."""
    cmd = [
        "ffmpeg", "-y", "-loglevel", "error", "-i", str(raw_path),
        "-af", FFMPEG_AF.format(tempo=tempo),
        "-ac", "1", "-ar", "44100", "-b:a", "128k", str(out_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg failed on {out_path}: {proc.stderr.strip()}")


def character_for(script, speaker):
    try:
        return CHARACTERS[script][speaker]
    except KeyError:
        raise RuntimeError(
            f'speaker "{speaker}" has no character for script "{script}"')


def ensure_raw(script, turn, character, key, force):
    """Raw MP3 path; API call if missing or --force.

    Returns (path, api_used)."""
    raw = RAW_DIR / script / Path(turn["audio"]).name
    if raw.exists() and not force:
        return raw, False
    if not key:
        raise RuntimeError("ELEVENLABS_API_KEY missing — required to generate the missing raw file")
    voice_name, voice_id = voice_info(character)
    status, body = synthesize("eleven_v4", voice_id, turn["text"], key)
    if status != 200:
        detail = body.decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"API HTTP {status} ({voice_name}): {detail}")
    raw.parent.mkdir(parents=True, exist_ok=True)
    raw.write_bytes(body)
    return raw, True


def script_turns(script):
    path = AUDIO_DIR / script / "script.json"
    return json.loads(path.read_text(encoding="utf-8"))["turns"]


def find_turn(script, filename):
    for turn in script_turns(script):
        if turn.get("audio") and Path(turn["audio"]).name == filename:
            return turn
    raise RuntimeError(f"turn {script}/{filename} not found in script.json")


def final_path(audio_field):
    rel = audio_field[len("/audio/"):] if audio_field.startswith("/audio/") \
        else audio_field.lstrip("/")
    return AUDIO_DIR / rel


# ---------------------------------------------------------------------------
# Gladia transcription (pre-recorded) and WER comparison.
# ---------------------------------------------------------------------------

def gladia_upload(path, key):
    """POST /v2/upload multipart/form-data. -> (status, body) with audio_url."""
    boundary = "----voices" + secrets.token_hex(12)
    ctype = "audio/wav" if path.suffix.lower() == ".wav" else "audio/mpeg"
    body = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="audio"; filename="{path.name}"\r\n'
        f"Content-Type: {ctype}\r\n\r\n"
    ).encode() + path.read_bytes() + f"\r\n--{boundary}--\r\n".encode()
    return gladia_request(
        "POST", f"{GLADIA_API}/v2/upload", key, body=body,
        content_type=f"multipart/form-data; boundary={boundary}")


def load_gladia_config():
    """Shared Gladia config (audio/gladia.json), "_" keys ignored."""
    if not GLADIA_CFG_FILE.exists():
        sys.exit("ERROR: audio/gladia.json missing.")
    cfg = json.loads(GLADIA_CFG_FILE.read_text(encoding="utf-8"))
    return {k: v for k, v in cfg.items() if not k.startswith("_")}


def gladia_payload(audio_url, cfg, with_rules=True):
    """/v2/pre-recorded payload from gladia.json (+ custom_* rules)."""
    payload = {
        "audio_url": audio_url,
        "model": cfg["model"],
        "language_config": {"languages": [cfg["language"]]},
    }
    if with_rules:
        payload["custom_vocabulary"] = True
        payload["custom_vocabulary_config"] = cfg["custom_vocabulary_config"]
        payload["custom_spelling"] = True
        payload["custom_spelling_config"] = cfg["custom_spelling_config"]
    return payload


def gladia_pre_recorded(key, payload):
    """POST /v2/pre-recorded. -> (result_url, None) or (None, error)."""
    status, body = gladia_request(
        "POST", f"{GLADIA_API}/v2/pre-recorded", key, payload=payload)
    if 200 <= status < 300:
        try:
            result_url = json.loads(body.decode("utf-8"))["result_url"]
        except (ValueError, KeyError):
            return None, "pre-recorded: result_url missing from response"
        return result_url, None
    detail = body.decode("utf-8", errors="replace").strip()
    return None, f"pre-recorded HTTP {status}: {detail}"


def gladia_result(result_url, key):
    """Poll result_url until status=done (max 60 s). -> (text, error)."""
    url = result_url if result_url.startswith("http") else GLADIA_API + result_url
    deadline = time.time() + 60
    while time.time() < deadline:
        status, body = gladia_request("GET", url, key)
        if status == 200:
            try:
                data = json.loads(body.decode("utf-8"))
            except ValueError:
                return None, "result: unreadable JSON"
            st = data.get("status")
            if st == "done":
                try:
                    return data["result"]["transcription"]["full_transcript"], None
                except (KeyError, TypeError):
                    return None, "done result without full_transcript"
            if st == "error":
                return None, "gladia status=error"
        elif 400 <= status < 500:
            detail = body.decode("utf-8", errors="replace").strip()
            return None, f"result HTTP {status}: {detail}"
        time.sleep(1)
    return None, "60 s timeout exceeded"


def gladia_transcribe(path, key, cfg, with_rules=True):
    """Transcribe path via Gladia. -> (text, None) or (None, error)."""
    status, body = gladia_upload(path, key)
    if not 200 <= status < 300:
        detail = body.decode("utf-8", errors="replace").strip()
        return None, f"upload HTTP {status}: {detail}"
    try:
        audio_url = json.loads(body.decode("utf-8"))["audio_url"]
    except (ValueError, KeyError):
        return None, "upload: audio_url missing from response"
    result_url, err = gladia_pre_recorded(
        key, gladia_payload(audio_url, cfg, with_rules))
    if result_url is None:
        return None, err
    return gladia_result(result_url, key)


def normalize_text(text):
    """Lowercase, no accents, punctuation -> space, compacted spaces."""
    text = unicodedata.normalize("NFKD", text.lower())
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = re.sub(r"['’`]", "", text)
    text = re.sub(r"[^\w\s]", " ", text)
    return " ".join(text.split())


def _edit_distance(a, b):
    if len(a) < len(b):
        a, b = b, a
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1,
                           prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def word_error_rate(expected, hypothesis):
    """WER = edit distance over word lists / reference word count."""
    ref = normalize_text(expected).split()
    hyp = normalize_text(hypothesis).split()
    if not ref:
        return 0.0 if not hyp else 1.0
    return _edit_distance(ref, hyp) / len(ref)


# ---------------------------------------------------------------------------
# Subcommands
# ---------------------------------------------------------------------------

def cmd_generate(args):
    require_ffmpeg()
    key = eleven_key()
    if not key:
        sys.exit("ERROR: ELEVENLABS_API_KEY missing (audio/.env or environment).")
    print(f"character_count before: {subscription_character_count(key)}")
    for script in CHARACTERS:
        for turn in script_turns(script):
            audio_field = turn.get("audio")
            if not audio_field:
                continue
            final = final_path(audio_field)
            rel = final.relative_to(AUDIO_DIR)
            try:
                character = character_for(script, turn.get("speaker"))
                tempo = args.tempo if args.tempo is not None \
                    else voice_tempo(character)
                raw, api_used = ensure_raw(script, turn, character, key, args.force)
                final.parent.mkdir(parents=True, exist_ok=True)
                run_ffmpeg(raw, final, tempo)
                d_raw = ffprobe_duration(raw)
                d_final = ffprobe_duration(final)
            except Exception as e:
                print(f"ERR  {rel} — {e}")
                continue
            voice_name, _ = voice_info(character)
            tag = " +API" if api_used else ""
            print(f"OK   {rel} — {character} · {voice_name}{tag} — ×{tempo:.2f} — "
                  f"{d_raw:.2f}s → {d_final:.2f}s")
    print(f"character_count after: {subscription_character_count(key)}")


def cmd_tempo(args):
    require_ffmpeg()
    key = eleven_key()  # only needed if a raw file must be generated
    COMPARE_DIR.mkdir(parents=True, exist_ok=True)
    api_calls = 0
    sections = []
    for script, filename in TEMPO_REPLICAS:
        title = f"{script}/{filename}"
        try:
            turn = find_turn(script, filename)
            character = character_for(script, turn.get("speaker"))
            raw, api_used = ensure_raw(script, turn, character, key, args.force)
            voice_name, _ = voice_info(character)
            title += f" — {character} · {voice_name}"
        except Exception as e:
            print(f"ERR  {title} — {e}")
            sections.append({"title": title, "text": "", "variants": [],
                             "error": str(e)})
            continue
        api_calls += 1 if api_used else 0
        variants = []
        for tempo, label in TEMPO_VARIANTS:
            suffix = f"x{int(round(tempo * 100))}"
            out = COMPARE_DIR / f"C_{script}_{Path(filename).stem}_{suffix}.mp3"
            try:
                run_ffmpeg(raw, out, tempo)
                duration = ffprobe_duration(out)
            except Exception as e:
                print(f"ERR  {out.name} — {e}")
                variants.append({"label": label, "file": out.name,
                                 "duration": None, "error": str(e)})
                continue
            print(f"OK   {out.name} — {duration:.2f}s")
            variants.append({"label": label, "file": out.name,
                             "duration": duration, "error": None})
        sections.append({"title": title, "text": turn["text"],
                         "variants": variants, "error": None})
    write_tempo_index(sections)
    print(f"API calls: {api_calls}")
    print(f"page: {COMPARE_DIR / 'tempo.html'}")


# ---------------------------------------------------------------------------
# index.html (compare) and tempo.html
# ---------------------------------------------------------------------------

def entry_html(e):
    label = html.escape(e["label"])
    file_ = html.escape(e["file"])
    text = html.escape(e["text"])
    parts = [
        '<div class="entry">',
        f'<div class="label">{label}<span class="file">{file_}</span></div>',
        f'<div class="text">{text}</div>',
    ]
    if e["error"]:
        parts.append(f'<div class="error">Failed: {html.escape(e["error"])}</div>')
    else:
        parts.append(f'<audio controls src="{file_}"></audio>')
    parts.append("</div>")
    return "".join(parts)


def html_head(title):
    return [
        "<!DOCTYPE html>",
        '<html lang="en">',
        "<head>",
        '<meta charset="utf-8">',
        f"<title>{html.escape(title)}</title>",
        "<style>", HTML_CSS, "</style>",
        "</head>",
        "<body>",
        f"<h1>{html.escape(title)}</h1>",
    ]


def write_compare_index(entries, voices):
    a_entries = [e for e in entries if e["group"] is None]
    b_entries = [e for e in entries if e["group"] is not None]
    parts = html_head("Voice comparison — ElevenLabs")
    parts.append("<h2>A. Models</h2>")
    for e in a_entries:
        parts.append(entry_html(e))
    parts.append("<h2>B. Voices</h2>")
    for group, _ in VOICE_GROUPS:
        desc = voices.get(group, {}).get("description", "")
        title = html.escape(group)
        if desc:
            title += f" — {html.escape(desc)}"
        parts.append(f"<h3>{title}</h3>")
        for e in b_entries:
            if e["group"] == group:
                parts.append(entry_html(e))
    parts += ["</body>", "</html>"]
    (COMPARE_DIR / "index.html").write_text("\n".join(parts) + "\n", encoding="utf-8")


def tempo_variant_html(v):
    label = html.escape(v["label"])
    file_ = html.escape(v["file"])
    if v["error"]:
        return (f'<div class="entry"><div class="label">{label}'
                f'<span class="file">{file_}</span></div>'
                f'<div class="error">Failed: {html.escape(v["error"])}</div></div>')
    dur = f" — {v['duration']:.2f} s" if v["duration"] is not None else ""
    return (f'<div class="entry"><div class="label">{label}{dur}'
            f'<span class="file">{file_}</span></div>'
            f'<audio controls src="{file_}"></audio></div>')


def write_tempo_index(sections):
    parts = html_head("Tempo comparison — ElevenLabs")
    for sec in sections:
        parts.append(f"<h2>{html.escape(sec['title'])}</h2>")
        if sec["error"]:
            parts.append(f'<div class="error">Failed: {html.escape(sec["error"])}</div>')
            continue
        parts.append(f'<div class="text">{html.escape(sec["text"])}</div>')
        for v in sec["variants"]:
            parts.append(tempo_variant_html(v))
    parts += ["</body>", "</html>"]
    (COMPARE_DIR / "tempo.html").write_text("\n".join(parts) + "\n", encoding="utf-8")


# ---------------------------------------------------------------------------
# listen.html — full conversation + Gladia verification results.
# ---------------------------------------------------------------------------

def load_verification():
    """file ("1022/01.mp3") -> verify.json entry."""
    path = COMPARE_DIR / "verify.json"
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        return {}
    return {e["file"]: e for e in data if "file" in e}


def script_meta(script):
    path = AUDIO_DIR / script / "script.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    return (data.get("id", script), data.get("caller", ""),
            data.get("direction", ""))


def audio_rel(audio_field):
    return str(final_path(audio_field).relative_to(AUDIO_DIR))


def verif_html(verif):
    """WER/status/transcript block for listen.html."""
    if not verif:
        return []
    status = verif.get("status", "")
    cls = "ok" if status == "OK" else "bad"
    wer = verif.get("wer")
    wer_txt = f"{wer:.2f}" if isinstance(wer, (int, float)) else "?"
    parts = [f'<div class="{cls}">WER {wer_txt} — {html.escape(status)}</div>']
    if verif.get("transcript"):
        parts.append(f'<div class="text">↳ {html.escape(verif["transcript"])}</div>')
    if verif.get("error"):
        parts.append(f'<div class="error">{html.escape(verif["error"])}</div>')
    return parts


def listen_turn_html(script, turn, verification):
    speaker = turn.get("speaker", "?")
    audio_field = turn.get("audio")
    text = html.escape(turn.get("text", ""))
    parts = ['<div class="entry turn">']
    if not audio_field:
        parts.append(
            f'<div class="label">{html.escape(speaker)} '
            '<span class="live">(controller, live)</span></div>')
        parts.append(f'<div class="text">{text}</div>')
        rec_name = f"{script}_{turn.get('index')}.wav"
        if (CONTROLLER_DIR / rec_name).exists():
            rel = f"_controller/{rec_name}"
            parts.append(f'<audio controls src="../{html.escape(rel)}"></audio>')
            parts.extend(verif_html(verification.get(rel)))
        parts.append("</div>")
        return "".join(parts)
    rel = audio_rel(audio_field)
    try:
        character = character_for(script, speaker)
        voice_name, _ = voice_info(character)
        who = f"{speaker} · {character} · {voice_name}"
    except RuntimeError:
        who = speaker
    parts.append(
        f'<div class="label">{html.escape(who)}'
        f'<span class="file">{html.escape(rel)}</span></div>')
    parts.append(f'<div class="text">{text}</div>')
    parts.append(f'<audio controls src="../{html.escape(rel)}"></audio>')
    parts.extend(verif_html(verification.get(rel)))
    parts.append("</div>")
    return "".join(parts)


def write_listen_index(verification):
    parts = html_head("Listen — demo calls")
    for script in CHARACTERS:
        call_id, caller, direction = script_meta(script)
        parts.append(
            f"<h2>{html.escape(call_id)} — {html.escape(caller)}"
            f" — {html.escape(direction)}</h2>")
        for turn in script_turns(script):
            parts.append(listen_turn_html(script, turn, verification))
    parts += ["</body>", "</html>"]
    (COMPARE_DIR / "listen.html").write_text("\n".join(parts) + "\n", encoding="utf-8")


# ---------------------------------------------------------------------------
# compare (models + voices) — kept for reference.
# ---------------------------------------------------------------------------

def cmd_compare(args):
    key = eleven_key()
    if not key:
        sys.exit("ERROR: ELEVENLABS_API_KEY missing (audio/.env or environment).")
    COMPARE_DIR.mkdir(parents=True, exist_ok=True)
    voices = load_voices()

    jobs = [(None, spec) for spec in MODEL_DEFS]
    for group, defs in VOICE_GROUPS:
        jobs += [(group, spec) for spec in defs]

    print(f"character_count before: {subscription_character_count(key)}")
    entries = []
    for group, spec in jobs:
        filename, model, voice_id, voice_name, script, index, prefix = spec
        spoken = prefix + turn_text(script, index)
        out = COMPARE_DIR / filename
        entry = {
            "group": group,
            "label": f"{model} · {voice_name}",
            "file": filename,
            "text": spoken,
            "error": None,
        }
        if out.exists() and not args.force:
            print(f"SKIP {filename} (already exists, --force to regenerate)")
        else:
            status, body = synthesize(model, voice_id, spoken, key)
            if status == 200:
                out.write_bytes(body)
                print(f"OK   {filename} — {len(body)} bytes")
            else:
                detail = body.decode("utf-8", errors="replace").strip()
                entry["error"] = f"HTTP {status}: {detail}"
                print(f"ERR  {filename} — HTTP {status}: {detail}")
        entries.append(entry)

    print(f"character_count after: {subscription_character_count(key)}")
    write_compare_index(entries, voices)
    print(f"index: {COMPARE_DIR / 'index.html'}")


def verify_one(path, rel, character, expected, key, cfg, with_rules, results):
    """Transcribe a file via Gladia, compute WER, fill results."""
    print(f"... {rel}")
    try:
        text, err = gladia_transcribe(path, key, cfg, with_rules)
    except Exception as e:
        text, err = None, str(e)
    if err:
        print(f"{rel} — ERROR — {err}")
        results.append({
            "file": rel, "character": character,
            "expected": expected, "transcript": "",
            "wer": None, "status": "ERROR", "error": err})
        return
    wer = word_error_rate(expected, text)
    status = "OK" if wer <= 0.15 else "CHECK"
    print(f"{rel} — WER {wer:.2f} — {status}")
    if status == "CHECK":
        print(f"    expected   : {normalize_text(expected)}")
        print(f"    transcript : {normalize_text(text)}")
    results.append({
        "file": rel, "character": character,
        "expected": expected, "transcript": text,
        "wer": round(wer, 4), "status": status})


def cmd_verify(args):
    """Transcribe the finals (and controller recordings) via Gladia."""
    key = gladia_key()
    if not key:
        sys.exit("ERROR: GLADIA_API_KEY missing (audio/.env or environment).")
    COMPARE_DIR.mkdir(parents=True, exist_ok=True)
    cfg = load_gladia_config()
    with_rules = not args.no_rules
    results = []
    for script in CHARACTERS:
        for turn in script_turns(script):
            audio_field = turn.get("audio")
            if not audio_field:
                continue
            final = final_path(audio_field)
            rel = str(final.relative_to(AUDIO_DIR))
            character = character_for(script, turn.get("speaker"))
            verify_one(final, rel, character, turn["text"], key, cfg,
                       with_rules, results)
    for script in CHARACTERS:
        for turn in script_turns(script):
            if turn.get("speaker") != "controller":
                continue
            rec = CONTROLLER_DIR / f"{script}_{turn.get('index')}.wav"
            if not rec.exists():
                continue
            rel = f"_controller/{rec.name}"
            verify_one(rec, rel, "controller (live voice)", turn["text"],
                       key, cfg, with_rules, results)
    out_name = "verify_no_rules.json" if args.no_rules else "verify.json"
    (COMPARE_DIR / out_name).write_text(
        json.dumps(results, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8")
    if not args.no_rules:
        write_listen_index({e["file"]: e for e in results})
    print(f"verification: {COMPARE_DIR / out_name}")
    if not args.no_rules:
        print(f"listen      : {COMPARE_DIR / 'listen.html'}")


def cmd_listen(_args):
    """Write listen.html — no network calls."""
    COMPARE_DIR.mkdir(parents=True, exist_ok=True)
    write_listen_index(load_verification())
    print(f"listen: {COMPARE_DIR / 'listen.html'}")


def controller_turns():
    """speaker=controller turns of all scripts, in order."""
    for script in CHARACTERS:
        turns = script_turns(script)
        for i, turn in enumerate(turns):
            if turn.get("speaker") == "controller":
                prev = turns[i - 1] if i else None
                yield script, turn, prev


def record_controller(mic, out):
    """Record via avfoundation until 'q' on stdin."""
    cmd = ["ffmpeg", "-y", "-loglevel", "error",
           "-f", "avfoundation", "-i", f":{mic}",
           "-ac", "1", "-ar", "16000", str(out)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE,
                            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    input("Press Enter to stop…")
    try:
        proc.stdin.write(b"q\n")
        proc.stdin.flush()
        proc.stdin.close()
    except (BrokenPipeError, OSError):
        pass
    try:
        proc.wait(timeout=20)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()
    if proc.returncode != 0:
        err = proc.stderr.read().decode("utf-8", errors="replace").strip()
        if err:
            print(f"ffmpeg: {err}")


def cmd_record(args):
    """Record the controller voice (local, audio/_controller/)."""
    require_ffmpeg()
    if args.list:
        proc = subprocess.run(
            ["ffmpeg", "-f", "avfoundation", "-list_devices", "true", "-i", ""],
            capture_output=True, text=True)
        print((proc.stderr or proc.stdout).strip())
        return
    CONTROLLER_DIR.mkdir(parents=True, exist_ok=True)
    for script, turn, prev in controller_turns():
        index = turn.get("index")
        out = CONTROLLER_DIR / f"{script}_{index}.wav"
        print(f"\n=== {script} — turn {index} ===")
        if prev:
            print(f"Context ({prev.get('speaker')}): {prev.get('text', '')}")
        print(f"Say ({turn.get('speaker')}): {turn.get('text', '')}")
        while True:
            input("Press Enter to start…")
            record_controller(args.mic, out)
            if not out.exists() or out.stat().st_size == 0:
                print("ERROR: empty or missing recording — allow microphone "
                      "access for the terminal in System Settings > "
                      "Privacy & Security > Microphone.")
            else:
                print(f"Duration: {ffprobe_duration(out):.2f} s")
            choice = input("r + Enter to redo, Enter to continue: ")
            if not choice.strip().lower().startswith("r"):
                break


def main():
    parser = argparse.ArgumentParser(
        description="ElevenLabs voices for the demo radio calls.",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser(
        "compare",
        help="Generate audio/_compare/ (model + voice comparison) and index.html",
    )
    p.add_argument("--force", action="store_true",
                   help="Regenerate files even if present")
    p = sub.add_parser(
        "generate",
        help="Generate final voices audio/<script>/<NN>.mp3 via ElevenLabs + ffmpeg",
    )
    p.add_argument("--tempo", type=float, default=None,
                   help="atempo factor (default: per-character tempo in voices.json)")
    p.add_argument("--force", action="store_true",
                   help="Re-download raws even if they exist")
    p = sub.add_parser(
        "tempo",
        help="Produce audio/_compare/tempo.html (×1.00 to ×1.20 variants)",
    )
    p.add_argument("--force", action="store_true",
                   help="Re-download raws even if they exist")
    p = sub.add_parser(
        "verify",
        help="Check finals via Gladia transcription (WER)",
    )
    p.add_argument("--no-rules", action="store_true",
                   help="Payload without gladia.json custom_* rules")
    sub.add_parser(
        "listen",
        help="Write audio/_compare/listen.html (no network calls)",
    )
    p = sub.add_parser(
        "record",
        help="Record the controller voice (local, audio/_controller/)",
    )
    p.add_argument("--mic", type=int, default=0,
                   help="avfoundation audio device index (default: 0)")
    p.add_argument("--list", action="store_true",
                   help="List audio devices and quit")
    args = parser.parse_args()
    if args.command == "compare":
        cmd_compare(args)
    elif args.command == "generate":
        cmd_generate(args)
    elif args.command == "tempo":
        cmd_tempo(args)
    elif args.command == "verify":
        cmd_verify(args)
    elif args.command == "listen":
        cmd_listen(args)
    elif args.command == "record":
        cmd_record(args)


if __name__ == "__main__":
    main()
