# How ChatBot Works

A plain-language guide for beginners. You don't need to know programming to
follow it. If you just want to run the bot, read the first two sections. If
you want to know what's going on inside, keep going.

## What ChatBot is

ChatBot is a small chatbot that talks like a funny friend. It uses easy
English with a little slang, it can explain hundreds of slang words, and it
quietly fixes common English mistakes while you chat. It's made for people
who are learning English and want to practice without feeling like they're
in a classroom.

The interesting part: the "brain" of the bot was built and trained from
scratch in this project. It doesn't send your messages to a big company's
service. Everything runs on your own computer.

## Starting the bot

You need two things installed once:

1. **Python**, the programming language the project is written in. Get it
   from https://www.python.org/downloads/ and tick "Add Python to PATH"
   during setup.
2. **PyTorch**, the library that does the math for the bot's brain. Open
   Command Prompt and type:

   ```
   pip install torch
   ```

Then double-click **`start_chatbot.bat`** in the project folder. A black
window opens (that's the bot's server, leave it open) and your web browser
shows the chat page. To stop the bot, close the black window.

If you prefer typing commands, open Command Prompt in the project folder and
run `python -m model.server --open`. The page lives at http://localhost:8000.

## Using the chat page

The page is laid out like most chat apps.

**Left sidebar**
- **New chat** starts a fresh conversation. Old chats stay in the list,
  grouped by day. You can search them, rename them (pencil icon) or delete
  them (trash icon).
- **Your progress** counts your day streak, how many grammar fixes you've
  gotten, and how many slang words you've looked up.
- **Share chats** turns training on or off (explained in "Learning from
  users" below).
- **Theme** switches between light, dark, and automatic.

**Start screen**
- A greeting, the **slang of the day**, and a few suggested messages you can
  click instead of typing.

**While chatting**
- Your messages appear on the right, the bot's replies on the left. Replies
  type out word by word.
- If you make a common English mistake, a yellow card appears under your
  message with the corrected sentence and a one-line reason.
- Under each reply: **Copy**, **Haha** (that was funny), **Bad reply** (that
  answer was wrong or weird), and **Try again** (get a different answer).
- The buttons in the message box: **Coach** turns grammar fixes on or off,
  **Slang** types "what does ___ mean?" for you, **Roast me** asks for a
  friendly roast.

Your chats are saved in your own browser. Clearing your browser data deletes
them.

## The big idea: a next-word guesser

The bot's brain is a **language model**. That sounds fancy, but the core idea
is simple: it's a machine that guesses the next piece of text.

You've seen this before. When your phone keyboard suggests the next word, it's
doing a tiny version of the same thing. ChatBot does it over and over: guess a
piece, add it to the reply, guess the next piece, and so on, until it decides
the reply is finished.

How does it know what to guess? It learned from examples. Before it ever
talked to anyone, it read thousands of example conversations that look like
this:

```
User: what does rizz mean?
Bot: Ooh, 'rizz'! It means charm, being smooth when you talk to someone.
```

After seeing enough of these, it picks up the patterns: a question about a
slang word is followed by an explanation, "I'm bored" is followed by a joke or
an idea, "bye" is followed by a goodbye.

The model type is called **GPT**, short for "Generative Pre-trained
Transformer". You'll see it in some file names. "Generative" means it writes
new text, "pre-trained" means it learns from examples first, and "Transformer"
is the name of the design that lets it look back at earlier words when
guessing the next one.

### Word pieces

The model doesn't read whole words. It reads **word pieces** (programmers
call them "tokens"). Common words are one piece, rare words get split into
several: "chatbot" might be "chat" + "bot". ChatBot knows 588 different
pieces and builds every reply out of them. Splitting text this way lets a
small model handle words it has never seen whole.

### Memory

The bot remembers the last three exchanges of your chat. That's how it can
answer a follow-up like "a comedy" after asking "What kind of movie is it?"
Anything older than that, it forgets. It also can't read more than 128 word
pieces at once, which is why its replies are short.

