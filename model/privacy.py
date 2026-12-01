"""
Remove personal info from user messages before they're saved.

Shared chats are stored for training, so anything that identifies a person
gets replaced with a placeholder like [email] or [phone]. The review tool
skips any message that still has a placeholder in it, so scrubbed messages
never end up in training data.

This catches the common cases (emails, phone numbers, links, handles, long
numbers, "my name is ..."). It can't catch everything, which is one reason
every example is reviewed by a person before training.

Run `python -m model.privacy` to test it.
"""

import re


PATTERNS = [
    ("[email]", re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")),
    ("[link]", re.compile(r"\b(?:https?://|www\.)\S+|\b[\w-]+\.(?:com|net|org|io|co|me|ly|gg)(?:/\S*)?\b", re.I)),
    ("[handle]", re.compile(r"(?<!\w)@\w{2,}")),
    # Card numbers, IDs, phone numbers: 7+ digits, maybe split by spaces/dashes/dots
    ("[number]", re.compile(r"(?<!\w)\+?\d(?:[\d\s().-]{5,}\d)(?!\w)")),
]

# "my name is Alex", "I'm called Alex", "call me Alex"
NAME = re.compile(
    r"\b(my name is|my name's|i am called|i'm called|call me|this is)\s+([A-Za-z][\w'-]*)",
    re.I,
)

# Words after "this is" / "call me" that aren't names
NOT_NAMES = {
    "a", "an", "the", "so", "very", "really", "too", "not", "it", "my", "your",
    "fun", "hard", "boring", "crazy", "fine", "good", "bad", "great", "weird",
    "funny", "true", "real", "what", "how", "why", "when", "maybe", "later",
}

PLACEHOLDER = re.compile(r"\[(email|link|handle|number|name)\]")


def scrub(text):
    """Return text with personal info replaced by placeholders."""

    for placeholder, pattern in PATTERNS:
        text = pattern.sub(placeholder, text)

    def replace_name(m):
        if m.group(2).lower() in NOT_NAMES:
            return m.group(0)
        return f"{m.group(1)} [name]"

    return NAME.sub(replace_name, text)


def has_personal_info(text):
    return bool(PLACEHOLDER.search(text))


if __name__ == "__main__":

    import sys

    sys.stdout.reconfigure(encoding="utf-8")

    SHOULD_SCRUB = {
        "email me at alex.kim@gmail.com": "email me at [email]",
        "my number is 010-1234-5678": "my number is [number]",
        "call +1 (555) 123-4567 pls": "call [number] pls",
        "check www.mysite.com/page": "check [link]",
        "go to https://example.org/x?y=1 now": "go to [link] now",
        "follow me @coolkid99": "follow me [handle]",
        "my name is Minji": "my name is [name]",
        "hi, call me Sam": "hi, call me [name]",
        "card 4111 1111 1111 1111": "card [number]",
    }

    SHOULD_KEEP = [
        "i have 2 exams tomorrow",
        "i got 95 on my test",
        "this is so boring",
        "call me later",
        "it's 3:30 pm",
        "I was born in 2005",
        "my score was 1200",
    ]

    failed = 0

    for text, expected in SHOULD_SCRUB.items():
        got = scrub(text)
        if got != expected:
            failed += 1
            print(f"FAIL scrub: {text!r} -> {got!r} (expected {expected!r})")

    for text in SHOULD_KEEP:
        got = scrub(text)
        if got != text:
            failed += 1
            print(f"FAIL keep: {text!r} -> {got!r}")

    total = len(SHOULD_SCRUB) + len(SHOULD_KEEP)
    print(f"{total - failed} passed, {failed} failed")
