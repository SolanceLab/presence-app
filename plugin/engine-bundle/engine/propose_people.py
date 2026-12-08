# Scriptorium — Copyright (c) 2026 House of Solance. PolyForm Noncommercial 1.0.0. Required Notice: Copyright (c) 2026 House of Solance (https://github.com/SolanceLab)
"""New people: someone who recurs in the chat notes but has no card is proposed in OUT/suggestions.json.

    python3 write_people.py --propose --export conversations.json --memories DIR --cards people --out found

The recurring-person pass of write_people runs over the notes (the model reads the notes, not the chats; the export
is read here only to check each quote). Anyone named on a card (name or nickname) or named as the owner is left out.
Nothing becomes a card until `review.py accept N`.

propose_new() is the nightly form: the model reads only the note files that are new or changed since the last pass
(OUT/propose-cursor.json), and code counts the chats naming each person across all the notes.
"""
import hashlib
import json
import os

import write_memories as wm
import write_people as wp
import found_in_chats as fc
import nightly
import review
import import_captures as importer
import roster as rr

MIN_CONVERSATIONS = 2
_SPEAKERS = ("user", "owner", "assistant")
CURSOR_FILE = "propose-cursor.json"
ASK_AKA = ("\nAlso give every item an `aka` field: the other names these memories use for that person, exactly as "
           "written ([] when there are none).\n")


def has_card(name, cards):
    """True when a card carries this name or nickname (found_in_chats' letters match), or the same card key."""
    letters, key = fc._letters(name), wp.person_key(name)
    return any((letters and any(fc._letters(n) == letters for n in fc.names_of(c)))
               or any(wp.person_key(n) == key for n in fc.names_of(c)) for c in cards)


def suggestion_id(name):
    return "person:" + wp.person_key(name)


def _names_in(names, record):
    return fc.name_in(names, "%s %s" % (record["summary"], record["excerpt"]))


def _other_names(people, aka, memories, owners):
    """{key: the nicknames to trust}: written in the notes just read, not a speaker or the owner, and claimed by one
    person only."""
    mine = {fc._letters(o) for o in owners}
    claims = {}
    for key, names in aka.items():
        for n in names:
            if (len(fc._letters(n)) >= 2 and n.casefold() not in _SPEAKERS and fc._letters(n) not in mine
                    and any(_names_in([n], r) for r in memories)):
                claims.setdefault(fc._letters(n), {})[key] = n
    taken = {fc._letters(items[0]["person"]): key for key, items in people.items()}
    out = {}
    for letters, by_key in claims.items():
        key, name = next(iter(by_key.items()))
        if len(by_key) == 1 and taken.get(letters, key) == key:
            out.setdefault(key, []).append(name)
    return out


def proposals(people, memories, cards, owners=(), aka=None):
    """One proposal per person with checked facts, no card, and at least MIN_CONVERSATIONS conversations. With aka
    (the nightly form) a conversation also counts when its note names the person or one of those nicknames."""
    by_mid = {r["mid"]: r for r in memories}
    out = []
    for key, items in people.items():
        name = items[0]["person"]
        names = [name] + (aka or {}).get(key, [])
        mids = {m for it in items for m in it["memories_used"]}
        if aka is not None:
            mids |= {r["mid"] for r in memories if _names_in(names, r)}
        if len({by_mid[m]["cid"] for m in mids}) < MIN_CONVERSATIONS:
            continue
        if (name.casefold() in _SPEAKERS or any(has_card(n, cards) for n in names)
                or fc.is_owner_card({"name": name, "aka": names[1:]}, owners)):
            continue
        facts = []
        for it in items:
            latest = max((by_mid[m] for m in it["memories_used"]), key=lambda r: r["date"])
            facts.append({"fact": it["summary"], "quote": it["excerpt"], "said_on": it["source_session_date"],
                          "conversation_id": latest["cid"], "aspect": it["aspect"],
                          "source_line_ids": it["source_line_ids"]})
        out.append({"kind": "person", "id": suggestion_id(name), "person_id": key, "name": name,
                    "value": {"name": name, "facts": facts}, "mentions": len(mids)})
    return out


def store(out, cards_dir, found):
    """Append the proposals that are not already waiting or dismissed. Returns how many were added."""
    with review.RunLock(out, review.LOCK_WAIT):
        path, sugs = review.load(out)
        # an accepted proposal is not listed here: its card now answers for it
        seen = {s.get("id") for s in sugs
                if isinstance(s, dict) and s.get("kind") == "person" and s.get("status") != "accepted"}
        cards = nightly.load_person_cards(cards_dir, out)
        n = max([s["n"] for s in sugs if isinstance(s, dict) and isinstance(s.get("n"), int)] or [0])
        added = 0
        for p in found:
            if p["id"] in seen or has_card(p["name"], cards):
                continue
            seen.add(p["id"])
            n += 1
            added += 1
            sugs.append(dict(p, n=n, status="pending"))
        if added:
            wm.write_atomic(path, sugs)
    return added


