"""
Turn public chat datasets into extra training data (data/public_chat.txt).

    python data/import_public_data.py              download (once) and convert
    python data/import_public_data.py --share 0.3  public data = 30% of training text

Sources (all allow commercial use; see data/public/NOTICE.md for credits):

    Synthetic-Persona-Chat (Google, CC BY 4.0)     casual two-person small talk
    OpenAssistant OASST2 (Apache 2.0)              human-written Q&A, English only
    Databricks Dolly 15k (CC BY-SA 3.0)            short everyday questions

The bot is for English learners and has a 128-token window, so most of this
data is thrown away on purpose. A line is kept only if it is:
  - short (bot lines up to 30 words, user lines up to 30),
  - easy English: almost every word already appears in our own data,
  - safe: no blocked words, nothing the safety filter flags, no emoji,
  - in character: no "as an AI", no placeholders like [name], and no bot
    lines claiming a human life (a job, kids, an age, a home town).

Raw downloads go to data/public/raw/ (git-ignored). After this, rebuild nothing:
model/dataset.py picks up data/public_chat.txt automatically. Retrain with
`python -m model.train`.
"""

import argparse
import csv
import gzip
import json
import random
import re
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from model.learn import BLOCKED          # noqa: E402
from model.plain_english import expand   # noqa: E402
from model.safety import safety_reply    # noqa: E402


DATA_DIR = ROOT / "data"
RAW_DIR = DATA_DIR / "public" / "raw"
OUTPUT_PATH = DATA_DIR / "public_chat.txt"
OWN_DATA = [DATA_DIR / "chat.txt", DATA_DIR / "friend_chat.json"]

HF = "https://huggingface.co/datasets"
FILES = {
    "persona_train": f"{HF}/google/Synthetic-Persona-Chat/resolve/main/data/Synthetic-Persona-Chat_train.csv",
    "persona_new": f"{HF}/google/Synthetic-Persona-Chat/resolve/main/data/New-Persona-New-Conversations.csv",
    "oasst": f"{HF}/OpenAssistant/oasst2/resolve/main/2023-11-05_oasst2_ready.messages.jsonl.gz",
    "dolly": f"{HF}/databricks/databricks-dolly-15k/resolve/main/databricks-dolly-15k.jsonl",
}

MAX_WORDS = 30
MIN_KNOWN = 0.92          # share of words that must already be in our own data
MAX_UNKNOWN = 1           # and at most this many new words per line
MAX_PAIRS = 4             # turns per conversation chunk (fits the 128-token window)

# Bot lines that make it sound like a person with a real life, or an AI assistant
HUMAN_CLAIM = re.compile(
    r"\b(i'm|i am) \d+\b|\byears old\b|"
    r"\bmy (wife|husband|kids?|children|son|daughter|boyfriend|girlfriend|job|boss|"
    r"coworkers?|parents|mom|dad|mother|father|brother|sister|dog|cat|house|apartment|car)\b|"
    r"\bi (work|worked) (as|at|in|for)\b|\bi'm (a|an) [a-z]+ (at|in|for)\b|"
    r"\bi (live|grew up|was born) in\b|\bi'm (from|married|single|retired|pregnant)\b",
    re.I,
)
AI_TALK = re.compile(
    r"\b(as an ai|ai language model|language model|open ?assistant|chatgpt|openai|"
    r"i am an ai|i'm an ai|assistant)\b",
    re.I,
)
EMOJI = re.compile("[\U0001F000-\U0001FAFF☀-➿⬀-⯿️‍]")
WORD = re.compile(r"[a-z']+")


# -------------------------
# Download
# -------------------------

def download(name):
    url = FILES[name]
    path = RAW_DIR / url.rsplit("/", 1)[-1]
    if path.exists() and path.stat().st_size > 0:
        return path
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    print(f"Downloading {path.name}...")
    tmp = path.with_suffix(path.suffix + ".part")
    urllib.request.urlretrieve(url, tmp)
    tmp.replace(path)
    return path


# -------------------------
# Filters
# -------------------------

def own_vocabulary():
    words = set()
    for path in OWN_DATA:
        words |= set(WORD.findall(path.read_text(encoding="utf-8").lower()))
    return words


def clean(text):
    text = EMOJI.sub("", text)
    return " ".join(text.split())


class Filter:

    def __init__(self, vocabulary):
        self.vocabulary = vocabulary
        self.dropped = {}

    def ok(self, text, bot):
        reason = self.reason(text, bot)
        if reason:
            self.dropped[reason] = self.dropped.get(reason, 0) + 1
        return reason is None

    def reason(self, text, bot):
        words = WORD.findall(text.lower())
        if not words or len(text.split()) > MAX_WORDS:
            return "length"
        if "[" in text or "<" in text or "http" in text or "\\" in text:
            return "placeholder/markup"
        if BLOCKED.search(text) or safety_reply(text) is not None:
            return "unsafe"
        if AI_TALK.search(text):
            return "AI talk"
        if bot and HUMAN_CLAIM.search(text):
            return "human claim"
        unknown = [w for w in words if w not in self.vocabulary and w.strip("'") not in self.vocabulary]
        if len(unknown) > MAX_UNKNOWN or 1 - len(unknown) / len(words) < MIN_KNOWN:
            return "hard words"
        return None


