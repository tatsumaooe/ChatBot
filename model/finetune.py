"""
Teach the model the examples approved with `python -m model.learn review`.

    python -m model.finetune                 about 15-20 minutes on a CPU
    python -m model.finetune --steps 1000    train longer if examples don't stick

This continues training the current model instead of starting over. Each
approved example is mixed into normal conversations from data/chat.txt, so
the model learns the new replies without forgetting the old ones.

Before and after, it measures two things:
  learned:  how many approved examples the model now answers word for word
  old:      how many normal topics it still answers correctly
If "old" drops by more than 10 points, the new model is saved next to the
current one instead of replacing it (use --force to replace it anyway).
The current model is always backed up to checkpoints/backups/ first.

Restart the web server afterwards to load the new model.
"""

import argparse
import datetime
import json
import random
import re
import shutil
import sys
import time
from pathlib import Path

import torch

from model.bpe_tokenizer import BPETokenizer
from model.gpt_model import GPTLanguageModel


ROOT_DIR = Path(__file__).resolve().parent.parent
LEARNED_PATH = ROOT_DIR / "data" / "learned.json"
CHAT_PATH = ROOT_DIR / "data" / "chat.txt"
FRIEND_PATH = ROOT_DIR / "data" / "friend_chat.json"

BATCH_SIZE = 32
BASE_CONVERSATIONS = 4000     # normal chats mixed in so old skills stay
REPEATS = 30                  # times each approved example is shown, at least
MIN_LEARNED_SHARE = 0.15      # approved examples make up at least 15% of the chats
MAX_LEARNED_BLOCKS = 4000
EVAL_LEARNED = 60
EVAL_OLD = 60
MAX_DROP = 10                 # allowed drop (points) on old topics

EMOJI = re.compile("[\U0001F000-\U0001FAFF☀-➿⬀-⯿️‍]")


def load_checkpoint(path, device):
    saved = torch.load(path, map_location=device, weights_only=True)

    tokenizer = BPETokenizer()
    tokenizer.merges = saved["merges"]
    tokenizer.stoi = saved["stoi"]
    tokenizer.itos = saved["itos"]
    tokenizer.vocab = set(tokenizer.stoi.keys())

    model = GPTLanguageModel(
        vocab_size=saved["vocab_size"],
        embedding_dim=saved["embedding_dim"],
        num_heads=saved["num_heads"],
        num_layers=saved["num_layers"],
        max_seq_len=saved["max_seq_len"],
    ).to(device)
    model.load_state_dict(saved["model_state_dict"])

    return saved, tokenizer, model


# -------------------------
# Training text
# -------------------------

def pair_text(user, bot):
    return f"User: {user}\nBot: {bot}\n"


