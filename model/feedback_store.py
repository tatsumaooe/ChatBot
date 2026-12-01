"""
Save shared chats and reply feedback for later training.

Files go in data/feedback/ (git-ignored, never commit them):

    turns-YYYY-MM-DD.jsonl    one line per bot reply the user agreed to share
    events-YYYY-MM-DD.jsonl   feedback on those replies (funny, bad, retry)

Nothing is written unless the user opted in on the chat page. Messages are
scrubbed of personal info first (model/privacy.py), crisis messages are never
saved, and no IP address or account info is stored. A chat is only linked by
a random id the browser makes, so "delete chat" can remove it here too.

`python -m model.learn` reads these files.
"""

import datetime
import json
import os
import threading
import uuid
from pathlib import Path

from model.privacy import scrub


# CHATBOT_FEEDBACK_DIR lets tests write somewhere else
FEEDBACK_DIR = Path(
    os.environ.get("CHATBOT_FEEDBACK_DIR")
    or Path(__file__).resolve().parent.parent / "data" / "feedback"
)

EVENT_KINDS = {"funny", "bad", "retry"}

_lock = threading.Lock()


def _append(prefix, record):
    FEEDBACK_DIR.mkdir(parents=True, exist_ok=True)
    path = FEEDBACK_DIR / f"{prefix}-{datetime.date.today().isoformat()}.jsonl"
    line = json.dumps(record, ensure_ascii=False) + "\n"
    with _lock, open(path, "a", encoding="utf-8") as f:
        f.write(line)


def _now():
    return datetime.datetime.now().isoformat(timespec="seconds")


def new_turn_id():
    return uuid.uuid4().hex


def log_turn(turn_id, chat_id, message, understood, reply, history, retry_of=None):
    """Save one exchange. `understood` is the grammar-corrected message."""
    _append("turns", {
        "id": turn_id,
        "chat": chat_id,
        "time": _now(),
        "user": scrub(message),
        "understood": scrub(understood),
        "bot": reply,
        "history": [[scrub(u), b] for u, b in history],
        "retry_of": retry_of,
    })


def log_event(turn_id, chat_id, kind, on=True):
    """Save feedback on a reply. on=False means the user took it back."""
    if kind not in EVENT_KINDS:
        raise ValueError(f"unknown feedback: {kind}")
    _append("events", {
        "id": turn_id,
        "chat": chat_id,
        "time": _now(),
        "kind": kind,
        "on": bool(on),
    })


def forget_chat(chat_id):
    """Remove every saved line from one chat (user deleted it). Returns lines removed."""
    if not FEEDBACK_DIR.exists():
        return 0

    removed = 0

    with _lock:
        for path in FEEDBACK_DIR.glob("*.jsonl"):
            if path.name.startswith("review"):
                continue
            kept = []
            lines = path.read_text(encoding="utf-8").splitlines()
            for line in lines:
                try:
                    same = json.loads(line).get("chat") == chat_id
                except ValueError:
                    same = False
                if same:
                    removed += 1
                else:
                    kept.append(line)
            if len(kept) != len(lines):
                path.write_text("".join(l + "\n" for l in kept), encoding="utf-8")

    return removed


def read_jsonl(prefix):
    """All records from files starting with `prefix`, oldest file first."""
    records = []
    if not FEEDBACK_DIR.exists():
        return records
    for path in sorted(FEEDBACK_DIR.glob(f"{prefix}-*.jsonl")):
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                records.append(json.loads(line))
            except ValueError:
                continue   # half-written line from a crash
    return records