## How training works

**Training** is the part where the model learns from the example
conversations. Here's what happens, in plain terms:

1. The model starts out knowing nothing. Its guesses are random.
2. It's shown a chunk of example text and asked to guess each next piece.
3. Every wrong guess gets measured. That measurement is called the **loss**:
   a big number means "mostly wrong", a small number means "mostly right".
4. The model nudges its internal settings a tiny bit so the right answer
   becomes more likely next time.
5. Repeat 7,000 times with different chunks.

You can watch this happen in `checkpoints/train.log`. The loss starts around
6.5 (random guessing) and drops to about 0.3 by the end.

The model has about **2.9 million settings** (programmers call them
"parameters"). For comparison, the big chatbots you've heard of have hundreds
of billions. That's why ChatBot can train on an ordinary computer in a few
hours, and also why it makes more mistakes.

Training saves its progress every 250 steps into a **checkpoint** file
(`checkpoints/mygpt.pt`). If the computer shuts down halfway, you don't lose
everything. You continue from the last save with:

```
python -m model.train --resume
```

## What happens when you send a message

Each message goes through a few checks before and after the model writes
anything:

```
You type a message
      |
      v
1. Safety check:   is this about self-harm, abuse or danger?
      |              If yes, send a fixed, caring reply with real help lines. Stop here.
      v
2. English coach:  is there a common mistake?
      |              If yes, show the yellow tip card and use the corrected sentence below.
      v
3. The model:      reads your message plus the last 3 exchanges
      |              and writes a reply one word piece at a time.
      v
4. Clean-up:       removes any emoji and tidies the spacing.
      |
      v
Reply appears on the page
```

Steps 1 and 2 are not the model. They're simple rules written by hand, and
that's on purpose (see below).

## Where the bot's knowledge comes from

Everything the bot knows comes from its training data. You can open and edit
all of these files.

| File | What's in it |
|---|---|
| `data/slang.json` | 664 slang words with a meaning and a funny example. Rude, sexual or drug-related slang was left out on purpose. |
| `data/friend_chat.json` | 166 everyday topics (work, study, daily life, hobbies), each with ways people bring it up, bot replies, and follow-up questions. |
| `data/build_chat_data.py` | Greetings, small talk, jokes and fun facts, plus the code that mixes everything into practice conversations. |
| `data/chat.txt` | The result: 14,000 made-up practice conversations built from the files above. This is what the model actually reads. |
| `data/public_chat.txt` | Extra everyday conversation from free public collections (see below). Not used unless you ask for it. |
| `data/learned.json` | Replies taught by real users and approved by you. Starts empty. |

The bot's replies follow two rules everywhere:
- **No emoji.**
- **No chat abbreviations.** The bot writes "for real" instead of "fr" and
  "haha" instead of "lol", because English learners often don't know them.
  Users can still type abbreviations, and the bot understands them. The one
  exception is a slang lesson: if you ask "what does ngl mean?", the answer
  has to mention "ngl".

### Public conversation data

You can add everyday conversation from three free collections that allow use
in a product you sell:

- **Synthetic-Persona-Chat** by Google: casual two-person small talk.
- **OpenAssistant Conversations**: questions and answers written by
  volunteers.
- **Dolly 15k** by Databricks: short everyday questions.

`data/import_public_data.py` downloads them and keeps only lines that are
short, use easy words, pass the safety checks, and don't make the bot claim
it has a job, kids or a home town. About 95% of the original text gets thrown
away. These collections require credit, which is listed in
`data/public/NOTICE.md`. Keep that file with the product if you use them.

**It's turned off by default.** We tried it: a full training run with this
data as 30% of the text made the bot much worse at staying on topic (14 out
of 80 replies matched the topic, compared to 41 out of 80 without it). The
model is small, and the extra conversations took away room it needed for
your own topics. To try it again, train with `python -m model.train --public`.

