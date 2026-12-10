# Scriptorium — Copyright (c) 2026 House of Solance. PolyForm Noncommercial 1.0.0. Required Notice: Copyright (c) 2026 House of Solance (https://github.com/SolanceLab)
"""Review the field values the nightly run suggests.

    python3 review.py --out found list
    python3 review.py --out found --cards people accept N
    python3 review.py --out found dismiss N
    python3 review.py --out found remove-fact KEY N
    python3 review.py --out found edit-fact KEY N "new text"
    python3 review.py --out found held
    python3 review.py --out found keep-held ID
    python3 review.py --out found drop-held ID
    python3 review.py --out found set-fact-private KEY N on|off
    python3 review.py --out found --cards people set-card-private KEY on|off
    python3 review.py --out found --cards people add-fact KEY "text"
    (remove-fact, edit-fact and set-fact-private take --expect FINGERPRINT before the action: refused if fact N is no
    longer that fact; set-card-private and add-fact need --cards, the folder of person cards)

`list` prints the pending suggestions, each with its number, the person, the value and the exact words it rests on.
A proposed new person (`write_people.py --propose`) is listed too: `accept N` creates their card in --cards,
`dismiss N` keeps them from being proposed again.
`accept N` writes the value into OUT/fields/<key>.json (a file write_people never rewrites; the card in --cards must
exist) and marks the suggestion accepted. `dismiss N` marks it dismissed (it is not suggested again). Facts need no
review: they sit in facts/<key>.json; `remove-fact KEY N` deletes the Nth fact (counting from 1) of that person; `edit-fact KEY N TEXT` replaces
its text and marks it edited (its quote and source stay).
Every fact on a person carries `private` (true or false); a fact without it is private. `set-fact-private KEY N on|off`
flips one fact. `set-card-private KEY on|off` is the card's one switch: it sets every fact of that person (in
facts/<key>.json and on the card) and the card's saved default `all_private`, which every writer gives new facts. The
card's identity (name, nicknames, pronouns, accounts and chat ids) has no flag and is never changed by it.
`add-fact KEY TEXT` adds a fact typed by hand to that person (the card must exist); it starts as the card's saved
default.
`held` prints (as JSON) the facts the nightly run set aside as "check by hand" (rejected.jsonl) that you have not decided
on. `keep-held ID` adds one to the person's facts, `drop-held ID` forgets it; either way it is remembered in
OUT/held_decided.json and never listed again.
"""
import argparse
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import write_memories as wm  # noqa: E402
import suggest_fields as sf  # noqa: E402
import nightly  # noqa: E402


LOCK_WAIT = 30.0


def load(out):
    path = os.path.join(out, "suggestions.json")
    try:
        with open(path, encoding="utf-8") as f:
            sugs = json.load(f)
    except FileNotFoundError:
        return path, []
    if not isinstance(sugs, list):
        raise ValueError("%s is not a list" % path)
    return path, sugs


def find_pending(sugs, n):
    for s in sugs:
        if isinstance(s, dict) and s.get("n") == n:
            if s.get("status") != "pending":
                raise ValueError("suggestion %d is already %s" % (n, s.get("status")))
            return s
    raise ValueError("no suggestion numbered %d" % n)


def safe_key(key):
    try:
        return nightly.safe_key(key)
    except nightly.NightlyError as e:
        raise ValueError(str(e))


def apply_to_card(cards_dir, out, sug):
    """Keep an accepted value in OUT/fields/<key>.json; the card file is only checked, never rewritten."""
    key = safe_key(sug.get("person_id") or "")
    path = os.path.join(cards_dir, "person-%s.json" % key)
    if os.path.islink(path) or not os.path.isfile(path):
        raise ValueError("no card file %s" % path)
    with open(path, encoding="utf-8") as f:
        if not isinstance(json.load(f), dict):
            raise ValueError("%s is not a card" % path)
    fpath = os.path.join(out, "fields", key + ".json")
    try:
        with open(fpath, encoding="utf-8") as f:
            fields = json.load(f)
    except FileNotFoundError:
        fields = {}
    if not isinstance(fields, dict):
        raise ValueError("%s is not an object" % fpath)
    field, value = sug["field"], sug["value"]
    if field not in sf.FIELDS:
        raise ValueError("unknown field %r" % field)
    if field in sf.LIST_FIELDS:
        cur = fields.setdefault(field, [])
        if value not in cur:
            cur.append(value)
    else:
        fields[field] = value
    os.makedirs(os.path.dirname(fpath), exist_ok=True)
    wm.write_atomic(fpath, fields)


