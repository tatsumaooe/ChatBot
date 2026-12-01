"""
Spell out chat abbreviations in the bot's replies.

Most users are English learners, so the bot writes "for real" instead of
"fr" and "a win" instead of "a W". Users can still type abbreviations; this
only changes what the bot says.

Slang lessons are the exception: in "'ngl' means not gonna lie", the term in
quotes is what's being taught, so any word that appears in quotes in the same
line is left alone.

Used by data/build_chat_data.py, data/import_public_data.py, the review tool
and the slang-of-the-day card. Run `python -m model.plain_english` to test it.
"""

import re


# Lowercase abbreviations, matched as whole words in any case
WORDS = {
    "fr": "for real",
    "frfr": "for real",
    "ngl": "honestly",
    "tbh": "to be honest",
    "rn": "right now",
    "idk": "I don't know",
    "imo": "I think",
    "imho": "I think",
    "btw": "by the way",
    "bc": "because",
    "cuz": "because",
    "coz": "because",
    "omg": "oh my gosh",
    "lol": "haha",
    "lmao": "haha",
    "lmfao": "haha",
    "rofl": "haha",
    "pls": "please",
    "plz": "please",
    "thx": "thanks",
    "ty": "thank you",
    "u": "you",
    "ur": "your",
    "jk": "just kidding",
    "nvm": "never mind",
    "ikr": "I know, right",
    "smh": "seriously",
    "tfw": "that feeling when",
    "irl": "in real life",
    "afk": "away",
    "brb": "be right back",
    "ttyl": "talk to you later",
    "cya": "see you",
    "hbd": "happy birthday",
    "dm": "message",
    "dms": "messages",
    "fyi": "just so you know",
    "asap": "as soon as possible",
    "aka": "also called",
    "gg": "good game",
    "yolo": "you only live once",
    "fomo": "fear of missing out",
    "bff": "best friend",
    "aight": "alright",
    "tho": "though",
    "gimme": "give me",
    "y'all": "you all",
    "ya": "you",
}

# Uppercase-only slang: "a big W", "took an L", "you're the GOAT".
# Each rule has the slang term it replaces, so lessons about it are skipped.
PHRASES = [
    ("w", re.compile(r"\b(an?|[Bb]ig|huge|massive|major|total|another|the) W\b"),
     lambda m: f"{_article(m.group(1), 'win')} win"),
    ("l", re.compile(r"\b(an?|[Bb]ig|huge|massive|major|total|another|the) L\b"),
     lambda m: f"{_article(m.group(1), 'loss')} loss"),
    ("w", re.compile(r"(?<![\w'])W(?![\w'])"), lambda m: "a win"),
    ("l", re.compile(r"(?<![\w'])L(?![\w'])"), lambda m: "a loss"),
    ("goat", re.compile(r"\b(the|a|an) GOAT\b", re.I), lambda m: "the best"),
    ("goat", re.compile(r"\bGOAT\b"), lambda m: "the best"),
]

WORD_PATTERN = re.compile(
    r"(?<![\w'])(" + "|".join(sorted(map(re.escape, WORDS), key=len, reverse=True)) + r")(?![\w'])",
    re.I,
)

QUOTED = re.compile(r"'([^']{1,40})'")


def _article(word, noun):
    """'an L' -> 'a loss', 'big W' -> 'big win'."""
    if word.lower() in ("a", "an"):
        return "an" if noun[0] in "aeiou" else "a"
    return word


def _match_case(original, replacement):
    if original[0].isupper() and replacement[0].islower():
        return replacement[0].upper() + replacement[1:]
    return replacement


def expand(text, keep=()):
    """Spell out abbreviations. Words in `keep`, or quoted in the text, stay."""

    protected = {k.lower() for k in keep}
    protected |= {q.lower() for q in QUOTED.findall(text)}

    def word(m):
        found = m.group(1)
        if found.lower() in protected:
            return found
        # "U" alone at the start is usually the letter in "U-turn" etc.
        if found == "U" and m.end() < len(text) and text[m.end()] == "-":
            return found
        return _match_case(found, WORDS[found.lower()])

    text = WORD_PATTERN.sub(word, text)

    for term, pattern, replace in PHRASES:
        if term not in protected:
            text = pattern.sub(replace, text)

    return text


if __name__ == "__main__":

    import sys

    sys.stdout.reconfigure(encoding="utf-8")

    CASES = {
        "That's a big W, fr.": "That's a big win, for real.",
        "Oof, that's an L. But not forever.": "Oof, that's a loss. But not forever.",
        "lol same": "haha same",
        "Lol, your pet is funny.": "Haha, your pet is funny.",
        "Do it asap, bestie.": "Do it as soon as possible, bestie.",
        "You're the GOAT.": "You're the best.",
        "Aight, I'm out.": "Alright, I'm out.",
        "ngl that's cool tbh": "honestly that's cool to be honest",
        "idk, what do u think?": "I don't know, what do you think?",
        "Easy one. 'ngl' means not gonna lie. ngl, this pizza is fire.":
            "Easy one. 'ngl' means not gonna lie. ngl, this pizza is fire.",
        "Slang of the day: 'W'. It means a win. That test was a W.":
            "Slang of the day: 'W'. It means a win. That test was a W.",
        "Big W, movie time is the best.": "Big win, movie time is the best.",
        "W": "a win",
        "Love that, no cap.": "Love that, no cap.",
        "I watched TV with Will.": "I watched TV with Will.",
        "See ya later!": "See you later!",
    }

    failed = 0
    for text, expected in CASES.items():
        got = expand(text)
        if got != expected:
            failed += 1
            print(f"FAIL: {text!r}\n   got      {got!r}\n   expected {expected!r}")
    print(f"{len(CASES) - failed} passed, {failed} failed")