# -------------------------
# Readers: each yields conversations as lists of (user, bot) pairs
# -------------------------

def chunks(lines, f):
    """Split alternating lines into (user, bot) chunks that pass the filter.
    A line that fails ends the current chunk."""
    pairs = []
    for i in range(0, len(lines) - 1, 2):
        user, bot = clean(lines[i]), clean(lines[i + 1])
        if f.ok(user, bot=False) and f.ok(bot, bot=True):
            pairs.append((user, bot))
            if len(pairs) == MAX_PAIRS:
                yield pairs
                pairs = []
        else:
            if pairs:
                yield pairs
            pairs = []
    if pairs:
        yield pairs


def read_persona(f):
    csv.field_size_limit(10 ** 8)
    for name in ("persona_train", "persona_new"):
        with open(download(name), encoding="utf-8", newline="") as fh:
            for row in csv.DictReader(fh):
                text = row.get("Best Generated Conversation") or ""
                lines = [re.sub(r"^User [12]:\s*", "", l).strip()
                         for l in text.splitlines() if re.match(r"^User [12]:", l)]
                # Use the chat both ways: user 1 as the user, then user 2 as the user
                yield from chunks(lines, f)
                yield from chunks(lines[1:], f)


def read_oasst(f):
    messages = {}
    with gzip.open(download("oasst"), "rt", encoding="utf-8") as fh:
        for line in fh:
            m = json.loads(line)
            if m.get("lang") == "en" and not m.get("deleted") and m.get("review_result") is not False:
                messages[m["message_id"]] = m

    for m in messages.values():
        if m["role"] != "assistant" or m.get("rank") not in (0, None):
            continue
        parent = messages.get(m["parent_id"])
        if not parent or parent["role"] != "prompter":
            continue
        if "\n" in m["text"].strip() or "\n" in parent["text"].strip():
            continue   # lists, code, essays
        user, bot = clean(parent["text"]), clean(m["text"])
        if f.ok(user, bot=False) and f.ok(bot, bot=True):
            yield [(user, bot)]


def read_dolly(f):
    with open(download("dolly"), encoding="utf-8") as fh:
        for line in fh:
            d = json.loads(line)
            if d["category"] not in ("open_qa", "general_qa", "brainstorming") or d["context"].strip():
                continue
            if "\n" in d["response"].strip():
                continue
            user, bot = clean(d["instruction"]), clean(d["response"])
            if f.ok(user, bot=False) and f.ok(bot, bot=True):
                yield [(user, bot)]


READERS = {"persona": read_persona, "oasst": read_oasst, "dolly": read_dolly}

# Within the public share: mostly casual chat, a little Q&A
MIX = {"persona": 0.75, "oasst": 0.15, "dolly": 0.10}


# -------------------------
# Main
# -------------------------

def to_text(conversation):
    return "".join(f"User: {u}\nBot: {expand(b)}\n" for u, b in conversation)


def main():
    sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(description="Convert public datasets into training data")
    parser.add_argument("--share", type=float, default=0.3,
                        help="public data as a share of all training text (default 0.3)")
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args()

    rng = random.Random(args.seed)
    own_chars = (DATA_DIR / "chat.txt").stat().st_size + (DATA_DIR / "training.txt").stat().st_size
    budget = int(own_chars * args.share / (1 - args.share))

    f = Filter(own_vocabulary())
    output = []

    for name, reader in READERS.items():
        conversations = [to_text(c) for c in reader(f)]
        conversations = list(dict.fromkeys(conversations))   # drop exact duplicates
        rng.shuffle(conversations)

        limit = int(budget * MIX[name])
        picked, size = [], 0
        for text in conversations:
            if size >= limit:
                break
            picked.append(text)
            size += len(text)

        print(f"{name:8} kept {len(conversations):6} chunks, using {len(picked):6} ({size / 1024:.0f} KB)")
        output.extend(picked)

    rng.shuffle(output)
    OUTPUT_PATH.write_text("\n".join(output), encoding="utf-8")

    print("\nLines dropped by reason:", ", ".join(f"{k} {v}" for k, v in sorted(f.dropped.items(), key=lambda x: -x[1])))
    print(f"Wrote {len(output)} conversations ({OUTPUT_PATH.stat().st_size / 1024:.0f} KB) to {OUTPUT_PATH}")
    print("Retrain to use it: python -m model.train")


if __name__ == "__main__":
    main()
