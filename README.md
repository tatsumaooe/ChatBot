# ChatBot
This is my first ChatBot

New to this? Read [HOW_IT_WORKS.md](HOW_IT_WORKS.md) first. It explains the
project in plain language, no programming knowledge needed. This README is the
technical version.

A small GPT-style language model built from scratch with PyTorch, trained to
greet people and make small talk.

## Usage

Run all commands from the project root.

```bash
# 1. Build the conversation dataset (data/chat.txt)
python data/build_chat_data.py

# 2. Train the model (saves checkpoints/mygpt.pt)
python -m model.train

# 3. Chat with it in your browser
python -m model.server --open

# ...or in the terminal
python -m model.chat
```

On Windows you can also just double-click `start_chatbot.bat`, which starts the
server and opens the chat page.

## Web chat

`python -m model.server` starts a small web server (Python standard library
only, nothing extra to install) at http://localhost:8000.

- `web/` holds the chat page. The layout follows the usual AI chat app
  pattern:
  - The sidebar lists saved chats by day. You can search, rename and delete
    them. Below the list is a progress card (day streak, grammar fixes, slang
    words looked up) and a theme switch (auto, light, dark).
  - A new chat opens on a start screen with a greeting, the slang of the day
    and a few suggested messages.
  - Replies type out word by word. Each one has Copy, Haha and Try again
    buttons.
  - Grammar fixes show up as a card under your message. The message box has
    Coach, Slang and Roast me buttons.
  - On a phone the sidebar turns into a slide-out menu. Chats are stored in
    the browser only. Ctrl+Shift+O starts a new chat.
  - The UI doesn't use emoji, and the bot's replies are filtered to plain
    text.
- `POST /api/chat` with `{"message": "...", "history": [["user", "bot"], ...]}`
  returns `{"reply": "...", "fix": null | {"corrected": "...", "tips": [...]}}`.
  Any other app (mobile, Discord bot, etc.) can use the same endpoint.
  Add `"share": true, "chat": "<random id>"` to save the exchange for
  training (see "Learning from users"). The response also has an `id` for the
  reply.
- `POST /api/feedback` with `{"id", "chat", "kind": "funny" | "bad" | "retry", "on"}`
  rates a shared reply. `POST /api/forget` with `{"chat"}` deletes a shared
  chat from the logs.
- `GET /api/slang-of-the-day` returns today's term from `data/slang.json`.
- `--host 0.0.0.0` makes it reachable from other devices on your network;
  `--port` changes the port.
- Set `CHATBOT_CHECKPOINT` to load a different model file.

## Training data

- `data/training.txt`: short general-knowledge text.
- `data/slang.json`: 664 family-friendly slang terms (Gen Z, internet and
  gaming, millennial, retro, and regional UK/Australia/etc.), each with a
  meaning, a funny example, and spelling aliases. Meanings and examples are
  original writing; terms that are sexual, drug-related, profane, or insult a
  group of people were left out on purpose.
- `data/friend_chat.json`: 166 conversation topics across work, study, daily
  life and hobbies (about 2,000 ways users open a topic and 500 follow-up
  branches), so the bot can chat like a friend: it reacts, asks a question,
  and responds to the answer.
- `data/chat.txt`: generated `User:` / `Bot:` conversations built from all of
  the above plus the small-talk intents in `data/build_chat_data.py`.
- `data/public_chat.txt` (optional): general conversation from public
  datasets, made by `python data/import_public_data.py`. It downloads
  Synthetic-Persona-Chat (CC BY 4.0), OpenAssistant OASST2 (Apache 2.0) and
  Dolly 15k (CC BY-SA 3.0) once into `data/public/raw/`, then keeps only
  short, easy-English, safe lines (about 95% is dropped). It's only used with
  `python -m model.train --public`, as 30% of the training text (`--share`
  in the import script changes that). A full test run with it made topic
  replies much worse (14 of 80 right instead of 41 of 80, slang 56 of 60
  instead of 57), so the default model is trained without it. That model is
  saved as `checkpoints/mygpt.public-mix.pt` if you want to compare.
  Credits and license terms are in `data/public/NOTICE.md`.
  UltraChat and OpenHermes are left out: they were written by ChatGPT/GPT-4,
  whose terms restrict using the output to build competing models, and they're
  mostly long assistant answers that the filter would throw away anyway.

