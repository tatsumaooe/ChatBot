"""
Friendly grammar coach for English learners.

Finds common learner mistakes with hand-written rules, returns the corrected
sentence and short, simple explanations. The chat uses the corrected sentence
to reply, and shows the tip to the user.

Rules are deliberately careful: a wrong "correction" would teach the learner
something false, so each rule only fires when it is almost certainly right.
Casual chat style (lowercase "i", "u", "ur", missing final punctuation) is
NOT treated as a mistake.

Test it:  python -m model.grammar
"""

import random
import re


# -------------------------
# Word lists
# -------------------------

PAST = {
    "go": "went", "eat": "ate", "see": "saw", "watch": "watched",
    "play": "played", "have": "had", "buy": "bought", "make": "made",
    "take": "took", "come": "came", "meet": "met", "study": "studied",
    "work": "worked", "sleep": "slept", "visit": "visited", "do": "did",
    "get": "got", "feel": "felt", "cook": "cooked", "read": "read",
    "write": "wrote", "talk": "talked", "walk": "walked", "run": "ran",
    "drive": "drove", "find": "found", "lose": "lost", "win": "won",
    "forget": "forgot", "give": "gave", "tell": "told", "say": "said",
    "think": "thought", "listen": "listened", "call": "called",
    "finish": "finished", "start": "started", "try": "tried", "cry": "cried",
    "learn": "learned", "travel": "traveled", "stay": "stayed", "wake": "woke",
}

BASE_FROM_PAST = {past: base for base, past in PAST.items()}
BASE_FROM_PAST.update({"knew": "know", "bought": "buy", "brought": "bring",
                       "left": "leave", "sent": "send", "spent": "spend"})

THIRD_PERSON = {
    "go": "goes", "do": "does", "have": "has", "study": "studies",
    "watch": "watches", "try": "tries", "cry": "cries", "fix": "fixes",
    "miss": "misses", "wash": "washes", "finish": "finishes",
}
THIRD_PERSON_VERBS = [
    "go", "do", "have", "like", "want", "need", "say", "make", "know",
    "think", "work", "play", "live", "study", "watch", "eat", "come", "get",
    "love", "hate", "feel", "look", "take", "give", "try", "cry", "speak",
    "understand", "talk", "sleep", "drink", "write", "call", "help",
    "miss", "finish", "teach", "walk", "run", "sing", "dance", "cook",
]

ING = {
    "go": "going", "come": "coming", "eat": "eating", "work": "working",
    "study": "studying", "play": "playing", "watch": "watching",
    "sleep": "sleeping", "do": "doing", "make": "making", "cook": "cooking",
    "write": "writing", "learn": "learning",
    "run": "running", "walk": "walking", "drive": "driving",
    "wait": "waiting", "talk": "talking", "try": "trying",
    "listen": "listening", "travel": "traveling",
}
BASE_FROM_ING = {ing: base for base, ing in ING.items()}
BASE_FROM_ING.update({"understanding": "understand", "finding": "find",
                      "getting": "get", "focusing": "focus",
                      "thinking": "think", "stopping": "stop",
                      "doing": "do", "sleeping": "sleep"})

# He/she/it-type subjects that need "goes", "doesn't", "has"
SINGULAR_SUBJECT = (
    r"he|she|it|my (?:mom|dad|mother|father|boss|teacher|friend|brother|"
    r"sister|dog|cat|son|daughter|wife|husband)"
)

# Words that, right before "he/she/it", make the bare verb correct
# ("does she like", "let it go", "will he come", "make it work")
AUX_BEFORE_SUBJECT = {
    "do", "does", "did", "doesn't", "didn't", "don't", "will", "would",
    "won't", "can", "can't", "could", "couldn't", "should", "shouldn't",
    "must", "might", "may", "let", "make", "made", "help", "helped",
    "to", "watch", "see", "saw", "heard", "hear", "lets", "makes", "if",
}

FEELING_STEMS = [
    "bor", "interest", "excit", "confus", "tir", "disappoint",
    "embarrass", "surpris", "frighten", "exhaust", "amaz", "satisfi",
]

# "a" before these vowel words is correct ("a university", "a one-day trip")
A_BEFORE_VOWEL_OK = re.compile(r"^(uni|use|usu|uti|ure|uro|eu|one|once|ewe)", re.I)