def fact_fp(f):
    """A short fingerprint of a fact's own words (quote and text) and its saved id when it has one, so a change can say
    which fact it means even when two read the same."""
    import hashlib
    q = f.get("quote") if isinstance(f, dict) and isinstance(f.get("quote"), str) else ""
    t = f.get("fact") if isinstance(f, dict) and isinstance(f.get("fact"), str) else ""
    i = f.get("id") if isinstance(f, dict) and isinstance(f.get("id"), str) else ""
    return hashlib.sha1((q + "\0" + t + ("\0" + i if i else "")).encode("utf-8")).hexdigest()[:12]


def check_expect(facts, n, expect):
    if expect is not None and fact_fp(facts[n - 1]) != expect:
        raise ValueError("fact %d has changed since you loaded it; reload and try again" % n)


def remove_fact(out, key, n, expect=None):
    key = safe_key(key)
    path = os.path.join(out, "facts", key + ".json")
    try:
        with open(path, encoding="utf-8") as f:
            facts = json.load(f)
    except FileNotFoundError:
        raise ValueError("no facts file %s" % path)
    if not isinstance(facts, list):
        raise ValueError("%s is not a list" % path)
    if not 1 <= n <= len(facts):
        raise ValueError("%s has %d facts; no fact %d" % (key, len(facts), n))
    check_expect(facts, n, expect)
    del facts[n - 1]
    wm.write_atomic(path, facts)


def edit_fact(out, key, n, text, expect=None):
    key = safe_key(key)
    raw = str(text)
    text = " ".join(raw.split())
    if not text:
        raise ValueError("the fact text is empty")
    path = os.path.join(out, "facts", key + ".json")
    try:
        with open(path, encoding="utf-8") as f:
            facts = json.load(f)
    except FileNotFoundError:
        raise ValueError("no facts file %s" % path)
    if not isinstance(facts, list):
        raise ValueError("%s is not a list" % path)
    if not 1 <= n <= len(facts) or not isinstance(facts[n - 1], dict):
        raise ValueError("%s has %d facts; no fact %d" % (key, len(facts), n))
    check_expect(facts, n, expect)
    # An authored note keeps its words as typed, line breaks and all.
    facts[n - 1]["fact"] = raw if facts[n - 1].get("origin") == "authored" else text
    facts[n - 1]["status"] = "edited"
    wm.write_atomic(path, facts)


def card_path(cards_dir, key):
    path = os.path.join(cards_dir, "person-%s.json" % key)
    if os.path.islink(path) or not os.path.isfile(path):
        raise ValueError("no card file %s" % path)
    return path


def card_default(cards_dir, key):
    """The card's saved default for new facts: True (private) unless the card says false. No card: private."""
    if not cards_dir:
        return True
    path = os.path.join(cards_dir, "person-%s.json" % key)
    if os.path.islink(path):
        return True
    try:
        with open(path, encoding="utf-8") as f:
            doc = json.load(f)
    except (OSError, ValueError):
        return True
    return not (isinstance(doc, dict) and doc.get("all_private") is False)


def _read_facts(out, key, missing_ok=False):
    path = os.path.join(out, "facts", key + ".json")
    try:
        with open(path, encoding="utf-8") as f:
            facts = json.load(f)
    except FileNotFoundError:
        if missing_ok:
            return path, []
        raise ValueError("no facts file %s" % path)
    if not isinstance(facts, list):
        raise ValueError("%s is not a list" % path)
    return path, facts


def set_fact_private(out, key, n, private, expect=None):
    key = safe_key(key)
    path, facts = _read_facts(out, key)
    if not 1 <= n <= len(facts) or not isinstance(facts[n - 1], dict):
        raise ValueError("%s has %d facts; no fact %d" % (key, len(facts), n))
    check_expect(facts, n, expect)
    facts[n - 1]["private"] = bool(private)
    wm.write_atomic(path, facts)


