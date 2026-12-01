"""
Turn shared user chats into new training examples.

    python -m model.learn stats            what users shared and how replies did
    python -m model.learn review           approve, rewrite or skip examples
    python -m model.learn review --all     also go through replies nobody rated
    python -m model.learn purge --days 90  delete raw chat logs older than 90 days

Approved examples go to data/learned.json. Then teach them to the model:

    python -m model.finetune

How replies are picked for review:
  - "bad": the user pressed "Bad reply" or "Try again". If the reply they got
    after "Try again" wasn't rejected too, it's offered as the better answer.
  - "good": the user pressed "Haha".
Messages that hit the safety filter, still contain scrubbed personal info, use
blocked words or are very long are skipped automatically. Nothing reaches
training without a person approving it here.
"""

import argparse
import collections
import datetime
import json
import re
import sys
from pathlib import Path

from model.feedback_store import FEEDBACK_DIR, read_jsonl
from model.plain_english import expand
from model.privacy import has_personal_info
from model.safety import safety_reply


ROOT_DIR = Path(__file__).resolve().parent.parent
LEARNED_PATH = ROOT_DIR / "data" / "learned.json"
DECISIONS_PATH = FEEDBACK_DIR / "review-decisions.jsonl"

MAX_CHARS = 200

# Words that should never go into training data, on either side.
# Add to this list for every market you launch in.
BLOCKED = re.compile(
    r"\b("
    r"fuck\w*|shit\w*|bitch\w*|asshole\w*|bastard\w*|dick|dicks|cock\w*|pussy|cunt\w*|"
    r"whore\w*|slut\w*|porn\w*|sex|sexy|nude\w*|naked|horny|boobs?|penis|vagina|"
    r"cocaine|heroin|meth|weed|marijuana|drunk|vape|"
    r"nazi\w*|hitler|terroris\w*|bomb\w*|shoot\w*|gun|guns|rape\w*|suicid\w*|"
    r"retard\w*|idiot|stupid|dumb|ugly|fat|loser"
    r")\b",
    re.I,
)

EMOJI = re.compile("[\U0001F000-\U0001FAFF☀-➿⬀-⯿️‍]")


# -------------------------
# Loading
# -------------------------