# Uncountable nouns that learners often make plural
UNCOUNTABLE = ["homework", "information", "advice", "furniture",
               "equipment", "knowledge", "luggage", "baggage", "software"]


# -------------------------
# Rule engine
# -------------------------

def _match_case(original, replacement):
    """Keep a capital first letter if the original had one."""
    if original[:1].isupper():
        return replacement[:1].upper() + replacement[1:]
    return replacement


RULES = []


def rule(pattern, tip, flags=re.IGNORECASE):
    """Register a rule. The decorated function gets the match and returns
    the replacement text, or None to leave this match alone."""

    compiled = re.compile(pattern, flags)

    def register(func):
        RULES.append((compiled, func, tip))
        return func

    return register


def _word_before(match):
    before = match.string[:match.start()].rstrip().split()
    return before[-1].lower().strip(",.!?") if before else ""


# --- Questions ---

@rule(r"^what (?:means|mean) (.+?)\s*\??$",
      "In questions, use 'does': What does ___ mean?")
def _what_means(m):
    return f"what does {m.group(1)} mean?"


@rule(r"^(what|where|when|how|why|who) (i|you|we|they) (should|can|could|will|would)\b",
      "In questions, the helper verb comes first: What should I...?")
def _question_order(m):
    subject = "I" if m.group(2).lower() == "i" else m.group(2)
    return f"{m.group(1)} {m.group(3)} {subject}"


@rule(r"^((?:what|where|why|how|when|who) )?(do) (he|she)\b",
      "With he/she, use 'does': Does she like it?")
def _do_he(m):
    return f"{m.group(1) or ''}does {m.group(3)}"


# --- Verb forms ---

@rule(r"\b(i am|i'm|im) (not )?agree\b",
      "'Agree' is a verb, so don't use 'am': I agree / I don't agree.")
def _am_agree(m):
    return "I don't agree" if m.group(2) else "I agree"


@rule(r"\b(yesterday|last night|last week|last weekend|last year),? (i|we|they|you|he|she) (" +
      "|".join(PAST) + r")\b",
      "With 'yesterday' or 'last ...', use the past: go → went.")
def _past_time_first(m):
    return f"{m.group(1)} {m.group(2)} {PAST[m.group(3).lower()]}"


PAST_MARKER = re.compile(r"\b(yesterday|last (night|week|weekend|month|year|time)|ago)\b", re.I)
FUTURE_MARKER = re.compile(r"\b(will|tomorrow|tonight|next|going to|gonna)\b|'ll\b", re.I)


@rule(r"\b(i|we|they|you|" + SINGULAR_SUBJECT + r") (" + "|".join(PAST) + r")\b",
      "With 'yesterday' or 'last ...', use the past: go → went.")
def _past_marker_anywhere(m):
    if not PAST_MARKER.search(m.string) or FUTURE_MARKER.search(m.string):
        return None
    if _word_before(m) in AUX_BEFORE_SUBJECT | {"and", "or", "&"}:
        return None
    return f"{m.group(1)} {PAST[m.group(2).lower()]}"


@rule(r"\b(didn't|did not|did (?:i|you|we|they|he|she|it)) (" +
      "|".join(BASE_FROM_PAST) + r")\b",
      "After 'did' / 'didn't', use the base verb: didn't go (not didn't went).")
def _did_past(m):
    return f"{m.group(1)} {BASE_FROM_PAST[m.group(2).lower()]}"


@rule(r"\b(can|could|should|must|will|would|might) to (\w+)",
      "After can/should/must/will, don't use 'to': I can swim.")
def _modal_to(m):
    return f"{m.group(1)} {m.group(2)}"


@rule(r"\b(can|can't|cannot|could|couldn't|will|won't|should|must|don't|doesn't|didn't) (" +
      "|".join(BASE_FROM_ING) + r")\b",
      "After can't/don't/will, use the base verb: I can't sleep.")
def _modal_ing(m):
    return f"{m.group(1)} {BASE_FROM_ING[m.group(2).lower()]}"


@rule(r"\b(i am|i'm|im|we are|we're|they are|they're|you are|you're|he is|he's|she is|she's) (" +
      "|".join(ING) + r")\b",
      "For actions happening now, use -ing: I am going / I am studying.")
