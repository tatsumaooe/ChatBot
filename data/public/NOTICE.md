# Third-party data

`data/public_chat.txt` is built from the datasets below by
`data/import_public_data.py`. Each one was filtered (short, easy English,
safety and blocked-word checks, no AI or human-life claims from the bot),
reformatted into `User:` / `Bot:` lines and mixed with ChatBot's own data.
Keep this file with the product, and credit these sources wherever you list
licenses (an About page or app store listing works).

## Synthetic-Persona-Chat

- Source: Google, https://huggingface.co/datasets/google/Synthetic-Persona-Chat
- Paper: Jandaghi et al., "Faithful Persona-based Conversational Dataset
  Generation with Large Language Models" (2023)
- License: Creative Commons Attribution 4.0 (CC BY 4.0),
  https://creativecommons.org/licenses/by/4.0/
- Changes: filtered and reformatted as described above. Files used:
  `Synthetic-Persona-Chat_train.csv`, `New-Persona-New-Conversations.csv`.

## OpenAssistant Conversations (OASST2)

- Source: OpenAssistant, https://huggingface.co/datasets/OpenAssistant/oasst2
- License: Apache License 2.0, https://www.apache.org/licenses/LICENSE-2.0
- Changes: English, top-ranked single-paragraph replies only, filtered and
  reformatted. File used: `2023-11-05_oasst2_ready.messages.jsonl.gz`.

## Databricks Dolly 15k

- Source: Databricks, https://huggingface.co/datasets/databricks/databricks-dolly-15k
- License: Creative Commons Attribution-ShareAlike 3.0 (CC BY-SA 3.0),
  https://creativecommons.org/licenses/by-sa/3.0/
- Changes: open_qa, general_qa and brainstorming items without context,
  short answers only, filtered and reformatted.
- Share-alike: if you publish `data/public_chat.txt` or another dataset made
  from Dolly, it has to be under CC BY-SA too. Ask a lawyer how this applies
  to model weights in your market.