To teach the bot something new, add a term to `data/slang.json`, a topic to
`data/friend_chat.json`, or an intent to `TOPICS` in
`data/build_chat_data.py`, then rebuild the data and retrain.

## English coach

Most users are English learners, so the bot's replies use easy English
(short sentences, common words, a little slang) and `model/grammar.py` gently
fixes common mistakes, for example:

| You type | Coach suggests |
|---|---|
| yesterday i go to the park | yesterday i **went** to the park |
| what means rizz? | what **does** rizz **mean**? |
| i am so boring | i am so **bored** |
| my boss have a meeting | my boss **has** a meeting |
| i can't sleeping | i can't **sleep** |

The web page shows the fix and a one-line reason under your message (turn it
off with the "Coach" button), and the bot replies to the corrected sentence.
The bot also never uses chat abbreviations: `model/plain_english.py` turns
"fr", "ngl", "lol", "a W" and similar into "for real", "honestly", "haha",
"a win" in all bot text. Users can still type them. Slang lessons keep the
word being taught ("'ngl' means ..."). Run `python -m model.plain_english` to
test it.

The rules are careful on purpose: casual chat ("u", "lol", lowercase "i") is
not treated as a mistake. Run `python -m model.grammar` to run its tests, and
add a test for every new rule.

Original (harder English) data is kept in `data/friend_chat.original.json` and
`data/slang.original.json`.

## Learning from users

The bot can learn from real chats, but only from examples you approve.

1. **Users opt in.** The first time someone opens the chat page, it asks
   whether they want to share their chats. They can change it later with
   "Share chats" in the sidebar. With sharing off, nothing leaves the browser
   except the message itself.
2. **Shared chats are logged** to `data/feedback/` (git-ignored). Emails,
   phone numbers, links, handles, long numbers and "my name is ..." are
   replaced with placeholders first (`model/privacy.py`). Crisis messages are
   never saved. No IP address or account info is stored, and deleting a chat
   on the page deletes it from the logs too.
3. **Users rate replies** with Haha (good), Bad reply, and Try again (counts
   as bad, and the reply they got instead is offered as a better answer).
4. **You review** what came in:

   ```bash
   python -m model.learn stats     # how replies are doing, worst messages
   python -m model.learn review    # accept, write a better reply, or skip
   ```

   Approved examples go to `data/learned.json`. Messages with personal info,
   blocked words or safety topics are skipped automatically.
5. **Teach the model** (about 15-20 minutes on a CPU):

   ```bash
   python -m model.finetune
   ```

   This continues training the current model on the approved examples mixed
   with normal chats. It prints how many examples it learned and how well it
   still handles old topics. The old model is backed up to
   `checkpoints/backups/`, and if old topics get noticeably worse the new
   model is saved separately instead. Restart the server afterwards.

`data/learned.json` is also part of `python data/build_chat_data.py`, so a
full retrain keeps everything users taught it.

Delete old raw logs regularly: `python -m model.learn purge --days 90`.

Before you launch, publish a privacy policy that says what's collected and
why, and check the rules where your users live (GDPR in the EU, for
example). If kids might use the bot, ask a lawyer whether you need parental
consent.

## Training tips

Training takes about 2.5 hours on a CPU and saves a checkpoint every 250
steps. If it gets interrupted (e.g. the computer restarts), continue with:

```bash
python -m model.train --resume
```

## Safety

`model/safety.py` catches messages about self-harm, suicide, abuse or danger
and answers them with a fixed, caring reply that points to real help (crisis
lines, emergency numbers) instead of a generated reply. Review the patterns and
help lines for every country you launch in. Run `python -m model.safety` to
test it.
Training saves a checkpoint every 250 steps, so an interrupted run keeps its
progress.