## The English coach

The grammar fixes don't come from the model. A model this small would get
grammar wrong too often, and a wrong correction teaches a learner something
false. So the coach is a list of hand-written rules in `model/grammar.py`,
covering about 30 common learner mistakes:

| You type | Coach suggests |
|---|---|
| yesterday i go to the park | yesterday i **went** to the park |
| what means no cap? | what **does** no cap **mean**? |
| i am so boring | i am so **bored** |
| my boss have a meeting | my boss **has** a meeting |
| i can't sleeping | i can't **sleep** |

The rules only act when they're nearly certain. Casual typing like "u", "lol"
or a lowercase "i" is never treated as a mistake. There are 104 automatic
tests, and 59 of them are correct sentences that the coach must leave alone.

The fix also helps the bot: it replies to the corrected sentence, which looks
more like its training examples, so the answer is more likely to make sense.

## Safety

Some messages should never get a joke back. `model/safety.py` watches for
messages about self-harm, suicide, abuse or being in danger. When it sees one,
the model is skipped and the bot sends a fixed reply that points to real help:
crisis lines and emergency numbers. Everyday phrases like "this exam is
killing me" are not flagged.

If you launch the bot in a new country, check that the help numbers in that
file are right for it.

## Learning from users

The bot can get better from real conversations, but only with your approval
at every step. Bots that learn directly from whatever the public types tend to
get taught offensive things within days, so this project puts a person in
the middle.

**1. Users choose to share.** The first time someone opens the chat page, a
box asks whether they want to share their chats to help train the bot. Nothing
is saved unless they say yes, and they can change it anytime with **Share
chats** in the sidebar.

**2. Shared chats are saved, minus personal information.** Before anything is
written down, emails, phone numbers, links, social media handles, long
numbers and names ("my name is ...") are replaced with placeholders like
`[email]`. Crisis messages are never saved. No IP address or account
information is stored. When a user deletes a chat on the page, it's deleted
from your saved logs too. The logs live in `data/feedback/` and are never
uploaded anywhere.

**3. Users rate replies.** **Haha** marks a good reply. **Bad reply** and
**Try again** mark a bad one. When someone presses Try again and is happy
with the second answer, that answer is suggested as the better reply.

**4. You review.** In Command Prompt, run:

```
python -m model.learn stats
```

to see how replies are doing and which messages the bot handles worst. Then:

```
python -m model.learn review
```

goes through the rated replies one by one. For each, you can accept it, type
a better reply yourself, or skip it. Approved examples are saved to
`data/learned.json`. Messages with personal information, blocked words or
safety topics are skipped automatically.

**5. Teach the model.** Run:

```
python -m model.finetune
```

This is a short extra training session (about 15 to 20 minutes) instead of
starting over. It mixes your approved examples with normal practice chats so
the bot learns the new replies without forgetting the old ones. It prints two
scores, before and after:

- **learned**: how many approved examples the bot now answers correctly
- **old topics**: how well it still handles everything else

If the old-topics score drops a lot, the new version is saved to a separate
file and the current bot is kept. Either way, the previous version is backed
up in `checkpoints/backups/` first. Restart the bot afterwards to use the new
version.

Old raw logs can be deleted with `python -m model.learn purge --days 90`
(this deletes logs older than 90 days).