def set_card_private(cards_dir, out, key, private):
    """The card's one switch: every current fact and the saved default for new ones. Identity is left as it is."""
    key = safe_key(key)
    path = card_path(cards_dir, key)
    with open(path, encoding="utf-8") as f:
        card = json.load(f)
    if not isinstance(card, dict):
        raise ValueError("%s is not a card" % path)
    fpath, facts = _read_facts(out, key, missing_ok=True)
    before = [dict(f) if isinstance(f, dict) else f for f in facts]
    for fact in facts:
        if isinstance(fact, dict):
            fact["private"] = bool(private)
    for item in card.get("memories") or []:
        if isinstance(item, dict):
            item["private"] = bool(private)
    card["all_private"] = bool(private)
    # Facts first, card last; a failed card write puts the facts back, so the two never disagree.
    had_facts = os.path.exists(fpath)
    if had_facts:
        wm.write_atomic(fpath, facts)
    try:
        wm.write_atomic(path, card)
    except BaseException as card_error:
        if had_facts:
            try:
                wm.write_atomic(fpath, before)
            except BaseException as rollback_error:
                raise OSError("could not save the card (%s), and could not put the facts back (%s): %s may no "
                              "longer match its card" % (card_error, rollback_error, fpath)) from card_error
        raise


def add_fact(cards_dir, out, key, text, today=None):
    """A note typed by the owner, kept word for word. It starts as the card's saved default, like every new fact."""
    key = safe_key(key)
    text = str(text)
    if not text.strip():
        raise ValueError("the fact text is empty")
    card_path(cards_dir, key)
    path, facts = _read_facts(out, key, missing_ok=True)
    # Only the owner's own earlier notes count as repeats: the same words found in a chat are a separate item.
    same = " ".join(text.split()).lower()
    if any(isinstance(f, dict) and (f.get("origin") == "authored" or f.get("source") == "added by hand")
           and " ".join(str(f.get("fact") or "").split()).lower() == same for f in facts):
        raise ValueError("%s already has that fact" % key)
    facts.append({"fact": text, "quote": "", "source": "added by hand", "origin": "authored", "author": "owner",
                  "said_on": today or time.strftime("%Y-%m-%d"), "private": card_default(cards_dir, key)})
    os.makedirs(os.path.dirname(path), exist_ok=True)
    wm.write_atomic(path, facts)


def held_id(item):
    """A short id for a set-aside fact: the same person, words and message always give the same id."""
    import hashlib
    raw = "\0".join([str(item.get("person_id")), str(item.get("fact")), str(item.get("message_id") or "")])
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:12]


def _held_items(out):
    """Every set-aside fact in OUT/rejected.jsonl (one per id): the engine turned it away with "check by hand"."""
    found = {}
    try:
        with open(os.path.join(out, "rejected.jsonl"), encoding="utf-8") as f:
            lines = f.readlines()
    except FileNotFoundError:
        return found
    for line in lines:
        try:
            r = json.loads(line)
        except ValueError:
            continue
        item = r.get("item") if isinstance(r, dict) else None
        if not (isinstance(r, dict) and r.get("source") == "engine" and isinstance(r.get("reason"), str)
                and "check by hand" in r["reason"] and isinstance(item, dict)):
            continue
        fact = item.get("fact")
        if not (isinstance(fact, str) and fact.strip() and item.get("person_id") not in (None, "")):
            continue
        found.setdefault(held_id(item), (r, item))
    return found


def _decided(out):
    try:
        with open(os.path.join(out, "held_decided.json"), encoding="utf-8") as f:
            d = json.load(f)
    except FileNotFoundError:
        return {}
    if not isinstance(d, dict):
        raise ValueError("%s is not an object" % os.path.join(out, "held_decided.json"))
    return d


def held_list(out):
    done = _decided(out)
    res = []
    for hid, (r, item) in _held_items(out).items():
        if hid in done:
            continue
        res.append({"id": hid, "person_id": str(item["person_id"]), "person_name": item.get("name") or "",
                    "fact": item["fact"], "why": item.get("why") or r.get("reason"), "quote": item.get("quote") or "",
                    "message_id": item.get("message_id"), "at": r.get("at")})
    return res


