---
name: scriptorium
description: >-
  Use when someone wants notes written from their chat history, one card per person gathered
  from those notes, their roster kept up to date from new chats, to see their people,
  or to manage their You notebook.
  Not for the AI's own journal: that is written with the journal tools (journal-writing skill).
---

# Scriptorium

## First run: connect this app

Scriptorium runs as an add-on inside your one local Antechamber engine, through `antechamber-mcp --route scriptorium`. Never ask the person to start a separate server or paste a key.

- When `scriptorium_status` says Scriptorium is not connected or the add-on is not installed in the engine yet, tell the person to run once, in a terminal, the exact `connect` command it prints (which includes `--plugin scriptorium` and `--extension-dir`, for example `uvx --from git+https://github.com/SolanceLab/antechamber@v2.0.0 antechamber connect claude-code --plugin scriptorium --extension-dir <plugin-folder>/engine-bundle`).
- If the printed command shows `--extension-dir <dir>` (for example in Codex), pass this plugin's `engine-bundle` folder.
- **Upgrading from an older standalone install:** their existing notes and journal folder stay where they are. `connect` carries the folder's root into the engine automatically (from their earlier config or `SCRIPTORIUM_ROOT`, defaulting to `~/scriptorium`).

## Tools

Two extraction tools (plus the old name `write_memories`), plus `people_read` and `you_read`, all on the person's own computer:

- **`write_notes`** (its old name, `write_memories`, still works) turns a chat export (`conversations.json`, inside the Scriptorium folder) into one notes file per conversation. Each note keeps the exact words, the source lines, the real date, salience, valence and emotions, and was checked against the lines before it was kept. Notes are not the AI's journal: never copy them into the pen; the AI writes its journal itself. It writes at most 50 conversations per call (default 10) and skips finished ones, so call it again to continue a long export. Tell the person how many were finished, errored or empty from its last line.

If the server's tool list has no `write_notes`, the server is older than this skill: call `write_memories` with the same arguments; it writes the same files.

- **`write_people`** reads the notes files of one person's conversations and writes one card per recurring person (at least 2 conversations and 3 notes), each fact with its date.
- **`people_read`** lists person cards or reads one card (private facts appear only in rooms with private access).
- **`you_read`** reads the owner's You notebook (private facts appear only in rooms with private access).

Run on the person's computer from a Scriptorium checkout, not through MCP:

- **Keeping the roster up to date:** `python3 engine/nightly.py --export conversations.json --cards people --out found --owner "<their name>"` reads the messages newer than the last run. Facts land by themselves in `found/facts/`, each beside its exact words. Field values (birthday, place, work…) wait in `found/suggestions.json` until the person decides: `python3 engine/review.py --out found list`, then `accept N` or `dismiss N`. Never accept a suggestion for them. To run it every night, point them at `examples/cron.example` or `examples/launchd.plist.example`.
- **Seeing their people:** `make people-page CARDS=people OUT=found`, then http://127.0.0.1:8788/. It shows the cards, the facts found and the waiting suggestions, with Accept and Dismiss.
- **Writing their starting page:** list the You sections with `python3 engine/user_info.py --out found show`. Send the text of one section on standard input to `python3 engine/user_info.py --out found save-starting-page SECTION_ID`, using the same output folder as the dashboard. If you cannot run commands on their computer, draft the text for them to paste into that section of **You**.

To find a note again later, that is [Antechamber](https://github.com/SolanceLab/antechamber), Scriptorium's pair.

Limits to say plainly when they matter:

- `write_notes` and `write_people` read and write only inside the configured Scriptorium folder and run only in rooms with private access; a path outside it is refused.
- One write runs at a time.
- Pass a pinned model id (for example `claude-sonnet-5-5`) when the person wants a run they can repeat.
- Each conversation is one model call and costs a few cents; a person-card pass costs about ten cents.
- Emotions are shown with a note, never used to search. Ranking by salience or valence, fading and strengthening, and marking an older note as replaced are under development.