def line_index(export=None, root=None, messages=(), tz=None):
    """({line id: text}, {line id: day}) to check quotes against: the saved chats in root (the copy notes are written
    from), the export, and messages from your own store. An id with two different texts among the saved chats is
    left out."""
    seen, text, when = {}, {}, {}

    def add(lid, body, at):
        lid = str(lid)
        seen.setdefault(lid, set()).add(body)
        text[lid] = body
        day = wm.local_day(at or "", tz)
        if day:
            when[lid] = day

    if root and os.path.isdir(root):
        for copies in importer.find_sources(root)[0].values():
            for m in importer.pick_source(copies)["messages"]:
                add(m["id"], m["text"], m.get("created_at"))
    for m in messages:
        add(m["id"], m["text"], m.get("said_at"))
    text = {k: v for k, v in text.items() if len(seen[k]) == 1}
    if export:
        exported, days = wp.export_index(export, tz)
        for lid, body in exported.items():
            if lid not in seen:
                text[lid] = body
                if lid in days:
                    when[lid] = days[lid]
    return text, when


def note_digests(memories):
    """{note file: a fingerprint of what it says}."""
    by_file = {}
    for r in memories:
        by_file.setdefault(r["file"], []).append([r["cid"], r["date"], r["lines"], r["summary"], r["excerpt"]])
    return {name: hashlib.sha256(json.dumps(sorted(rows, key=json.dumps)).encode()).hexdigest()
            for name, rows in by_file.items()}


def _checkable(memories, by_id):
    """The note files with at least one memory whose lines can be found. The others stay unread for a later pass."""
    return {r["file"] for r in memories if all(i in by_id for i in r["lines"])}


def _read_cursor(out):
    doc = rr.read_json(os.path.join(out, CURSOR_FILE), {})
    notes = doc.get("notes") if isinstance(doc, dict) else None
    return notes if isinstance(notes, dict) else {}


def _pass(index, memories, fresh, cards_dir, out, model_cmd, timeout, owners, incremental):
    """One model call over the note files in fresh, then store. The cursor is saved only after store() succeeds."""
    read = [r for r in memories if r["file"] in fresh]
    res = wp.write_people(None, None, None, model_cmd, timeout, min_sessions=1, min_memories=1, memories=read,
                          index=index, extra=ASK_AKA if incremental else "")
    if res.get("error"):
        return {"error": res["error"]}
    os.makedirs(out, exist_ok=True)
    aka = _other_names(res["people"], res["aka"], read, owners) if incremental else None
    found = proposals(res["people"], memories, nightly.load_person_cards(cards_dir, out), owners, aka)
    added = store(out, cards_dir, found)
    digests = note_digests(memories)
    done = {name: d for name, d in _read_cursor(out).items() if name in digests}
    done.update({name: digests[name] for name in fresh})
    wm.write_atomic(os.path.join(out, CURSOR_FILE), {"notes": done})
    return {"proposed": added, "recurring_without_card": len(found), "rejected": len(res["rejected"]),
            "cost_usd": round(sum(c.get("total_cost_usd") or 0 for c in res["calls"]), 4)}


def propose(export, mem_dir, cards_dir, out, model_cmd, timeout=900, tz=None, owners=()):
    """Every note, in one pass (the first pass over an archive); the nightly then starts from here."""
    index = wp.export_index(export, tz)
    memories = wp.load_memories(mem_dir)
    return _pass(index, memories, _checkable(memories, index[0]), cards_dir, out, model_cmd, timeout, owners, False)


def propose_new(mem_dir, cards_dir, out, model_cmd, timeout=900, tz=None, owners=(), *, export=None, root=None,
                source=None):
    """Only the notes that are new or changed since the cursor. None of those: no model call. Notes from fewer than
    MIN_CONVERSATIONS chats cannot propose anyone, so they wait, unread, until there are enough."""
    os.makedirs(out, exist_ok=True)
    with rr.Lock(os.path.join(out, ".propose.lock")):
        memories = wp.load_memories(mem_dir)
        if len({r["cid"] for r in memories}) < MIN_CONVERSATIONS:
            return {"proposed": 0}
        done = _read_cursor(out)
        fresh = {name for name, d in note_digests(memories).items() if done.get(name) != d}
        if fresh:
            index = line_index(export, root, source.read({}) if source is not None else (), tz)
            fresh &= _checkable(memories, index[0])
        if not fresh:
            return {"proposed": 0}
        return _pass(index, memories, fresh, cards_dir, out, model_cmd, timeout, owners, True)


def add_card(cards_dir, out, sug):
    """An accepted proposal becomes person-<key>.json, in the memory-file format every card reader uses."""
    value = sug.get("value") if isinstance(sug.get("value"), dict) else {}
    name = str(value.get("name") or "").strip()
    facts = [f for f in value.get("facts") or [] if isinstance(f, dict) and f.get("fact")]
    if not name or not facts:
        raise ValueError("this proposal has no name or no facts")
    key = review.safe_key(wp.person_key(name))
    path = os.path.join(cards_dir, "person-%s.json" % key)
    if os.path.lexists(path) or has_card(name, nightly.load_person_cards(cards_dir, out)):
        raise ValueError("%s already has a card" % name)
    items = [{"topic": name, "person": name, "aspect": f.get("aspect") or "from chat notes", "summary": f["fact"],
              "excerpt": f.get("quote") or "", "source_line_ids": f.get("source_line_ids") or [],
              "source_session_date": f.get("said_on"), "salience": 0.5, "valence": 0.0, "emotions": [],
              "context_tags": ["person-card"], "private": True} for f in facts]
    os.makedirs(cards_dir, exist_ok=True)
    wm.write_atomic(path, {"conversation_id": "person:%s" % key, "title": "%s (person card)" % name,
                           "session_date": max((i["source_session_date"] or "" for i in items), default=None),
                           "added_by_user": True, "all_private": True, "memories": items, "rejected": []})