**Before you launch to the public**, publish a privacy policy that says what
you collect and why, and check the privacy laws where your users live (for
example the GDPR, the European Union's data protection law). If children might
use the bot, ask a lawyer whether you need a parent's permission.

## Common tasks

All commands are typed in Command Prompt, opened in the project folder.

**Teach the bot a new slang word**
1. Add an entry to `data/slang.json` (copy an existing one and change it).
2. Rebuild the practice conversations: `python data/build_chat_data.py`
3. Retrain: `python -m model.train` (a few hours)

**Add a new everyday topic**
1. Add an entry to `data/friend_chat.json` with ways a user might bring it
   up, three or four bot replies, and optional follow-ups.
2. Rebuild and retrain as above.

**Try the public conversation data again**
`python data/import_public_data.py --share 0.1` (10% of the training text
instead of 30%), then `python -m model.train --public`. Test the result
before you keep it.

**Continue a training run that got interrupted**
`python -m model.train --resume`

**Go back to an older version of the bot**
Copy an older file from `checkpoints/` (or `checkpoints/backups/`) over
`checkpoints/mygpt.pt`, then restart the bot. Kept versions:
- `mygpt.no-public.pt`: the same as the current model
- `mygpt.public-mix.pt`: the test with public conversation data (worse at
  topics)
- `mygpt.slang-only.pt`: an early version that only knew slang

**Run the automatic tests**
- `python -m model.grammar` for the English coach
- `python -m model.safety` for the safety check
- `python -m model.privacy` for the personal information filter
- `python -m model.plain_english` for the abbreviation rule

## What's in each folder

| Folder or file | What it does |
|---|---|
| `start_chatbot.bat` | Double-click to start the bot and open the chat page. |
| `web/` | The chat page: layout (`index.html`), look (`style.css`), behavior (`app.js`). |
| `model/server.py` | The small web server that connects the chat page to the bot. |
| `model/chat.py` | Takes a message, runs the safety check and coach, asks the model for a reply. You can also chat in the terminal with `python -m model.chat`. |
| `model/gpt_model.py` | The design of the bot's brain. |
| `model/train.py` | Trains the brain from scratch. |
| `model/finetune.py` | The short extra training for approved user examples. |
| `model/bpe_tokenizer.py` | Splits text into word pieces. |
| `model/grammar.py` | The English coach rules. |
| `model/safety.py` | The crisis and danger check. |
| `model/privacy.py` | Removes personal information before chats are saved. |
| `model/plain_english.py` | Turns chat abbreviations into full words in bot text. |
| `model/learn.py` | The review tool for shared chats. |
| `model/feedback_store.py` | Saves shared chats and ratings. |
| `data/` | All training data (see "Where the bot's knowledge comes from"). |
| `checkpoints/` | Saved versions of the trained brain, plus the training log. |
| `README.md` | The technical version of this guide, for developers. |

## What to expect (honest limits)

- **It sometimes answers the wrong topic.** In testing, it gave a reply that
  matched the topic about half the time. Slang questions are much better
  (57 out of 60 right). This is the price of a brain small enough to run on
  any computer.
- **It doesn't know facts.** It has no internet access and can't look things
  up. If you ask a general knowledge question, it may make up an answer.
- **It forgets quickly.** Only the last three exchanges count.
- **Replies are short.** That's partly the 128-piece reading limit and partly
  on purpose, since short replies are easier for learners.
- **The English coach catches common mistakes, not all of them.** It's built
  to never be wrong rather than to catch everything.

Every one of these gets better with more and better training data, which is
exactly what the "Learning from users" process is for.

## Glossary

- **Language model**: a program that guesses the next piece of text. ChatBot's
  brain is one.
- **GPT**: Generative Pre-trained Transformer, the type of language model used
  here.
- **Word piece (token)**: the small chunks of text the model reads and writes.
- **Training**: showing the model examples over and over until its guesses get
  good.
- **Loss**: a score for how wrong the model's guesses are. Lower is better.
- **Parameters**: the internal settings that training adjusts. ChatBot has
  about 2.9 million.
- **Checkpoint**: a saved copy of the trained model at some point in time.
- **Fine-tuning**: a short extra round of training on new examples, starting
  from an already trained model.
- **Dataset**: a collection of examples used for training.
- **Server**: the program running in the black window. It receives messages
  from the chat page and sends back the bot's replies.
- **Opt-in**: a user has to actively say yes before something happens (here,
  saving their chats).
