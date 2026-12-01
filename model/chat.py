
import re
import sys

import torch

from model.generate import model, tokenizer, device, checkpoint
from model.safety import safety_reply
from model.grammar import check as check_grammar, coach_line
from model.plain_english import expand



# -------------------------
# Configuration
# -------------------------

MAX_REPLY_TOKENS = 120
TEMPERATURE = 0.5
TOP_K = 10

# Previous exchanges kept as context for the next reply
HISTORY_TURNS = 3

# Emoji and pictographs (older training data had a few; replies stay text-only)
EMOJI = re.compile(
    "[🀀-🫿☀-➿⬀-⯿️‍]"
)


# -------------------------
# Generate one reply
# -------------------------

@torch.no_grad()
def reply(prompt):

    idx = torch.tensor(
        [tokenizer.encode_ids(prompt)],
        dtype=torch.long,
        device=device
    )

    reply_tokens = []

    for _ in range(MAX_REPLY_TOKENS):

        # Keep context within model limits
        idx_cond = idx[:, -checkpoint["max_seq_len"]:]

        logits, _ = model(idx_cond)

        logits = logits[:, -1, :] / TEMPERATURE

        # Sample from the top-k tokens
        values, indices = torch.topk(
            logits,
            k=min(TOP_K, logits.size(-1)),
            dim=-1
        )

        probabilities = torch.softmax(values, dim=-1)

        sampled_index = torch.multinomial(
            probabilities,
            num_samples=1
        )

        next_token = torch.gather(indices, -1, sampled_index)

        token = tokenizer.itos[next_token.item()]

        # A newline means the bot has finished its line
        if "\n" in token:
            break

        reply_tokens.append(token)

        idx = torch.cat((idx, next_token), dim=1)

    text = EMOJI.sub("", "".join(reply_tokens))

    # Spell out "fr", "ngl", "lol" and similar (older models still use them)
    return expand(" ".join(text.split()))


# -------------------------
# Respond to one message
# -------------------------

def respond(user_message, history=(), coach=True):
    """Return {"reply", "fix", "understood", "safety"}.

    reply: the bot's answer.
    fix: {"corrected", "tips"} if the coach found a mistake, else None.
    understood: the message the model actually answered (corrected if fixed).
    safety: True if this was a crisis/danger message with a fixed reply.

    history: previous (user, bot) message pairs, oldest first.
    coach: if True, check the user's English and suggest a fix.
    Used by both the terminal chat and the web server.
    """

    # Newlines would break the "User: ... / Bot: ..." format
    user_message = " ".join(user_message.split())

    # Serious messages get a fixed, caring reply, never a joke
    # (and no grammar tips: that would be tone-deaf)
    answer = safety_reply(user_message)

    if answer is not None:
        return {"reply": answer, "fix": None, "understood": user_message, "safety": True}

    fix = check_grammar(user_message) if coach else None

    # Reply to the corrected sentence: it matches the training data better
    understood = fix["corrected"] if fix else user_message

    context = "".join(
        f"User: {user}\nBot: {bot}\n"
        for user, bot in list(history)[-HISTORY_TURNS:]
    )

    return {
        "reply": reply(f"{context}User: {understood}\nBot:"),
        "fix": fix,
        "understood": understood,
        "safety": False,
    }


# -------------------------
# Chat loop
# -------------------------

def main():

    # Replies contain emoji; make sure Windows terminals and pipes
    # don't crash trying to print them in a legacy encoding
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stdin.reconfigure(encoding="utf-8")

    print("\nChat with your bot! Type 'quit' to exit.\n")

    history = []

    while True:

        try:
            user_message = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break

        if not user_message:
            continue

        if user_message.lower() in {"quit", "exit"}:
            break

        result = respond(user_message, history)

        if result["fix"]:
            print(f"     {coach_line(result['fix'])}")

        print(f"Bot: {result['reply']}")

        history.append((user_message, result["reply"]))


if __name__ == "__main__":
    main()