def decide_held(out, hid, keep, cards_dir=None):
    held = _held_items(out)
    if hid not in held:
        raise ValueError("no set-aside fact %s" % hid)
    done = _decided(out)
    if hid in done:
        raise ValueError("set-aside fact %s is already %s" % (hid, done[hid]))
    r, item = held[hid]
    if keep:
        key = safe_key(str(item["person_id"]))
        private = card_default(cards_dir, key)
        path = os.path.join(out, "facts", key + ".json")
        try:
            with open(path, encoding="utf-8") as f:
                facts = json.load(f)
        except FileNotFoundError:
            facts = []
        if not isinstance(facts, list):
            raise ValueError("%s is not a list" % path)
        new = {"fact": " ".join(item["fact"].split()), "quote": item.get("quote") or "", "source": "chat",
               "origin": "chats", "private": private}
        if item.get("message_id") not in (None, ""):
            new["message_ids"] = [item["message_id"]]
        # No said_on: the set-aside item does not carry the message date, and r["at"] is only when it was set aside.
        if nightly._key_fact(dict(new, person_id=item["person_id"])) not in {
                nightly._key_fact(dict(h, person_id=item["person_id"])) for h in facts if isinstance(h, dict)}:
            facts.append(new)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            wm.write_atomic(path, facts)
    done[hid] = "kept" if keep else "dropped"
    wm.write_atomic(os.path.join(out, "held_decided.json"), done)


class Busy(Exception):
    pass