def _be_base(m):
    return f"{m.group(1)} {ING[m.group(2).lower()]}"


@rule(r"\b(" + SINGULAR_SUBJECT + r") (don't)\b",
      "With he/she/it, use 'doesn't': She doesn't like it.")
def _he_dont(m):
    return f"{m.group(1)} doesn't"


@rule(r"\b(" + SINGULAR_SUBJECT + r") (" +
      "|".join(THIRD_PERSON_VERBS) + r")\b",
      "With he/she/it, add -s to the verb: she likes, he goes.")
def _third_person(m):
    # "does she like", "me and my friend like": the bare verb is right
    if _word_before(m) in AUX_BEFORE_SUBJECT | {"and", "or", "&"}:
        return None
    return f"{m.group(1)} {_add_s(m.group(2).lower())}"


def _add_s(verb):
    if verb in THIRD_PERSON:
        return THIRD_PERSON[verb]
    if re.search(r"(ch|sh|ss|x|o)$", verb):
        return verb + "es"
    if re.search(r"[^aeiou]y$", verb):
        return verb[:-1] + "ies"
    return verb + "s"


@rule(r"\b(i|you|we|they) (has)\b",
      "With I/you/we/they, use 'have': I have.")
def _i_has(m):
    return f"{m.group(1)} have"


@rule(r"\b(i) (is|are)\b", "With 'I', use 'am': I am.")
def _i_is(m):
    if _word_before(m) in {"and", "or", "&"}:   # "my friends and I are"
        return None
    return "I am"


@rule(r"\b(you|we|they|people) (is)\b",
      "With you/we/they/people, use 'are': they are.")
def _they_is(m):
    return f"{m.group(1)} are"


@rule(r"\b(he|she|it|everyone|everybody) (are)\b",
      "With he/she/it/everyone, use 'is': everyone is.")
def _he_are(m):
    return f"{m.group(1)} is"


@rule(r"\b(we|they|you) (was)\b",
      "With we/they/you, use 'were': we were.")
def _we_was(m):
    return f"{m.group(1)} were"


# --- Feelings: bored vs boring ---

@rule(r"\b(i am|i'm|im|i feel|i was|i felt|we are|we're|we were) (very |so |really |a bit |kinda |too |super )?(" +
      "|".join(FEELING_STEMS) + r")ing\b",
      "Use -ed for how you feel (I'm bored) and -ing for the thing (a boring class).")
def _bored_boring(m):
    return f"{m.group(1)} {m.group(2) or ''}{m.group(3)}ed"


@rule(r"\b(i am|i'm|im|i feel|i was) (very |so |really |a bit |kinda |too |super )?scary\b",
      "'Scared' is how you feel. 'Scary' is the thing: a scary movie.")
def _scared(m):
    return f"{m.group(1)} {m.group(2) or ''}scared"


# --- Comparisons ---

@rule(r"\bmore (better|worse|bigger|smaller|easier|harder|faster|happier|cheaper|older|younger|taller|longer|stronger|funnier|cooler)\b",
      "Don't use 'more' with -er words: better (not more better).")
def _more_er(m):
    return m.group(1)


@rule(r"\b(the )?most (best|worst)\b",
      "'Best' already means 'most good': the best.")
def _most_best(m):
    return f"{m.group(1) or ''}{m.group(2)}"


# --- Articles a / an ---

@rule(r"\b(a) ([aeiou][a-z]+)\b",
      "Use 'an' before a vowel sound: an apple, an hour.", flags=0)
def _a_an(m):
    if A_BEFORE_VOWEL_OK.match(m.group(2)):
        return None
    return f"an {m.group(2)}"


@rule(r"\b(an) ([bcdfgjklmnpqrstvwxyz][a-z]+)\b",
      "Use 'a' before a consonant sound: a book, a car.", flags=0)
def _an_a(m):
    if not re.search(r"[aeiouy]", m.group(2)):   # acronyms: an RPG, an MBA
        return None
    return f"a {m.group(2)}"


# --- Nouns ---

@rule(r"\b(many|so many|too many|a lot of|lots of) (" + "|".join(UNCOUNTABLE + ["work"]) + r")s\b",
      "Some words have no plural: a lot of homework, much information.")