def build_text(learned, rng):
    conversations = [c.strip() + "\n" for c in CHAT_PATH.read_text(encoding="utf-8").split("\n\n") if c.strip()]
    base = rng.sample(conversations, min(BASE_CONVERSATIONS, len(conversations)))

    blocks = list(base)
    count = min(MAX_LEARNED_BLOCKS, max(len(learned) * REPEATS, int(len(base) * MIN_LEARNED_SHARE)))

    for i in range(count):
        item = learned[i % len(learned)]
        user = item["user"]
        if item.get("typed") and rng.random() < 0.3:
            user = item["typed"]   # also learn the way the user actually typed it

        # Put the example somewhere inside a normal conversation, so it
        # works at the start of a chat and in the middle of one
        lines = rng.choice(conversations).splitlines()
        cut = 2 * rng.randint(0, len(lines) // 2)
        cut = min(cut, 6)
        blocks.append("\n".join(lines[:cut]) + ("\n" if cut else "") + pair_text(user, item["bot"]))

    rng.shuffle(blocks)
    return "\n\n".join(blocks)


def unknown_characters(learned, tokenizer):
    """Characters the tokenizer has never seen get dropped when encoding."""
    known = set("".join(tokenizer.stoi))
    missing = set()
    for item in learned:
        missing |= set(item["user"] + item["bot"]) - known
    return missing


# -------------------------
# Evaluation
# -------------------------

@torch.no_grad()
def generate_reply(model, tokenizer, saved, prompt, device, max_tokens=120):
    idx = torch.tensor([tokenizer.encode_ids(prompt)], dtype=torch.long, device=device)
    out = []
    for _ in range(max_tokens):
        logits, _ = model(idx[:, -saved["max_seq_len"]:])
        next_id = int(torch.argmax(logits[:, -1, :], dim=-1))
        token = tokenizer.itos[next_id]
        if "\n" in token:
            break
        out.append(token)
        idx = torch.cat((idx, torch.tensor([[next_id]], device=device)), dim=1)
    return " ".join(EMOJI.sub("", "".join(out)).split())


def same(a, b):
    def norm(text):
        return " ".join(re.sub(r"[^\w\s']", " ", text.lower()).split())
    return norm(a) == norm(b)


def evaluate(model, tokenizer, saved, learned, old_tests, device):
    model.eval()

    learned_ok = sum(
        same(generate_reply(model, tokenizer, saved, f"User: {item['user']}\nBot:", device), item["bot"])
        for item in learned[:EVAL_LEARNED]
    )
    old_ok = sum(
        any(same(generate_reply(model, tokenizer, saved, f"User: {user}\nBot:", device), r) for r in replies)
        for user, replies in old_tests
    )

    model.train()
    learned_pct = 100 * learned_ok / max(1, min(len(learned), EVAL_LEARNED))
    old_pct = 100 * old_ok / max(1, len(old_tests))
    return learned_pct, old_pct


def old_topic_tests(rng):
    intents = json.loads(FRIEND_PATH.read_text(encoding="utf-8"))
    picked = rng.sample(intents, min(EVAL_OLD, len(intents)))
    return [(rng.choice(it["user"]), it["bot"]) for it in picked]


# -------------------------
# Main
# -------------------------

def main():
    sys.stdout.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(description="Teach the model approved examples")
    parser.add_argument("--steps", type=int, default=600)
    # The main run ends at 1e-4; going much higher knocks old skills loose
    parser.add_argument("--lr", type=float, default=1e-4)
    parser.add_argument("--checkpoint", default="checkpoints/mygpt.pt")
    parser.add_argument("--out", help="where to save (default: replace --checkpoint)")
    parser.add_argument("--force", action="store_true", help="replace the model even if old topics got worse")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--learned", default=str(LEARNED_PATH), help="approved examples file")
    args = parser.parse_args()

    try:
        learned = json.loads(Path(args.learned).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        learned = []
    if not learned:
        sys.exit("No approved examples yet. Run: python -m model.learn review")

    checkpoint_path = Path(args.checkpoint)
    out_path = Path(args.out) if args.out else checkpoint_path

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    saved, tokenizer, model = load_checkpoint(checkpoint_path, device)
    block_size = saved.get("block_size", saved["max_seq_len"])

    rng = random.Random(args.seed)
    torch.manual_seed(args.seed)

    missing = unknown_characters(learned, tokenizer)
    if missing:
        print(f"Note: these characters aren't in the vocabulary and will be dropped: {''.join(sorted(missing))!r}")

    print(f"{len(learned)} approved examples. Building training text...")
    data = torch.tensor(tokenizer.encode_ids(build_text(learned, rng)), dtype=torch.long)

    old_tests = old_topic_tests(random.Random(1))
    shuffled = learned[:]
    random.Random(2).shuffle(shuffled)

    print("Measuring the current model...")
    before = evaluate(model, tokenizer, saved, shuffled, old_tests, device)
    print(f"  before:  learned {before[0]:.0f}%   old topics {before[1]:.0f}%")

    optimizer = torch.optim.AdamW(model.parameters(), lr=args.lr)
    # Keep the optimizer's memory from the main run; a fresh one makes big early steps
    if saved.get("optimizer_state_dict"):
        try:
            optimizer.load_state_dict(saved["optimizer_state_dict"])
        except (ValueError, KeyError):
            pass
        for group in optimizer.param_groups:
            group["lr"] = args.lr
    model.train()
    start = time.time()

    for step in range(1, args.steps + 1):
        ix = torch.randint(len(data) - block_size - 1, (BATCH_SIZE,))
        x = torch.stack([data[i:i + block_size] for i in ix]).to(device)
        y = torch.stack([data[i + 1:i + block_size + 1] for i in ix]).to(device)

        _, loss = model(x, y)
        optimizer.zero_grad(set_to_none=True)
        loss.backward()
        optimizer.step()

        if step % 100 == 0 or step == args.steps:
            print(f"  step {step}/{args.steps}  loss {loss.item():.4f}  ({(time.time() - start) / 60:.1f} min)")

    print("Measuring the new model...")
    after = evaluate(model, tokenizer, saved, shuffled, old_tests, device)
    print(f"  after:   learned {after[0]:.0f}%   old topics {after[1]:.0f}%")

    new_checkpoint = dict(saved)
    new_checkpoint["model_state_dict"] = model.state_dict()
    new_checkpoint["optimizer_state_dict"] = optimizer.state_dict()
    new_checkpoint["iteration"] = None   # --resume in train.py can't continue this
    new_checkpoint["finetuned"] = {
        "time": datetime.datetime.now().isoformat(timespec="seconds"),
        "examples": len(learned),
        "steps": args.steps,
    }

    if before[1] - after[1] > MAX_DROP and not args.force:
        side = out_path.with_name(out_path.stem + ".finetuned.pt")
        torch.save(new_checkpoint, side)
        print(f"\nOld topics dropped by more than {MAX_DROP} points, so the current model was kept.")
        print(f"The new model is in {side}. Try more approved examples or fewer --steps,")
        print("or rerun with --force to use it anyway.")
        return

    if out_path.exists():
        backups = out_path.parent / "backups"
        backups.mkdir(exist_ok=True)
        backup = backups / f"{out_path.stem}-{datetime.datetime.now():%Y%m%d-%H%M%S}.pt"
        shutil.copy2(out_path, backup)
        print(f"\nBacked up the old model to {backup}")

    torch.save(new_checkpoint, out_path)
    print(f"Saved the new model to {out_path}. Restart the web server to use it.")
    print(f"To undo: copy the backup over {out_path}.")


if __name__ == "__main__":
    main()
