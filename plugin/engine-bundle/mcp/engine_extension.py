# Scriptorium — Copyright (c) 2026 House of Solance. PolyForm Noncommercial 1.0.0. Required Notice: Copyright (c) 2026 House of Solance (https://github.com/SolanceLab)
"""Scriptorium's tools served by the engine (Antechamber's local service): POST /mcp/scriptorium.

Named in the engine's settings file:

    [service]
    extensions = ["engine_extension:register"]     # with this folder (mcp/) on the engine's import path
    [scriptorium]
    root = "~/scriptorium"      # the one folder the tools may read and write (or SCRIPTORIUM_ROOT)
    cards = "people"            # person cards, inside root (default "people")
    out = "found"               # the nightly run's folder, inside root (default "found")
    pen_timezone = "Asia/Jakarta"   # optional, as SCRIPTORIUM_PEN_TZ for the standalone server

Every call needs a room key from the engine (Authorization: Bearer <room key>, the badge in X-Antechamber-Badge),
checked by the engine's rooms module the same way as the engine's own /mcp. No key, an unknown or cancelled key, or a
badge from another room is refused. The writing agent is the key's badge (rooms.writer: the agent the owner bound to
that badge, never a name in the request); an `agent` or `writer` in the arguments is dropped. The agent is its
engine-issued id; its display name is only a label. Journals are keyed on the id, so one agent's badges in several
rooms share its journals and another agent with the same name never sees them (journal_owner). A journal from before
ids existed, kept under a display name, goes to an id only when the owner binds it (bind-legacy-journal). Notes write_notes makes carry
the id as their owner. Scriptorium's own agents list (SCRIPTORIUM_AGENTS, the standalone server's) is not used here. A
call that writes needs a badge. The writers over exports and folders (write_notes,
write_memories, write_people) run only for a room with private access (the owner's rooms); any other room gets the same error as for a
tool that does not exist, with or without a badge. Journal tools stay open to any room with a badge, written as the badge's agent.

The tools are mcp/server.py's (same handlers, same checks), plus two reads: people_read and you_read. A room without
private access gets identity fields (name, nicknames, pronouns, accounts, chat ids) and shared facts only; private facts are left
out with nothing in their place; that output is built from named fields only (SECTION_KEYS and the *_KEYS lists).
This route is local only: the engine's remote door admits POST /mcp alone.
Standard library only."""
import contextlib
import datetime as dt
import importlib
import importlib.util
import json
import os
import re
import sys
import tempfile
import threading
try:
    import fcntl
except ImportError:  # Windows: no fcntl, lock one byte with msvcrt instead
    fcntl = None
    import msvcrt

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)


