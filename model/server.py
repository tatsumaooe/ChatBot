"""
Web chat server for ChatBot.

Run from the project root:

    python -m model.server            # then open http://localhost:8000
    python -m model.server --open     # also opens your browser
    python -m model.server --host 0.0.0.0 --port 8080   # reachable on your network

Uses only the Python standard library (no Flask etc. needed).
"""

import argparse
import datetime
import json
import re
import threading
import webbrowser
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from model import feedback_store
from model.chat import respond
from model.plain_english import expand


ROOT_DIR = Path(__file__).resolve().parent.parent
WEB_DIR = ROOT_DIR / "web"
SLANG_PATH = ROOT_DIR / "data" / "slang.json"

MAX_MESSAGE_CHARS = 500
MAX_HISTORY_PAIRS = 3
MAX_BODY_BYTES = 20_000

FALLBACK_REPLY = "Hmm, my brain lagged for a sec. Say that again?"

# Ids from the page: chats get a random id from the browser, replies get one
# from the server. Anything else is rejected before it touches the logs.
CHAT_ID = re.compile(r"^[a-z0-9]{6,40}$")
TURN_ID = re.compile(r"^[0-9a-f]{32}$")

# Generate one reply at a time: on a CPU, running several generations
# in parallel only slows all of them down
model_lock = threading.Lock()


def load_slang():
    try:
        terms = json.loads(SLANG_PATH.read_text(encoding="utf-8"))
        return [t for t in terms if t.get("term") and t.get("meaning")]
    except (OSError, ValueError):
        return []


SLANG = load_slang()


def slang_of_the_day():
    """Same term for everyone all day, a new one tomorrow."""
    if not SLANG:
        return None
    term = SLANG[datetime.date.today().toordinal() * 7919 % len(SLANG)]
    # Spell out other abbreviations, but keep the term being taught
    keep = [term["term"], *term.get("aliases", [])]
    return {
        "term": term["term"],
        "meaning": expand(term["meaning"], keep=keep),
        "example": expand(term.get("example", ""), keep=keep),
    }


class ChatHandler(SimpleHTTPRequestHandler):

    # Windows can map .js to text/plain in the registry; be explicit
    extensions_map = {
        **SimpleHTTPRequestHandler.extensions_map,
        ".js": "text/javascript",
        ".css": "text/css",
        ".html": "text/html",
        ".svg": "image/svg+xml",
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(WEB_DIR), **kwargs)

    def do_GET(self):

        if self.path == "/api/slang-of-the-day":
            self.send_json({"slang": slang_of_the_day()})
            return

        super().do_GET()

    def do_POST(self):

        routes = {
            "/api/chat": self.handle_chat,
            "/api/feedback": self.handle_feedback,
            "/api/forget": self.handle_forget,
        }

        handler = routes.get(self.path)

        if handler is None:
            self.send_error(HTTPStatus.NOT_FOUND)
            return

        try:
            length = int(self.headers.get("Content-Length", 0))

            if length <= 0 or length > MAX_BODY_BYTES:
                raise ValueError("bad length")

            body = json.loads(self.rfile.read(length))

            if not isinstance(body, dict):
                raise ValueError("not an object")

            handler(body)

        except (ValueError, TypeError, AttributeError, KeyError):
            self.send_json({"error": "Invalid request"}, HTTPStatus.BAD_REQUEST)

    def handle_chat(self, body):

        message = str(body.get("message", "")).strip()[:MAX_MESSAGE_CHARS]

        history = [
            (str(user)[:MAX_MESSAGE_CHARS], str(bot)[:MAX_MESSAGE_CHARS])
            for user, bot in list(body.get("history", []))[-MAX_HISTORY_PAIRS:]
        ]

        # English coach on unless the page turns it off
        coach = body.get("coach", True) is not False

        # Only save the chat if the user opted in on the page
        chat_id = str(body.get("chat", ""))
        share = body.get("share") is True and bool(CHAT_ID.match(chat_id))
        retry_of = body.get("retry_of")
        if retry_of is not None and not TURN_ID.match(str(retry_of)):
            retry_of = None

        if not message:
            self.send_json({"error": "Message is empty"}, HTTPStatus.BAD_REQUEST)
            return

        with model_lock:
            result = respond(message, history, coach=coach)

        reply = result["reply"] or FALLBACK_REPLY
        turn_id = feedback_store.new_turn_id()

        # Crisis messages are never saved, even when sharing is on
        if share and not result["safety"]:
            feedback_store.log_turn(
                turn_id, chat_id, message, result["understood"],
                reply, history, retry_of=retry_of,
            )

        self.send_json({
            "id": turn_id,
            "reply": reply,
            "fix": result["fix"],
        })

    def handle_feedback(self, body):

        turn_id = str(body.get("id", ""))
        chat_id = str(body.get("chat", ""))
        kind = body.get("kind")

        if not TURN_ID.match(turn_id) or not CHAT_ID.match(chat_id):
            raise ValueError("bad id")

        if kind not in feedback_store.EVENT_KINDS:
            raise ValueError("bad kind")

        feedback_store.log_event(turn_id, chat_id, kind, on=body.get("on", True) is not False)
        self.send_json({"ok": True})

    def handle_forget(self, body):

        chat_id = str(body.get("chat", ""))

        if not CHAT_ID.match(chat_id):
            raise ValueError("bad id")

        removed = feedback_store.forget_chat(chat_id)
        self.send_json({"ok": True, "removed": removed})

    def send_json(self, data, status=HTTPStatus.OK):

        payload = json.dumps(data).encode("utf-8")

        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(payload)


def main():

    parser = argparse.ArgumentParser(description="ChatBot web server")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--open", action="store_true", help="open the chat in your browser")
    args = parser.parse_args()

    server = ThreadingHTTPServer((args.host, args.port), ChatHandler)

    url = f"http://localhost:{args.port}"

    print(f"\nChatBot is running at {url}  (press Ctrl+C to stop)\n")

    if args.open:
        webbrowser.open(url)

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping server.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