def _many_uncountable(m):
    amount = {"many": "a lot of", "so many": "so much",
              "too many": "too much"}.get(m.group(1).lower(), m.group(1))
    return f"{amount} {m.group(2)}"


@rule(r"\b(" + "|".join(UNCOUNTABLE) + r")s\b",
      "Some words have no plural: homework, information, advice.")
def _uncountable(m):
    return m.group(1)


# --- Common phrase mistakes ---

@rule(r"\bi have (\d+) years(?: old)?\b(?! of| experience| ago)",
      "For age, use 'be': I am 20 years old.")
def _age(m):
    return f"I am {m.group(1)} years old"


@rule(r"\bsince (\d+|a|one|two|three|four|five|many) (years?|months?|weeks?|days?|hours?)\b",
      "Use 'for' with a length of time (for 3 years), 'since' with a start (since 2020).")
def _since_for(m):
    return f"for {m.group(1)} {m.group(2)}"


@rule(r"(^|[,.]\s*)(is) (very|so|too|really|a bit) ",
      "English sentences need a subject: it is very difficult.")
def _missing_it(m):
    return f"{m.group(1)}it is {m.group(3)} "


@rule(r"\b(very) (like|love|enjoy|want|hate)\b",
      "Use 'really' with verbs: I really like it.")
def _very_like(m):
    return f"really {m.group(2)}"


@rule(r"\bexplain me\b", "Say 'explain to me' (or 'explain it to me').")
def _explain_me(m):
    return "explain to me"


@rule(r"\bdiscuss about\b", "'Discuss' doesn't need 'about': discuss the plan.")
def _discuss_about(m):
    return "discuss"


@rule(r"\b(go|come|went|came|going|coming) to home\b",
      "Say 'go home' (no 'to'): I go home.")
def _go_home(m):
    return f"{m.group(1)} home"


@rule(r"\bmake (my |the |our |your )?homework\b",
      "We 'do' homework (not make): I do my homework.")
def _make_homework(m):
    return f"do {m.group(1) or ''}homework"


@rule(r"\b(listen|listening|listened|listens) (music|the music|songs|this song|my music)\b",
      "Say 'listen to': I listen to music.")
def _listen_to(m):
    return f"{m.group(1)} to {m.group(2)}"


@rule(r"\bwait (me|you|him|her|us|them)\b",
      "Say 'wait for': wait for me.")
def _wait_for(m):
    return f"wait for {m.group(1)}"


@rule(r"\bangry (to|on) (me|you|him|her|us|them)\b",
      "We are angry 'at' or 'with' someone: angry at me.")
def _angry_at(m):
    return f"angry at {m.group(2)}"


@rule(r"\bmarried with\b", "We say 'married to': She is married to him.")
def _married_to(m):
    return "married to"


@rule(r"\bdepends? of\b", "We say 'depend on': It depends on you.")
def _depend_on(m):
    return m.group(0)[:-2] + "on"


# -------------------------
# Public API
# -------------------------

COACH_INTROS = [
    "Quick fix:",
    "Small correction:",
    "Try saying it like this:",
    "English tip:",
]


def check(message):
    """Return {"corrected": str, "tips": [str, ...]} or None if no fix."""

    text = message
    tips = []

    for pattern, func, tip in RULES:

        def replace(m):
            new = func(m)
            if new is None or new.lower() == m.group(0).lower():
                return m.group(0)
            if tip not in tips:
                tips.append(tip)
            return _match_case(m.group(0), new)

        text = pattern.sub(replace, text)

    if not tips or text == message:
        return None

    return {"corrected": text, "tips": tips[:2]}


def coach_line(fix):
    """Format a fix as one friendly line for the terminal chat."""
    return f"{random.choice(COACH_INTROS)} \"{fix['corrected']}\" ({' '.join(fix['tips'])})"


# -------------------------
# Tests
# -------------------------

