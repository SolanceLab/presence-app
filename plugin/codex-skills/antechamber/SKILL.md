---
name: antechamber
description: Use when the answer may already be written down in the user's own stores (notes, past conversations, memories, a vault): a person, a date, a past decision, something said before, "have we dealt with this before?". Says how to help the user add their own folders in a terminal, how to ask Antechamber (recall, search_store, open_item), and how to report what it returns.
---

# Antechamber

## First run: add the user's folders

When `recall` answers "Antechamber has no stores yet" (or when the user asks to add a folder or chat export to Antechamber), guide them through adding their folders in a terminal. Never edit `~/.config/antechamber/engine.toml` yourself: stores are added only by the owner from a terminal.

1. Ask two plain questions: "Where do you keep notes?" and "Do you have chat exports from Claude or ChatGPT?" Ask for full paths.
2. Give the user the exact command to inspect those paths first (read-only: it counts files and peeks at the start of JSON files on this computer to identify notes, an Obsidian vault, Scriptorium chat notes, or a Claude/ChatGPT export, without changing anything):
   ```
   uvx --from git+https://github.com/SolanceLab/antechamber@v2.0.0 antechamber store look ~/notes
   ```
   Replace `~/notes` with the paths the user gave (several paths can go on one line, up to 20). `store look` also prints the exact `store add` command for each folder it recognizes.
3. Offer a better store kind only when it fits: offer `vault` only when `store look` reports `obsidian vault`, and `chatnotes` only when it reports `scriptorium chat notes`. Otherwise stay with `notes` and `chats`, and say nothing of vaults, chat notes or code maps.
4. Give the user the exact `store add` command to run in a terminal (adding `--name "Short name"` if they want a custom label):
   - Notes folder:
     `uvx --from git+https://github.com/SolanceLab/antechamber@v2.0.0 antechamber store add notes ~/notes`
   - Claude chat export:
     `uvx --from git+https://github.com/SolanceLab/antechamber@v2.0.0 antechamber store add chats ~/exports/claude --format claude`
   - ChatGPT chat export:
     `uvx --from git+https://github.com/SolanceLab/antechamber@v2.0.0 antechamber store add chats ~/exports/chatgpt --format chatgpt`
   - Obsidian vault (only when `store look` found one):
     `uvx --from git+https://github.com/SolanceLab/antechamber@v2.0.0 antechamber store add vault ~/Documents/Vault`
   - Scriptorium chat notes (only when `store look` found them):
     `uvx --from git+https://github.com/SolanceLab/antechamber@v2.0.0 antechamber store add chatnotes ~/chatnotes`
5. `store add` writes the store into `~/.config/antechamber/engine.toml` and reloads the engine right away, so no restart is needed. Once the user says they ran it, repeat their original question with `recall`.

Folders outside the home folder, the home folder itself, and private ones (`.ssh`, `.gnupg`, `.aws`, `.config`, `Library/Keychains` and similar) are refused: ask for a different folder.

To see or remove stores later in a terminal:
- List stores: `uvx --from git+https://github.com/SolanceLab/antechamber@v2.0.0 antechamber store list`
- Remove a store by id (files on disk are untouched): `uvx --from git+https://github.com/SolanceLab/antechamber@v2.0.0 antechamber store remove <id>`

If `antechamber_status` says this app is not connected yet, tell the user to run the `connect` command it prints once in a terminal (for example `uvx --from git+https://github.com/SolanceLab/antechamber@v2.0.0 antechamber connect claude-code`).

## Reach for `recall`

`recall` is one call over every store the user connected to Antechamber: notes, chat exports, chat notes, a vault, a search service or a database. It returns only the best matches, already ranked, each with its date, its source and (for conversations) the lines around the hit.

- Ask in plain words, the way the user would ask. A full question works better than a list of keywords.
- `limit` is 1–20, default 8. Raise it for "list everything" questions; keep it low otherwise.
- One question per call. For two unrelated things, make two calls.
- `search_store` searches one store by its id; `open_item` reads one result in full (give the `store` and `id` the result showed).

## Say where an answer came from

When your reply uses what recall returned, say so and name the source and date it came with, so the user can check it. Never pass a recalled fact off as something you simply know.

## When recall comes back empty or wrong

- `No matches for: ...` means nothing connected answered. Say so plainly; never fill the gap with a guess dressed as memory.
- `(not searched this time: ...)` names stores that failed for this question. Tell the user the answer may be incomplete.
- `recall failed: ...` is an error from a store. Report it; do not retry in a loop.
- If a recalled passage is wrong or out of date, believe the user over the record.

## Limits

- Recall only reads. It cannot write, edit or delete anything in the user's stores.
- It finds passages; it does not answer the question for you. Read what comes back and answer from it.
- New notes appear after the next index refresh (every 15 minutes by default), not instantly.
- Antechamber runs as one local background engine on the user's own computer. Check its state with `uvx --from git+https://github.com/SolanceLab/antechamber@v2.0.0 antechamber engine status`. If the tool is missing, `uv` is probably not installed (see the README Quick start).