def _load_server():
    """mcp/server.py, the tools and their handlers, loaded by its path: inside the engine another module may be
    called `server`. An already imported copy of this same file is reused."""
    path = os.path.join(HERE, "server.py")
    for name in ("server", "scriptorium_mcp_server"):
        mod = sys.modules.get(name)
        if mod is not None and os.path.realpath(getattr(mod, "__file__", "") or "") == os.path.realpath(path):
            return mod
    spec = importlib.util.spec_from_file_location("scriptorium_mcp_server", path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["scriptorium_mcp_server"] = mod
    spec.loader.exec_module(mod)
    return mod


server = _load_server()

PATH = "/mcp/scriptorium"
BADGE_HEADER = "X-Antechamber-Badge"
_rooms = None                 # the engine's rooms module, set by register()
_folders = {"cards": None, "out": None}

# A person card's fields that say who the person is. Every room may read them, so it knows who is speaking.
IDENTITY_KEYS = ("conversation_id", "title", "aka", "nicknames", "pronouns", "accounts", "discord_ids", "chat_ids")
# What a room with private access does not need from a card either: the writer's bookkeeping.
CARD_BOOKKEEPING = ("rejected", "calls", "writer")
# What a room without private access may receive, field by field. Output for such a room is built from these lists,
# never by deleting fields from the stored record, so a field added later stays out until it is named here.
ACCOUNT_KEYS = ("platform", "handle")              # an account inside a card's identity
YOU_FACT_KEYS = ("id", "section", "fact", "quote", "source", "said_on", "private")
PEOPLE_FACT_KEYS = ("fact", "quote", "source", "said_on", "private")
SECTION_KEYS = ("id", "name")                     # plus starting_page when the section is not a legacy private one
# Tools that run the writers over exports and folders (cards, notes, out, memories): owner's rooms only. Every
# server tool that is not a journal tool is one; a new tool there is owner-only until it is judged otherwise.
WRITER_TOOLS = {t["name"] for t in server.TOOLS}
EXTRA_TOOLS = [
    {"name": "people_read",
     "description": ("Read the person cards. Without `person`, lists who has a card. With `person` (a key from that "
                     "list), gives that card: who they are and the facts about them, each with its date and source. "
                     "Facts the owner keeps private appear only in rooms allowed to see them."),
     "inputSchema": {"type": "object", "properties": {
         "person": {"type": "string", "description": "The person's key, as people_read lists it."}},
         "additionalProperties": False}},
    {"name": "you_read",
     "description": ("Read the owner's notebook: what the owner has said about themselves, by section. Facts the "
                     "owner keeps private appear only in rooms allowed to see them."),
     "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False}},
]
READ_TOOLS = {t["name"] for t in EXTRA_TOOLS} | {name for name, (_, is_read) in server.JOURNAL_METHODS.items() if is_read} \
    | {old for old, new in server.PEN_ALIASES.items() if server.JOURNAL_METHODS[new][1]}


def _engine_modules():
    """Scriptorium's engine folder, appended (never prepended) so the engine's own modules always win."""
    path = os.path.join(REPO, "engine")
    if path not in sys.path:
        sys.path.append(path)


def _setting(service, name, default=None):
    get = getattr(getattr(service, "C", None), "get", None)
    value = get("scriptorium", name, None) if callable(get) else None
    return default if value in (None, "") else value


def _addon_root(root):
    """Validate the Scriptorium folder for the engine add-on; raise a plain Exception (never SystemExit)."""
    if not root:
        raise ValueError("Scriptorium folder is not configured; set [scriptorium] root or run connect again")
    try:
        return server.resolve_root(root)
    except FileNotFoundError:
        raise FileNotFoundError(
            f"Scriptorium folder is missing: {root} (create it, or run connect again)"
        ) from None
    except ValueError as e:
        raise ValueError(str(e)) from None


def configure(root, cards="people", out="found", timezone=None, rooms_module=None):
    """Point the shared tool handlers at `root` and remember the engine's rooms module. Raises a plain Exception
    (never SystemExit) when it cannot, so the engine skips the add-on and keeps serving."""
    global _rooms
    real = _addon_root(root)
    if REPO not in sys.path:
        sys.path.append(REPO)
    from engine.pen import LocalFilesPenStore
    _engine_modules()
    try:
        pen = LocalFilesPenStore(real, timezone)
    except (ValueError, KeyError) as e:
        raise ValueError("invalid pen timezone: " + str(e)) from e
    prev_root = server.Config.root
    server.Config.root = real
    try:
        cards_dir = server.inside_root(cards)
        out_dir = server.inside_root(out)
    except BaseException:
        server.Config.root = prev_root
        raise
    server.Config.key = ""
    server.Config.keys = {}
    server.Config.key_refs = {"ANTECHAMBER_MCP_KEY", "SCRIPTORIUM_MCP_KEY"}   # never handed to a writer's process
    server.Config.policy = (frozenset(), {}, {})     # each badge reads its own journals
    server.Config.fields, server.Config.history, server.Config.shared_tools = {}, False, {}
    server.Config.pen = pen
    _folders["cards"] = cards_dir
    _folders["out"] = out_dir
    _rooms = rooms_module if rooms_module is not None else importlib.import_module("rooms")


def register(service, rooms_module=None):
    """Called by the engine at start ([service] extensions). Mounts POST /mcp/scriptorium."""
    root = _setting(service, "root") or os.environ.get("SCRIPTORIUM_ROOT")
    configure(root, _setting(service, "cards", "people"), _setting(service, "out", "found"),
              _setting(service, "pen_timezone") or os.environ.get("SCRIPTORIUM_PEN_TZ"), rooms_module)
    service.add_post(PATH, route)


# ---- who is calling
def room_for(headers):
    """The engine's Caller for the request's room key and badge, or None (refused). Read the same way as the
    engine's /mcp: Bearer scheme case-insensitive, an unreadable registry admits no one."""
    token = _rooms.bearer_token(headers.get("Authorization") or "")
    if not token:
        return None
    try:
        return _rooms.default().identify(token, headers.get(BADGE_HEADER) or None)
    except (OSError, ValueError):
        return None


def badge_agent(caller):
    """The agent the caller's badge names, as rooms.writer gives it: {"id": the engine-issued agent id (the
    identity), "name": its display name (a label only)}. None when the key has no badge."""
    try:
        agent = _rooms.writer(caller)
    except PermissionError:
        return None
    if not isinstance(agent, dict) or not isinstance(agent.get("id"), str) or not agent["id"]:
        return None
    return agent


# ---- which journal folder an agent id writes to
AGENT_JOURNALS = ".agents.json"     # inside <root>/pen: a dot name is never an agent's folder
AGENT_JOURNALS_LOCK = ".agents.lock"
_journal_lock = threading.Lock()


def _journals_map_path():
    return os.path.join(server.Config.root, "pen", AGENT_JOURNALS)


@contextlib.contextmanager
def _journals_locked():
    """Held for the whole read, check and write of the agent journals record, across threads and across processes
    (the engine and the bind-legacy-journal command run separately)."""
    with _journal_lock:
        folder = os.path.join(server.Config.root, "pen")
        os.makedirs(folder, exist_ok=True)
        lock = os.path.join(folder, AGENT_JOURNALS_LOCK)
        if os.path.islink(lock):
            raise ValueError("invalid agent journals lock")
        fd = os.open(lock, os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0), 0o600)
        try:
            if fcntl:
                fcntl.flock(fd, fcntl.LOCK_EX)
            else:
                msvcrt.locking(fd, msvcrt.LK_LOCK, 1)
            try:
                yield
            finally:
                if fcntl:
                    fcntl.flock(fd, fcntl.LOCK_UN)
                else:
                    os.lseek(fd, 0, os.SEEK_SET)
                    msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
        finally:
            os.close(fd)


def _has_entries(folder):
    """Whether an agent's own journal folder holds anything it wrote (dot files are the store's locks and temps)."""
    if os.path.islink(folder):
        return True
    if not os.path.isdir(folder):
        return False
    for _, dirs, files in os.walk(folder):
        if any(not f.startswith(".") for f in files):
            return True
    return False


def _read_journals_map(path):
    try:
        if os.path.islink(path):
            raise ValueError("invalid agent journals record")
        with open(path, encoding="utf-8") as f:
            doc = json.load(f)
    except FileNotFoundError:
        return {}
    if not isinstance(doc, dict) or not isinstance(doc.get("agents"), dict) \
            or not all(isinstance(k, str) and isinstance(v, str) for k, v in doc["agents"].items()):
        raise ValueError("invalid agent journals record")
    return dict(doc["agents"])


def _write_journals_map(path, agents):
    folder = os.path.dirname(path)
    os.makedirs(folder, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".agents-", dir=folder)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump({"agents": agents}, f, ensure_ascii=False, indent=1)
        os.replace(tmp, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise


class _EmptyPenStore:
    """Read-only empty store for an agent with no journal folder yet: answers reads without touching disk."""
    keeps_history = True

    def collections(self, writer, *, visible=None):
        return []

    def list(self, writer, collection, pinned_only=False, day=None, limit=20, *, surface=None, visible=None):
        from engine.pen import validate_writer
        if type(pinned_only) is not bool or type(limit) is not int or limit < 1:
            raise ValueError("invalid list filters")
        if day is not None and (not isinstance(day, str) or dt.date.fromisoformat(day).isoformat() != day):
            raise ValueError("day must be YYYY-MM-DD")
        try:
            validate_writer(collection)
        except ValueError:
            raise ValueError("collection not found" if visible is not None else "invalid collection name") from None
        if visible is not None:
            raise ValueError("collection not found")
        return []

    def read(self, writer, id, version=None, *, visible=None):
        if version is not None and (type(version) is not int or version < 1) and visible is None:
            raise ValueError("invalid version")
        if not isinstance(id, str) or re.fullmatch(r"[0-9a-f]{32}", id) is None:
            raise ValueError("invalid id" if visible is None else "entry not found")
        raise ValueError("entry not found")

    def history(self, writer, id, *, visible=None):
        if not isinstance(id, str) or re.fullmatch(r"[0-9a-f]{32}", id) is None:
            raise ValueError("invalid id" if visible is None else "entry not found")
        raise ValueError("entry not found")


_EMPTY_PEN = _EmptyPenStore()


def journal_owner(agent, locked=False, *, create=True):
    """The journal folder (<root>/pen/<folder>) of an agent from rooms.writer. Recorded per agent id on its first
    write in <root>/pen/.agents.json (under <root>/pen/.agents.lock). When create is False (a read), returns None
    without recording anything if the agent has no folder yet. An agent's display name never decides it: a journal
    written before agent ids existed goes to an id only when the owner binds it (bind_legacy_journal, allowed until
    the id writes its first entry, then never changed); every other agent gets its own folder, named by its id."""
    from engine.pen import validate_writer
    agent_id = agent["id"]
    validate_writer(agent_id)
    path = _journals_map_path()
    if locked:                          # the caller already holds _journals_locked()
        return _journal_owner_locked(agent_id, path, create=create)
    if not create:
        return _read_journals_map(path).get(agent_id)
    with _journals_locked():
        return _journal_owner_locked(agent_id, path, create=True)


def _journal_owner_locked(agent_id, path, *, create=True):
    agents = _read_journals_map(path)
    if agent_id in agents:
        return agents[agent_id]
    if not create:
        return None
    if agent_id in agents.values():     # never two ids on one folder
        raise ValueError("this agent's journal is already taken")
    agents[agent_id] = agent_id
    _write_journals_map(path, agents)
    return agent_id


def bind_legacy_journal(name, agent_id):
    """The owner's act: hand the journal written before agent ids existed (<root>/pen/<name>) to one agent id.
    Allowed when the id has no journal recorded yet, or only its own default folder with nothing written in it (a
    read-only first use). Refused when the id has written entries under its own folder (they stay where they are),
    when it is already bound to an old journal, when another id holds that journal, or when there is no such
    journal. Never reachable from a room: only this function (and the command below) writes a binding."""
    from engine.pen import validate_writer
    validate_writer(agent_id)
    validate_writer(name)
    legacy = os.path.join(server.Config.root, "pen", name)
    if not os.path.isdir(legacy) or os.path.islink(legacy):
        raise ValueError("no journal named " + name)
    path = _journals_map_path()
    with _journals_locked():
        agents = _read_journals_map(path)
        if agent_id in agents:
            if agents[agent_id] != agent_id:
                raise ValueError("this agent already has a journal")
            if _has_entries(os.path.join(server.Config.root, "pen", agent_id)):
                raise ValueError("this agent already wrote entries in its own journal")
        if name in agents.values():
            raise ValueError("that journal already belongs to another agent")
        agents[agent_id] = name
        _write_journals_map(path, agents)


def main(argv=None):
    """python3 mcp/engine_extension.py bind-legacy-journal --root <scriptorium root> <old name> <agent id>"""
    import argparse
    ap = argparse.ArgumentParser(prog="engine_extension.py")
    sub = ap.add_subparsers(dest="command", required=True)
    b = sub.add_parser("bind-legacy-journal", help="give a journal from before agent ids to one agent id")
    b.add_argument("--root", default=os.environ.get("SCRIPTORIUM_ROOT"))
    b.add_argument("name")
    b.add_argument("agent_id")
    a = ap.parse_args(argv)
    server.Config.root = server.checked_root(a.root)
    if REPO not in sys.path:
        sys.path.append(REPO)
    try:
        bind_legacy_journal(a.name, a.agent_id)
    except (OSError, ValueError) as e:
        raise SystemExit(str(e))
    print("bound journal " + a.name + " to " + a.agent_id)


# ---- the two reads, with the room's private access applied
def _shared(item):
    return isinstance(item, dict) and item.get("private") is False


def _read_json(path):
    if os.path.islink(path):
        raise ValueError("not found")
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _pick(item, keys):
    return {k: item[k] for k in keys if k in item}


def _identity(card):
    """A card's identity fields only, each built from named parts: text, lists of text, and accounts as
    {platform, handle}. Anything else in them is left out."""
    shown = {}
    for k in IDENTITY_KEYS:
        if k not in card:
            continue
        v = card[k]
        if k == "accounts":
            v = [{f: a[f] for f in ACCOUNT_KEYS if isinstance(a.get(f), str)}
                 for a in (v if isinstance(v, list) else []) if isinstance(a, dict)]
        elif isinstance(v, list):
            v = [x for x in v if isinstance(x, (str, int)) and not isinstance(x, bool)]
        elif not isinstance(v, str):
            continue
        shown[k] = v
    return shown


def people_read(args, private_ok):
    import review
    cards = _folders["cards"]
    person = args.get("person")
    if person is None:
        listed = []
        for name in sorted(os.listdir(cards)) if os.path.isdir(cards) else []:
            if not (name.startswith("person-") and name.endswith(".json")):
                continue
            try:
                card = _read_json(os.path.join(cards, name))
            except (OSError, ValueError):
                continue
            if isinstance(card, dict):
                listed.append({"person": name[len("person-"):-len(".json")], "title": card.get("title")})
        return json.dumps({"people": listed}, ensure_ascii=False), False
    if not isinstance(person, str):
        return "invalid person", True
    try:
        key = review.safe_key(person)
        card = _read_json(review.card_path(cards, key))
        _, facts = review._read_facts(_folders["out"], key, missing_ok=True)
    except (OSError, ValueError):
        return "not found", True
    if not isinstance(card, dict):
        return "not found", True
    if private_ok:
        shown = {k: v for k, v in card.items() if k not in CARD_BOOKKEEPING}
        shown["facts"] = facts
    else:
        shown = _identity(card)
        shown["facts"] = [_pick(f, PEOPLE_FACT_KEYS) for f in facts if _shared(f)]
    return json.dumps(dict(shown, person=key), ensure_ascii=False), False


def you_read(args, private_ok):
    import user_info
    try:
        raw = user_info.read(_folders["out"])
        doc = user_info.view(raw)
    except (OSError, ValueError):
        return "the notebook could not be read", True
    doc.pop("allowed_channels", None)    # the owner's settings, not the room's business
    if private_ok:
        return json.dumps(doc, ensure_ascii=False), False
    sections = []
    for section in raw["sections"]:
        if not isinstance(section, dict):
            continue
        shown = _pick(section, SECTION_KEYS)
        # A legacy private section ("private": true, or the old private section's id) never shows its starting page.
        if section.get("private") is not True and section.get("id") != user_info.PRIVATE and "starting_page" in section:
            shown["starting_page"] = section["starting_page"]
        sections.append(shown)
    facts = [_pick(f, YOU_FACT_KEYS) for f in raw["facts"] if _shared(f)]
    return json.dumps({"sections": sections, "facts": facts}, ensure_ascii=False), False


EXTRA_HANDLERS = {"people_read": people_read, "you_read": you_read}


# ---- one JSON-RPC message
UNKNOWN_TOOL = "unknown tool"     # one answer for a tool that is not here and one this room may not run


def _callable():
    return set(EXTRA_HANDLERS) | server._callable_names(server._effective_history(None, None))


def handle(msg, caller):
    """Framing first (as server.handle checks it), before anything runs: a malformed message gets a JSON-RPC error."""
    if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0" or not isinstance(msg.get("method"), str):
        return server._error(msg.get("id") if isinstance(msg, dict) else None, -32600, "invalid request")
    if msg["method"] == "tools/call":
        # The call's shape is checked before the notification return, so a malformed call is never silently dropped.
        params = msg["params"] if "params" in msg else {}
        if not isinstance(params, dict):
            return server._error(msg.get("id"), -32602, "params must be an object")
        if not isinstance(params.get("name"), str):
            return server._error(msg.get("id"), -32602, UNKNOWN_TOOL)
        if not isinstance(params["arguments"] if "arguments" in params else {}, dict):
            return server._error(msg.get("id"), -32602, "arguments must be an object")
    if msg.get("id") is None:
        return None             # a notification: answered with nothing and never run, here as in server.handle
    agent = badge_agent(caller)
    if msg["method"] == "tools/call":
        name = params["name"]
        if name not in _callable() or (name in WRITER_TOOLS and not caller.private):
            return server._error(msg["id"], -32602, UNKNOWN_TOOL)    # the same with or without a badge
        args = params["arguments"] if "arguments" in params else {}
        args = {k: v for k, v in args.items() if k not in ("agent", "writer")}   # the badge says who writes
        msg = dict(msg, params=dict(params, arguments=args))
        if name in EXTRA_HANDLERS:
            text, is_error = EXTRA_HANDLERS[name](args, bool(caller.private))
            return server._result(msg["id"], {"content": [{"type": "text", "text": text}], "isError": is_error})
        if agent is None and name not in READ_TOOLS:
            return server._result(msg["id"], {"content": [{"type": "text", "text": "a write needs a badge"}],
                                              "isError": True})
        if agent is not None and (name in server.JOURNAL_METHODS or name in server.PEN_ALIASES):
            if name in READ_TOOLS:
                try:
                    owner = journal_owner(agent, create=False)
                except (OSError, ValueError):
                    return server._result(msg["id"], {"content": [{"type": "text", "text": "this agent's journal "
                                                      "could not be opened"}], "isError": True})
                if owner is None:
                    return server.handle(msg, agent["id"], store=_EMPTY_PEN)
                return server.handle(msg, owner)
            # The record stays locked through a write call, so an owner's binding never lands between choosing the
            # folder and writing in it.
            with contextlib.ExitStack() as held:
                try:
                    held.enter_context(_journals_locked())
                    owner = journal_owner(agent, locked=True, create=True)   # the folder recorded for this agent id
                except (OSError, ValueError):
                    return server._result(msg["id"], {"content": [{"type": "text", "text": "this agent's journal "
                                                      "could not be opened"}], "isError": True})
                return server.handle(msg, owner)
    answer = server.handle(msg, agent["id"] if agent else None)    # notes written carry the agent id as owner
    if msg["method"] == "tools/list" and answer and "result" in answer:
        tools = answer["result"]["tools"] + EXTRA_TOOLS
        if not caller.private:
            tools = [t for t in tools if t["name"] not in WRITER_TOOLS]
        answer["result"]["tools"] = tools
    return answer


def _reply(h, code, obj=None):
    if obj is None:
        h.send_response(code)
        h.send_header("Content-Length", "0")
        h.end_headers()
        return
    h._send(code, obj)


def route(h):
    headers = getattr(h, "headers", None) or {}
    caller = room_for(headers)
    if caller is None:
        return _reply(h, 401, {"error": "unauthorized"})
    if (headers.get("Content-Type") or "").split(";")[0].strip().lower() != "application/json":
        return _reply(h, 415, {"error": "Content-Type must be application/json"})
    try:
        size = int(headers.get("Content-Length") or 0)
        if size < 0:
            return _reply(h, 400, server._error(None, -32600, "bad Content-Length"))
        if size > server.MAX_BODY:
            return _reply(h, 413, {"error": "too large"})
        body = json.loads(h.rfile.read(size) or b"null")
    except (ValueError, json.JSONDecodeError):
        return _reply(h, 400, server._error(None, -32700, "parse error"))
    if isinstance(body, list):
        if not body:
            return _reply(h, 400, server._error(None, -32600, "empty batch"))
        answers = [a for a in (handle(m, caller) for m in body) if a is not None]
        return _reply(h, 202) if not answers else _reply(h, 200, answers)
    answer = handle(body, caller)
    return _reply(h, 202) if answer is None else _reply(h, 200, answer)


if __name__ == "__main__":
    main()
