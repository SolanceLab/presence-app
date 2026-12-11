# Scriptorium — Copyright (c) 2026 House of Solance. PolyForm Noncommercial 1.0.0. Required Notice: Copyright (c) 2026 House of Solance (https://github.com/SolanceLab)
"""The owner notebook. The CLI and dashboard use the same locked mutations."""

import argparse
import datetime as dt
import json
import os
from pathlib import Path
import sys
import uuid

import roster as rr
from write_notes import write_atomic


# The id of the section older notebooks kept private facts in. `resort` empties it.
PRIVATE = "private"
DEFAULT_SECTIONS = (
    ("about", "About me"), ("work", "Work and projects"),
    ("interests", "Interests"), ("preferences", "Preferences"),
    ("routines", "Routines"),
)


def read(out):
    empty = {
        "sections": [{"id": key, "name": name, "starting_page": ""}
                     for key, name in DEFAULT_SECTIONS],
        "facts": [], "removed": [], "allowed_channels": [], "processed": [],
    }
    doc = rr.read_json(Path(out) / "you.json", empty)
    if not isinstance(doc, dict) or any(not isinstance(doc.get(k), list)
                                        for k in ("sections", "facts", "removed", "processed")):
        raise rr.RosterError("invalid notebook")
    if "allowed_channels" not in doc:
        # Legacy notebooks that only stored excluded_channels fail closed.
        doc["allowed_channels"] = []
    elif not isinstance(doc["allowed_channels"], list):
        raise rr.RosterError("invalid notebook")
    for fact in doc["facts"]:
        # Only an explicit false makes a fact public.
        if fact.get("private") is not False:
            fact["private"] = True
    # What a new fact starts as; only an explicit false makes new facts start shared.
    doc["all_private"] = doc.get("all_private") is not False
    return doc


def new_fact_private(doc):
    """The notebook's saved default, for a fact a writer is about to add."""
    return doc.get("all_private") is not False


def view(doc):
    # Older notebooks still carry a privacy flag on sections; it means nothing now.
    sections = [{k: v for k, v in section.items() if k != "private"} for section in doc["sections"]]
    return {"sections": sections, "facts": doc["facts"], "allowed_channels": doc["allowed_channels"],
            "all_private": new_fact_private(doc)}


def update(out, change):
    """Read the latest notebook under lock and replace it in one operation."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True, mode=0o700)
    with rr.Lock(str(out / ".you.lock")):
        doc = read(out)
        result = change(doc)
        write_atomic(out / "you.json", doc)
    return result


def checked(state, why):
    """A fact's meaning check; a fact with no "check" has not been checked."""
    return {"state": state, "why": why, "checked_on": dt.date.today().isoformat()}


def find(entries, key, kind):
    entry = next((entry for entry in entries if entry["id"] == key), None)
    if entry is None:
        raise rr.RosterError("unknown " + kind)
    return entry


def nonempty(value, label):
    if not isinstance(value, str) or not value.strip():
        raise rr.RosterError(label + " is required")
    return value.strip()


def unique_name(sections, value, except_id=None):
    name = nonempty(value, "section name")
    if any(s["name"].casefold() == name.casefold() and s["id"] != except_id for s in sections):
        raise rr.RosterError("a section already has that name")
    return name


def apply(doc, patch):
    if not isinstance(patch, dict):
        raise rr.RosterError("expected a notebook change")
    op = patch.get("op")
    key = patch.get("id")
    if op == "add_section":
        name = unique_name(doc["sections"], patch.get("name"))
        doc["sections"].append({"id": uuid.uuid4().hex, "name": name, "starting_page": ""})
    elif op == "update_section":
        section = find(doc["sections"], key, "section")
        if "private" in patch:
            raise rr.RosterError("privacy is set on each fact")
        if "name" in patch:
            section["name"] = unique_name(doc["sections"], patch["name"], key)
    elif op == "save_starting_page":
        section = find(doc["sections"], key, "section")
        if not isinstance(patch.get("text"), str):
            raise rr.RosterError("starting page text must be a string")
        section["starting_page"] = patch["text"]
    elif op == "set_allowed_channels":
        channels = patch.get("channels")
        if not isinstance(channels, list):
            raise rr.RosterError("expected a list of channel names")
        doc["allowed_channels"] = list(dict.fromkeys(nonempty(c, "channel name") for c in channels))
        doc.pop("excluded_channels", None)
    elif op == "set_all_private":
        # One switch for every fact: sets each current fact and what new facts start as, in one write.
        if type(patch.get("private")) is not bool:
            raise rr.RosterError("private must be true or false")
        doc["all_private"] = patch["private"]
        for fact in doc["facts"]:
            fact["private"] = patch["private"]
    elif op in ("edit_fact", "move_fact", "remove_fact", "keep_fact", "approve_fact", "set_private"):
        fact = find(doc["facts"], key, "fact")
        if op == "remove_fact":
            doc["facts"].remove(fact)
            doc["removed"].append({
                **{k: fact[k] for k in ("id", "section", "source", "quote", "message_keys")},
                "private": fact.get("private") is not False,
            })
        elif op == "edit_fact":
            # The owner's own words need no checking against the quote.
            fact.update(fact=nonempty(patch.get("text"), "fact text"), status="edited",
                        check=checked("ok", "edited by you"))
        elif op == "keep_fact":
            fact["check"] = checked("ok", "kept by you")
            fact["reviewed_on"] = dt.date.today().isoformat()
        elif op == "approve_fact":
            # A fact with no "reviewed_on" is unreviewed; only Approve and Keep set it.
            fact["reviewed_on"] = dt.date.today().isoformat()
        elif op == "set_private":
            if type(patch.get("private")) is not bool:
                raise rr.RosterError("private must be true or false")
            fact["private"] = patch["private"]
        else:
            section = find(doc["sections"], patch.get("section"), "section")
            fact.update(section=section["id"], status="edited")
    else:
        raise rr.RosterError("unknown notebook change")
    return view(doc)


def save(out, patch):
    return update(out, lambda doc: apply(doc, patch))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, help="nightly output folder")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("show")
    commands.add_parser("change", help="apply a notebook change from JSON on stdin")
    starting = commands.add_parser("save-starting-page", help="replace one named section's starting page from stdin")
    starting.add_argument("section", help="section id (see show)")
    resort_command = commands.add_parser(
        "resort", help='move the facts in an older notebook\'s "Private" section into the other sections')
    resort_command.add_argument("--model-cmd", default=os.environ.get("MEMORY_WRITER_CMD"))
    resort_command.add_argument("--api", action="store_true", help="bill the Anthropic API key")
    resort_command.add_argument("--model")
    resort_command.add_argument("--max-usd", type=float,
                                help="stop before the next estimated call would exceed this amount")
    resort_command.add_argument("--dry-run", action="store_true",
                                help="count facts and estimate the cost without calling a model")
    args = parser.parse_args(argv)
    try:
        if args.command == "resort":
            # Imported here: resort.py imports this module.
            import resort
            return resort.command(args, parser)
        if args.command == "show":
            doc = view(read(args.out))
        elif args.command == "change":
            doc = save(args.out, json.load(sys.stdin))
        else:
            save(args.out, {"op": "save_starting_page", "id": args.section, "text": sys.stdin.read()})
            return 0
    except rr.LockHeld:
        print("Notebook is busy. Try again.", file=sys.stderr)
        return 1
    except (OSError, ValueError, rr.RosterError) as e:
        print(str(e), file=sys.stderr)
        return 1
    print(json.dumps(doc, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
