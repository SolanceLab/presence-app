# presence-app — Copyright (c) 2026 House of Solance. PolyForm Noncommercial 1.0.0. Required Notice: Copyright (c) 2026 House of Solance (https://github.com/SolanceLab)
"""Refresh the Codex and Antigravity plugin files from the rooms this set is pinned to (run `make get` first).

Copies each room's skill into plugin/codex-skills/, work-map's scripts into plugin/scripts/,
Scriptorium's engine-bundle into plugin/engine-bundle/, and writes plugin/codex.mcp.json,
plugin/mcp_config.json, and plugin/hooks.json from the rooms' own entries with every
Antechamber URL rewritten to the exact commit in the Makefile (ANTECHAMBER_SHA)."""
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def codex_text(room, text):
    """The skill text as Codex gets it: work-map's script paths are rewritten, the other rooms pass through."""
    if room == "work-map":
        # Codex has no CLAUDE_PLUGIN_ROOT: the writers sit two folders above this skill (plugin/scripts), so point there.
        text = text.replace("Run them with `python3 ${CLAUDE_PLUGIN_ROOT}/scripts/<script>`.", "Run them with `python3 <skill folder>/../../scripts/<script>`, where `<skill folder>` is the folder holding this SKILL.md.")
        text = text.replace("${CLAUDE_PLUGIN_ROOT}/scripts/", "<skill folder>/../../scripts/")
        # The release reminder is an upstream hook that is not bundled, so the Codex skill must not promise it.
        text = text.replace(" A quiet hook reminds you after a release command; turn it off with `WORK_MAP_SHIP_REMINDER=0`.", "")
    return text


def _git_bytes(room_dir, *args):
    done = subprocess.run(["git", "-C", str(room_dir), *args], capture_output=True)
    if done.returncode != 0:
        sys.exit(f"git {' '.join(args)} failed in {room_dir}: {done.stderr.decode(errors='replace').strip()}")
    return done.stdout


def _git_json(room_dir, sha, path):
    return json.loads(_git_bytes(room_dir, "show", f"{sha}:{path}").decode("utf-8"))


def pin_antechamber(obj, sha):
    """Rewrite every Antechamber git+https URL to the exact reviewed commit `sha`."""
    if isinstance(obj, str):
        return re.sub(r"(git\+https://github\.com/SolanceLab/antechamber)@[^\s\"']+", r"\1@" + sha, obj)
    if isinstance(obj, list):
        return [pin_antechamber(item, sha) for item in obj]
    if isinstance(obj, dict):
        return {k: pin_antechamber(v, sha) for k, v in obj.items()}
    return obj


def build_codex_mcp(ante_doc, scrip_doc, sha):
    """Build plugin/codex.mcp.json from the rooms' own Codex server entries, pinned to `sha`."""
    return pin_antechamber({
        "mcpServers": {
            "antechamber": ante_doc["mcpServers"]["antechamber"],
            "scriptorium": scrip_doc["mcpServers"]["scriptorium"],
        }
    }, sha)


def build_antigravity_mcp(ante_doc, scrip_doc, sha):
    """Build plugin/mcp_config.json from the rooms' own Antigravity server entries, pinned to `sha`."""
    return pin_antechamber({
        "mcpServers": {
            "antechamber": ante_doc["mcpServers"]["antechamber"],
            "scriptorium": scrip_doc["mcpServers"]["scriptorium"],
        }
    }, sha)


def build_antigravity_hooks(ante_hooks, sha):
    """Build plugin/hooks.json from Antechamber's hooks, dropping update_check and pinning to `sha`."""
    out = {}
    for group, events in ante_hooks.items():
        kept_events = {}
        for event, entries in events.items():
            kept = [entry for entry in entries if "update_check" not in entry.get("command", "")]
            if kept:
                kept_events[event] = kept
        if kept_events:
            out[group] = kept_events
    return pin_antechamber(out, sha)