SHOULD_FIX = {
    "what means rizz?": "what does rizz mean?",
    "What means no cap": "What does no cap mean?",
    "I am agree with you": "I agree with you",
    "i am not agree": "I don't agree",
    "he go to school every day": "he goes to school every day",
    "My boss have a meeting": "My boss has a meeting",
    "she like pizza": "she likes pizza",
    "my friend don't answer my message": "my friend doesn't answer my message",
    "he don't care": "he doesn't care",
    "do she like cats?": "does she like cats?",
    "yesterday i watch a very fun movie": "yesterday i watched a very fun movie",
    "Yesterday I go to the park": "Yesterday I went to the park",
    "last night we eat pizza": "last night we ate pizza",
    "I didn't went to class": "I didn't go to class",
    "did you saw that?": "did you see that?",
    "I can to swim": "I can swim",
    "i can't sleeping": "i can't sleep",
    "I am go to school": "I am going to school",
    "i am so boring at work": "i am so bored at work",
    "I'm very interesting in music": "I'm very interested in music",
    "im exciting for the trip": "im excited for the trip",
    "tomorrow i have exam and i am scary": "tomorrow i have exam and i am scared",
    "this one is more better": "this one is better",
    "she is the most best": "she is the best",
    "I ate a apple": "I ate an apple",
    "I want an book": "I want a book",
    "teacher give us many homeworks": "teacher give us a lot of homework",
    "I need some informations": "I need some information",
    "i have many works to do": "i have a lot of work to do",
    "I have 20 years": "I am 20 years old",
    "I live here since 3 years": "I live here for 3 years",
    "i don't understand the math, is very difficult": "i don't understand the math, it is very difficult",
    "I very like this song": "I really like this song",
    "can you explain me?": "can you explain to me?",
    "I want to go to home": "I want to go home",
    "I need to make my homework": "I need to do my homework",
    "I listen music every day": "I listen to music every day",
    "my boss very angry to me": "my boss very angry at me",
    "what i should eat for dinner": "what should I eat for dinner",
    "they was happy": "they were happy",
    "people is nice here": "people are nice here",
    "I has a dog": "I have a dog",
    "it depend of the weather": "it depend on the weather",
    "my dog eat my shoe yesterday": "my dog ate my shoe yesterday",
    "i am listen music now": "i am listening to music now",
    "my mom teach me how to cook rice": "my mom teaches me how to cook rice",
    "my cat sleep on my keyboard lol": "my cat sleeps on my keyboard lol",
    "i go to the park yesterday": "i went to the park yesterday",
    "what do she want?": "what does she want?",
}

SHOULD_NOT_FIX = [
    "What does rizz mean?", "Does she like pizza?", "let it go",
    "I have 5 years of experience", "This movie is boring", "I'm bored",
    "a university student", "an hour ago", "a one-way ticket", "an honest guy",
    "He can go now", "my mom said I like it", "since Monday", "since 2020",
    "We were happy", "if he were here", "I agree", "she goes to school",
    "Did you see that?", "I can't sleep", "it is very difficult",
    "make it work", "help her study", "I really like it", "hi", "lol",
    "i'm good", "ugh work was so stressful today", "u good?", "wyd",
    "I went home", "listen to music", "He is a nice guy", "am I boring?",
    "the class is boring", "what should I do", "I saw a cat yesterday",
    "I watch movies every day", "an MBA", "a European trip", "I was so tired",
    "lets do it", "I forgot to do it", "i'll do it later", "didnt do it",
    "my friends and i are hanging out", "me and my father watch the game",
    "she read my text and said nothing", "an rpg", "never seen them do it before",
    "tell me i can do it", "I will go there tomorrow", "yesterday I said I will go",
    "I am reading", "my friend and I like pizza",
]


if __name__ == "__main__":

    import sys
    sys.stdout.reconfigure(encoding="utf-8")

    failures = 0

    for sentence, expected in SHOULD_FIX.items():
        fix = check(sentence)
        got = fix["corrected"] if fix else sentence
        ok = got == expected
        failures += not ok
        print(f"{'ok ' if ok else 'BAD'} {sentence!r} -> {got!r}" + ("" if ok else f"   (expected {expected!r})"))

    for sentence in SHOULD_NOT_FIX:
        fix = check(sentence)
        ok = fix is None
        failures += not ok
        if not ok:
            print(f"BAD changed {sentence!r} -> {fix['corrected']!r}")

    print(f"\n{len(SHOULD_FIX) + len(SHOULD_NOT_FIX) - failures} passed, {failures} failed")
    print("\nExample:", coach_line(check("yesterday i go to the park with my friend")))