def load_learned():
    try:
        return json.loads(LEARNED_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def save_learned(items):
    LEARNED_PATH.write_text(
        json.dumps(items, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
    )


def load_decisions():
    decided = {}
    if DECISIONS_PATH.exists():
        for line in DECISIONS_PATH.read_text(encoding="utf-8").splitlines():
            try:
                record = json.loads(line)
                decided[record["id"]] = record["decision"]
            except (ValueError, KeyError):
                continue
    return decided


def save_decision(turn_id, decision):
    FEEDBACK_DIR.mkdir(parents=True, exist_ok=True)
    with open(DECISIONS_PATH, "a", encoding="utf-8") as f:
        f.write(json.dumps({
            "id": turn_id,
            "decision": decision,
            "time": datetime.datetime.now().isoformat(timespec="seconds"),
        }) + "\n")


def normalize(text):
    return " ".join(re.sub(r"[^\w\s']", " ", text.lower()).split())


def load_turns():
    """Every shared reply with its feedback: {id: turn} with turn["signals"]."""

    turns = {t["id"]: dict(t, signals=set(), retried_by=[]) for t in read_jsonl("turns")}

    # Latest event of each kind wins (users can take back a "Haha")
    state = {}
    for event in read_jsonl("events"):
        state[(event["id"], event["kind"])] = event.get("on", True)

    for (turn_id, kind), on in state.items():
        if on and turn_id in turns:
            turns[turn_id]["signals"].add(kind)

    for turn in turns.values():
        parent = turns.get(turn.get("retry_of"))
        if parent:
            parent["signals"].add("retry")
            parent["retried_by"].append(turn)

    return turns


def label(turn):
    signals = turn["signals"]
    if signals & {"bad", "retry"} and "funny" not in signals:
        return "bad"
    if "funny" in signals:
        return "good"
    return "unrated"


def skip_reason(text):
    if not text or len(text) > MAX_CHARS:
        return "too long or empty"
    if has_personal_info(text):
        return "personal info"
    if safety_reply(text) is not None:
        return "safety"
    if BLOCKED.search(text):
        return "blocked word"
    return None


def better_reply(turn):
    """The reply the user got after "Try again", if they didn't reject it too."""
    for child in turn["retried_by"]:
        if not child["signals"] & {"bad", "retry"} and not skip_reason(child["bot"]):
            return child["bot"]
    return None


def candidates(include_unrated=False):
    turns = load_turns()
    decided = load_decisions()
    known = {normalize(item["user"]) for item in load_learned()}

    order = {"bad": 0, "good": 1, "unrated": 2}
    queue = []
    seen = set()

    for turn in sorted(turns.values(), key=lambda t: t["time"]):
        kind = label(turn)
        if kind == "unrated" and not include_unrated:
            continue
        if turn["id"] in decided:
            continue
        if turn.get("retry_of") in turns and kind != "good":
            continue   # a "Try again" reply is judged through its parent
        if skip_reason(turn["understood"]):
            continue
        key = normalize(turn["understood"])
        if key in known or key in seen:
            continue
        seen.add(key)

        proposed = better_reply(turn) if kind == "bad" else turn["bot"]
        if proposed and skip_reason(proposed):
            proposed = None

        queue.append(dict(turn, kind=kind, proposed=proposed))

    queue.sort(key=lambda t: order[t["kind"]])
    return queue


# -------------------------
# Commands
# -------------------------

def cmd_stats(args):
    turns = load_turns()
    if not turns:
        print("No shared chats yet. Users need to turn on sharing in the chat page.")
        return

    labels = collections.Counter(label(t) for t in turns.values())
    chats = {t["chat"] for t in turns.values()}
    retried = sum(1 for t in turns.values() if "retry" in t["signals"])

    print(f"Shared replies:  {len(turns)} from {len(chats)} chats")
    print(f"Marked funny:    {labels['good']}")
    print(f"Marked bad:      {labels['bad']}  (Try again pressed on {retried})")
    print(f"Not rated:       {labels['unrated']}")
    print(f"Waiting review:  {len(candidates())}")
    print(f"Learned so far:  {len(load_learned())} examples in {LEARNED_PATH.name}")

    bad = collections.Counter(
        normalize(t["understood"]) for t in turns.values() if label(t) == "bad"
    )
    if bad:
        print("\nMessages the bot handles worst:")
        for text, count in bad.most_common(10):
            print(f"  {count:3}x  {text}")


def ask(prompt, choices):
    while True:
        answer = input(prompt).strip().lower()[:1]
        if answer in choices:
            return answer
        print(f"  Type one of: {', '.join(choices)}")


def read_reply():
    while True:
        text = " ".join(EMOJI.sub("", input("  Better reply: ")).split())
        if not text:
            return None
        problem = skip_reason(text)
        if problem:
            print(f"  Can't use that ({problem}). Try again, or press Enter to skip.")
            continue
        return text


def cmd_review(args):
    queue = candidates(include_unrated=args.all)
    if not queue:
        print("Nothing to review.")
        return

    learned = load_learned()
    added = 0

    print(f"{len(queue)} to review. Keep replies short, easy English, no emoji.\n")

    for n, turn in enumerate(queue, 1):
        print(f"[{n}/{len(queue)}] {turn['kind'].upper()}")
        if turn["history"]:
            u, b = turn["history"][-1]
            print(f"  (before)  User: {u}\n            Bot:  {b}")
        print(f"  User: {turn['understood']}")
        if turn["user"] != turn["understood"]:
            print(f"        (typed: {turn['user']})")
        print(f"  Bot:  {turn['bot']}")
        if turn["kind"] == "bad" and turn["proposed"]:
            print(f"  After Try again: {turn['proposed']}")

        options = "awsq" if turn["proposed"] else "wsq"
        menu = ("[a] accept " + ("that reply" if turn["kind"] == "bad" else "bot reply") + "  "
                if turn["proposed"] else "")
        choice = ask(f"  {menu}[w] write a better one  [s] skip  [q] quit > ", options)

        if choice == "q":
            break

        reply = None
        if choice == "a":
            reply = turn["proposed"]
        elif choice == "w":
            reply = read_reply()

        if reply:
            reply = expand(reply)   # no "fr" or "lol" in what the bot learns
            item = {
                "user": turn["understood"],
                "bot": reply,
                "added": datetime.date.today().isoformat(),
                "from": turn["id"],
            }
            if normalize(turn["user"]) != normalize(turn["understood"]):
                item["typed"] = turn["user"]
            learned.append(item)
            save_learned(learned)
            save_decision(turn["id"], "approved")
            added += 1
            print("  Saved.\n")
        else:
            save_decision(turn["id"], "skipped")
            print("  Skipped.\n")

    print(f"Added {added} examples ({len(learned)} total in {LEARNED_PATH.name}).")
    if added:
        print("Teach them to the model with:  python -m model.finetune")


def cmd_purge(args):
    if not FEEDBACK_DIR.exists():
        print("No logs.")
        return
    cutoff = datetime.date.today() - datetime.timedelta(days=args.days)
    removed = 0
    for path in FEEDBACK_DIR.glob("*-????-??-??.jsonl"):
        day = datetime.date.fromisoformat(path.stem[-10:])
        if day < cutoff:
            path.unlink()
            removed += 1
    print(f"Deleted {removed} log files older than {args.days} days.")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stdin.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(description="Learn from shared user chats")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("stats", help="summary of shared chats and feedback")

    review = sub.add_parser("review", help="approve examples for training")
    review.add_argument("--all", action="store_true", help="include unrated replies")

    purge = sub.add_parser("purge", help="delete old raw chat logs")
    purge.add_argument("--days", type=int, default=90)

    args = parser.parse_args()
    {"stats": cmd_stats, "review": cmd_review, "purge": cmd_purge}[args.command](args)


if __name__ == "__main__":
    main()