def copy_pinned_dir(room_dir, sha, subdir, out):
    """Copy `subdir` from the git tree at `sha` (never the working copy) into `out`, replacing it.
    Every copied file is read back and must equal the pinned blob byte for byte, or nothing is replaced."""
    names = [n for n in _git_bytes(room_dir, "ls-tree", "-r", "--name-only", "-z", sha, subdir).decode().split("\0") if n and "__pycache__" not in n.split("/")]
    if not names:
        sys.exit(f"{room_dir} has no {subdir} at {sha[:7]}")
    stage = Path(tempfile.mkdtemp(prefix="bundle-copy-"))
    try:
        for name in names:
            blob = _git_bytes(room_dir, "show", f"{sha}:{name}")
            target = stage / Path(name).relative_to(subdir)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(blob)
            if target.read_bytes() != blob:
                sys.exit(f"{name}: copied bytes differ from the pinned tree at {sha[:7]}; bundle refused")
        shutil.rmtree(out, ignore_errors=True)  # start clean so files upstream removed do not linger
        shutil.copytree(stage, out)
    finally:
        shutil.rmtree(stage, ignore_errors=True)


def copy_pinned_scripts(room_dir, sha, out):
    """Copy plugin/scripts from the git tree at `sha` (never the working copy) into `out`, replacing it."""
    copy_pinned_dir(room_dir, sha, "plugin/scripts", out)


def main():
    make = dict(re.findall(r"^([A-Z_]+)\s*=\s*(\S+)", (ROOT / "Makefile").read_text(encoding="utf-8"), re.M))
    for room in ("antechamber", "scriptorium", "vault-map", "work-map"):
        head = subprocess.run(["git", "-C", str(ROOT / "rooms" / room), "rev-parse", "HEAD"], capture_output=True, text=True)
        pinned = make[room.upper().replace("-", "_") + "_SHA"]
        if head.returncode != 0 or head.stdout.strip() != pinned:
            sys.exit(f"rooms/{room} is not at its pinned commit {pinned[:7]}: delete it and run make get again")
        src = ROOT / "rooms" / room / "plugin" / "skills" / room / "SKILL.md"
        if not src.is_file():
            sys.exit(f"rooms/{room} is missing: run make get first")
        dest = ROOT / "plugin" / "codex-skills" / room / "SKILL.md"
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(codex_text(room, src.read_text(encoding="utf-8")), encoding="utf-8")
        if room == "work-map":  # its writers ship in the bundle, taken from the pinned tree
            copy_pinned_scripts(ROOT / "rooms" / room, pinned, ROOT / "plugin" / "scripts")
        if room == "scriptorium":  # its engine extension ships in the bundle, taken from the pinned tree
            copy_pinned_dir(ROOT / "rooms" / room, pinned, "plugin/engine-bundle", ROOT / "plugin" / "engine-bundle")

    ante_dir = ROOT / "rooms" / "antechamber"
    scrip_dir = ROOT / "rooms" / "scriptorium"
    ante_sha = make["ANTECHAMBER_SHA"]
    scrip_sha = make["SCRIPTORIUM_SHA"]

    codex_mcp = build_codex_mcp(
        _git_json(ante_dir, ante_sha, "plugin/.mcp.json"),
        _git_json(scrip_dir, scrip_sha, "plugin/codex.mcp.json"),
        ante_sha,
    )
    (ROOT / "plugin" / "codex.mcp.json").write_text(json.dumps(codex_mcp, indent=2) + "\n", encoding="utf-8")

    agy_mcp = build_antigravity_mcp(
        _git_json(ante_dir, ante_sha, "plugin/mcp_config.json"),
        _git_json(scrip_dir, scrip_sha, "plugin/mcp_config.json"),
        ante_sha,
    )
    (ROOT / "plugin" / "mcp_config.json").write_text(json.dumps(agy_mcp, indent=2) + "\n", encoding="utf-8")

    agy_hooks = build_antigravity_hooks(
        _git_json(ante_dir, ante_sha, "plugin/hooks.json"),
        ante_sha,
    )
    (ROOT / "plugin" / "hooks.json").write_text(json.dumps(agy_hooks, indent=2) + "\n", encoding="utf-8")

    print("plugin refreshed from rooms/ (Antechamber pinned to " + ante_sha[:7] + ")")


if __name__ == "__main__":
    main()
