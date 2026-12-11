# Changelog

## 3.0.9

Pins moved to the newest releases: scriptorium v3.1.1 → v3.2.0.

## 3.0.8

Pins moved to the newest releases: scriptorium v3.1.0 → v3.1.1.

## 3.0.7

Pins moved to the newest releases: antechamber v2.0.5 → v2.1.0.

## 3.0.6

Pins moved to the newest releases: scriptorium v3.0.0 → v3.1.0.

## 3.0.5

Antechamber 2.0.5 in every app: the Rooms page names every shelf in plain words, with its short id underneath.

## 3.0.4

Antechamber 2.0.4 in every app: recall searches exactly the shelves you name, and a shelf can join automatic recall for one agent only (matched by its agent id), so an agent's own opt-in shelf comes up without being asked.

## 3.0.3

Pins moved to the newest releases: antechamber v2.0.2 → v2.0.3.

## 3.0.2

Pins moved to the newest releases: antechamber v2.0.1 → v2.0.2.

## 3.0.1 — 9 December 2026

- Antechamber v2.0.0 → v2.0.1 in every app: the store pins and the engine Codex and Antigravity run. `connect` now respects `ANTECHAMBER_CONFIG` and takes `--port`.
- The daily store update now moves the Antigravity plugin's version along with the Claude Code and Codex ones.

## 3.0.0 — 8 December 2026

Catches up with Antechamber 2.0.0 and Scriptorium 3.0.0, which now run as one local engine with no separate Scriptorium server or key to paste. The Codex bundle (`plugin/codex.mcp.json`) now builds both server entries from the pinned rooms, pinned to the exact Antechamber commit, and bundles Scriptorium's `engine-bundle` folder. Adds an Antigravity plugin (`plugin/.antigravity-plugin/plugin.json`, `plugin/mcp_config.json`, `plugin/hooks.json`) built from the pinned rooms.

## 2.3.6

Pins moved to the newest releases: scriptorium v2.2.0 → v3.0.0.

## 2.3.5

Pins moved to the newest releases: antechamber v1.5.0 → v2.0.0.

## 2.3.4

Pins moved to the newest releases: scriptorium v2.1.0 → v2.2.0.

## 2.3.3

Pins moved to the newest releases: antechamber v1.4.2 → v1.5.0.

## 2.3.2

Pins moved to the newest releases: scriptorium v2.0.0 → v2.1.0.

## 2.3.1

Pins moved to the newest releases: antechamber v1.4.1 → v1.4.2.

## 2.3.0

The set now holds four tools: vault-map v1.4.2 and work-map v0.5.2 are listed in both plugin stores, `make get` and `make bundle` fetch work-map beside the other rooms, the bundle depends on it and carries its skill, and the README describes all four.

## 2.2.16

Pins moved to the newest releases: antechamber v1.4.0 → v1.4.1.

## 2.2.15

Pins moved to the newest releases: scriptorium v1.9.0 → v2.0.0.

## 2.2.14

Pins moved to the newest releases: scriptorium v1.8.0 → v1.9.0.

## 2.2.13

Pins moved to the newest releases: scriptorium v1.7.1 → v1.8.0.

## 2.2.12

Pins moved to the newest releases: antechamber v1.3.0 → v1.4.0.

## 2.2.11

Pins moved to the newest releases: scriptorium v1.7.0 → v1.7.1.

## 2.2.10

Pins moved to the newest releases: scriptorium v1.6.0 → v1.7.0.

## 2.2.9

Pins moved to the newest releases: scriptorium v1.5.0 → v1.6.0.

## 2.2.8

Pins moved to the newest releases: scriptorium v1.4.0 → v1.5.0.

## 2.2.7

Pins moved to the newest releases: scriptorium v1.3.0 → v1.4.0.

## 2.2.6

Pins moved to the newest releases: scriptorium v1.2.2 → v1.3.0.

## 2.2.5

Pins moved to the newest releases: scriptorium v1.2.1 → v1.2.2.

## 2.2.4

Pins moved to the newest releases: scriptorium v1.2.0 → v1.2.1.

## 2.2.3

Pins moved to the newest releases: scriptorium v1.1.1 → v1.2.0.

## 2.2.2

Pins moved to the newest releases: antechamber v1.2.1 → v1.3.0.

## 2.2.1

Pins moved to the newest releases: antechamber v1.2.0 → v1.2.1.

## 2.2.0

Works in Codex too: the set now has a Codex list (`.agents/plugins/marketplace.json`) beside the Claude Code one. Pins moved to Antechamber v1.2.0 (it starts itself in Claude Code and Codex, so there is no service to start for it), Scriptorium v1.1.1 (Codex connection) and vault-map v1.4.0. The daily job still moves a pin only to a published GitHub Release. The README steps follow.

One install: `presence-app` is now a plugin of its own, in Claude Code (it depends on Antechamber, Scriptorium and vault-map, so installing it installs all three) and in Codex (the same `plugin/` folder carries the three rooms' skills in `codex-skills/` and the connections in `codex.mcp.json`, because Codex plugins cannot depend on each other). `tests/stranger_bundle.py` installs it from a local store into empty Claude Code and Codex homes and checks that all three rooms answer. The Codex copy of Antechamber starts from the pinned commit, and the daily job refreshes the bundle (`make get bundle`) before it runs the tests.

## 2.1.1

Pins moved to the newest releases: scriptorium v1.0.0 → v1.1.0, vault-map v1.3.0 → v1.3.1.

## 2.1.0

The set keeps itself current: once a day a job moves each room's pin (in the Makefile and the plugin list) to that room's newest release, runs the tests, and keeps the change only when they pass (`make bump`, `make bump-check`). Each pin records its release's exact commit; if a room's tag ever points somewhere else, the job refuses to move anything. The README no longer names fixed versions. Every House of Solance plugin is also listed in the SolanceLab store.

## 2.0.2

The copyright line at the top of each file now names this project and its licence (PolyForm Noncommercial 1.0.0); the earlier line wrongly reserved every right, which the licence does not. It also installs Antechamber 1.1.0, whose plugin connects in Codex as well as Claude Code.

## 2.0.1

The plugins install over HTTPS: the marketplace names each room by its full https address, so installing no longer needs GitHub SSH keys.

## 2.0.0

presence-app becomes the House of Solance memory set: one place to install Scriptorium (writes the record), Antechamber (finds it again) and vault-map (a notes folder as one more shelf). It holds no engine of its own; each room keeps its own repository. Licence changes to PolyForm Noncommercial 1.0.0.

## 1.0.0

The earlier presence-app template (rooms, state, journal, memory graph, dashboard), AGPL-3.0. Kept on the `template` branch.