class RunLock:
    """The nightly run's own lock file (OUT/.lock): wait up to 30 s, then give up."""

    def __init__(self, out, wait=30.0):
        self.path, self.wait, self.fd, self.fallback = os.path.join(out, ".lock"), wait, None, False

    def __enter__(self):
        os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        end = time.monotonic() + self.wait
        try:
            import fcntl
        except ImportError:                     # no fcntl (Windows): the same <lock>.run file nightly.py creates
            self.fallback = True
            while True:
                try:
                    self.fd = nightly.create_run_file(self.path + ".run")
                    return self
                except FileExistsError:
                    if time.monotonic() >= end:
                        raise Busy("the nightly run is busy; try again")
                    time.sleep(0.2)
        self.fd = os.open(self.path, os.O_RDWR | os.O_CREAT, 0o600)
        while True:
            try:
                fcntl.flock(self.fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                return self
            except OSError:
                if time.monotonic() >= end:
                    os.close(self.fd)
                    self.fd = None
                    raise Busy("the nightly run is busy; try again")
                time.sleep(0.2)

    def __exit__(self, *exc):
        if self.fd is not None:
            os.close(self.fd)
            if self.fallback:
                try:
                    os.remove(self.path + ".run")
                except OSError:
                    pass


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", required=True, help="the nightly run's folder")
    ap.add_argument("--cards", default=None, help="the folder of person cards (needed for accept, set-card-private and add-fact)")
    ap.add_argument("--expect", default=None, help="for remove-fact, edit-fact and set-fact-private: the fact's fingerprint; a different fact at that number is refused")
    ap.add_argument("action", choices=["list", "accept", "dismiss", "remove-fact", "edit-fact", "held", "keep-held", "drop-held",
                                       "set-fact-private", "set-card-private", "add-fact"])
    ap.add_argument("rest", nargs="*", help="N for accept and dismiss; KEY N for remove-fact; KEY N TEXT for edit-fact; KEY N on|off for set-fact-private; KEY on|off for set-card-private; KEY TEXT for add-fact")
    a = ap.parse_args(argv)
    a.number = a.key = a.text = None
    if a.rest[:1] == ["--"]:                    # older Pythons keep the "--" that guards a value starting with a dash
        a.rest = a.rest[1:]
    try:
        if a.action in ("accept", "dismiss") and len(a.rest) == 1:
            a.number = int(a.rest[0])
        elif a.action == "remove-fact" and len(a.rest) == 2:
            a.key, a.number = a.rest[0], int(a.rest[1])
        elif a.action in ("list", "held") and not a.rest:
            pass
        elif a.action in ("keep-held", "drop-held") and len(a.rest) == 1:
            a.key = a.rest[0]
        elif a.action == "add-fact" and len(a.rest) == 2:
            a.key, a.text = a.rest
        elif a.action == "edit-fact" and len(a.rest) == 3:
            a.key, a.number, a.text = a.rest[0], int(a.rest[1]), a.rest[2]
        elif a.action == "set-fact-private" and len(a.rest) == 3 and a.rest[2] in ("on", "off"):
            a.key, a.number, a.text = a.rest[0], int(a.rest[1]), a.rest[2]
        elif a.action == "set-card-private" and len(a.rest) == 2 and a.rest[1] in ("on", "off"):
            a.key, a.text = a.rest
        else:
            raise ValueError
    except ValueError:
        ap.error("%s needs %s" % (a.action, "KEY N TEXT" if a.action == "edit-fact" else "KEY TEXT" if a.action == "add-fact" else "KEY N on|off"
                                  if a.action == "set-fact-private" else "KEY on|off" if a.action == "set-card-private" else "KEY N" if a.action == "remove-fact" else "an id" if a.action.endswith("-held") else "a number" if a.action not in ("list", "held") else "nothing more"))
    if a.action in ("accept", "set-card-private", "add-fact") and not a.cards:
        ap.error("%s needs --cards (the folder of person cards)" % a.action)
    try:
        if a.action in ("list", "held"):
            return act(a)
        with RunLock(a.out, LOCK_WAIT):
            return act(a)
    except Busy as e:
        print("review: %s" % e, file=sys.stderr)
        return 1
    except (ValueError, OSError) as e:
        print("review: %s" % e, file=sys.stderr)
        return 1


def act(a):
    if a.action == "held":
        print(json.dumps(held_list(a.out), ensure_ascii=False))
        return 0
    if a.action in ("keep-held", "drop-held"):
        decide_held(a.out, a.key, a.action == "keep-held", a.cards)
        print("%s %s" % ("kept" if a.action == "keep-held" else "dropped", a.key))
        return 0
    if a.action == "edit-fact":
        edit_fact(a.out, a.key, a.number, a.text, a.expect)
        print("edited fact %d of %s" % (a.number, a.key))
        return 0
    if a.action == "add-fact":
        add_fact(a.cards, a.out, a.key, a.text)
        print("added a fact to %s" % a.key)
        return 0
    if a.action == "set-fact-private":
        set_fact_private(a.out, a.key, a.number, a.text == "on", a.expect)
        print("fact %d of %s is now %s" % (a.number, a.key, "private" if a.text == "on" else "shared"))
        return 0
    if a.action == "set-card-private":
        set_card_private(a.cards, a.out, a.key, a.text == "on")
        print("every fact of %s is now %s" % (a.key, "private" if a.text == "on" else "shared"))
        return 0
    if a.action == "remove-fact":
        remove_fact(a.out, a.key, a.number, a.expect)
        print("removed fact %d of %s" % (a.number, a.key))
        return 0
    path, sugs = load(a.out)
    if a.action == "list":
        pend = [s for s in sugs if isinstance(s, dict) and s.get("status") == "pending"]
        if not pend:
            print("nothing waiting")
        for s in pend:
            if s.get("kind") == "person":
                facts = (s.get("value") or {}).get("facts") or []
                print("%d. new person: %s (in %s notes)" % (s["n"], s.get("name"), s.get("mentions")))
                for f in facts[:3]:
                    print("     %s\n     \"%s\"" % (f.get("fact"), f.get("quote")))
                continue
            print("%d. %s: %s = %s\n     \"%s\"  (%s, %s)" % (
                s["n"], s.get("name"), s.get("field"), json.dumps(s.get("value"), ensure_ascii=False),
                s.get("quote"), s.get("source"), s.get("said_on")))
        return 0
    s = find_pending(sugs, a.number)
    if a.action == "accept":
        if s.get("kind") == "person":         # card first: a failure leaves the suggestion pending
            import propose_people
            propose_people.add_card(a.cards, a.out, s)
        else:
            apply_to_card(a.cards, a.out, s)
        s["status"] = "accepted"
    else:
        s["status"] = "dismissed"
    wm.write_atomic(path, sugs)
    print("%s %d" % (s["status"], a.number))
    return 0


if __name__ == "__main__":
    sys.exit(main())
