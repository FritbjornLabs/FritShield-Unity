# FritShield Unity (Experimental)

> **Experimental Pre-Release Sandbox:** FritShield Unity is an isolated, experimental architecture under active development. By default it runs strictly on `127.0.0.1` in `sandbox_mode=True` (dry-run simulation for mutating/privileged actions) so you can safely test workflows without touching live host services or networks. Please read [`LEGAL.md`](LEGAL.md) and [`NOTICE`](NOTICE) before building or running this software.

**FritShield Unity (Experimental)** explores wrapping the FritShield Linux security suite into **two zero-CLI native Ubuntu/Debian `.deb` packages** where **the HUD runs the entire show** — acting as the central stage, visual control center, GenUI workspace, hub-and-spoke fleet console, and embedded governed CLI-in-UI (no terminal windows required).

---

## Core Architecture

1. **Dual Native `.deb` Packages (`deb_builder/build_debs.py`)**
   - **`fritshield-unity-host_<ver>_amd64.deb`** (Host Edition): 6-stage self-ordering Host setup, Host Hive Hub (`:8790`), Ed25519 C2 signing, local/hybrid AI skillset engine, and zero-CLI Host HUD desktop app.
   - **`fritshield-unity-node_<ver>_amd64.deb`** (Node/Workstation Edition): Lightweight 5-stage setup, Tier-0 zero-RAM Host-delegated AI (or Tier 1–3 local Ollama), lightweight `auditd`, ClamAV CLI (no idle daemon), 1-click in-HUD Host pairing, and Node-only HUD (Host-only controls never leak onto Nodes).
   - Both packages enforce a **Pull-Only End-User Security Boundary** and secret-hygiene gate at build time and runtime.

2. **Full-Fledged Program-Aware CLI Dropdown (`fritshield_unity/cli_engine.py` & `hud_server.py`)**
   - Strictly loopback (`127.0.0.1` only) with ephemeral `X-Unity-Token` CSRF/Origin protection and CSP headers.
   - Slide-down top-bar **`>_ CLI Console`** dropdown (`Ctrl+\``) with live context-aware **Tab autocomplete**, command history (`ArrowUp`/`ArrowDown`), safe in-process pipes (`| grep`, `| head`, `| tail`, `| count`, `| keys`), inline approval execution (`approvals`, `approve <id>`, `reject <id>`), operational **runbooks** (`runbook <name> --spawn-ui`), and deep built-in **program knowledge** (`man <topic|skill|cmd>`, `explain <topic>`, `ask <question>`, `apropos <keyword>`, `inspect <subsystem>`) — zero external terminals required.

3. **Selectable 4-Mode AI Engine (`fritshield_unity/ai_router.py`)**
   - **Deterministic (`$0 / 0 MB`)** — instant zero-RAM planner, composable GenUI synthesizer, and CLI engine.
   - **Local Ollama (`Private $0`)** — loopback `127.0.0.1:11434` (`gemma4-fast` / `gemma4-smart`).
   - **Cloud AI (`BYOK Gemini`, opt-in)** — optional user-supplied Google AI Studio key stored locally at `0600` (never echoed back in API responses, zero pip dependencies).
   - **Hybrid Auto (`Local -> Cloud -> Deterministic`)**.
   - Every engine obeys the **exact same governed security boundary**: `shell=False` allowlisted argv builders, strict parameter validation, tiered auto-run (`read_only`) vs. **1-click HUD Approval Cards** (`mutating` / `privileged`), and a SHA-256 hash-chained audit ledger (`unity_audit.jsonl`).

4. **True Composable Generative UI v2 (`fritshield_unity/genui_engine.py`)**
   - Synthesizes bespoke, interactive admin workspaces on demand from **12 safe declarative primitives** (`kpi_strip`, `bar_meter`, `mini_chart` SVG bar/donut, searchable `data_table` with per-row actions, dynamic `action_form`, `action_bar`, `kv_list`, `callout`, `stepper` runbooks, `tabs`, `log_stream`, `cli_snippet`) alongside all 15 domain widgets — zero raw HTML/XSS, strict role isolation.
   - Includes **Generate New vs. Refine Current**, **Undo / Redo**, **Save / Load / Delete Custom Workspaces**, per-widget live resize/remove controls, and a **Live Blueprint JSON Inspector & Editor**.

5. **Hub-and-Spoke Fleet Communication (`fritshield_unity/hive_bus.py`)**
   - All node queries, pairing codes, AI relays, and signed C2 directives route through the authenticated Host Hub.

---

## Quickstart (Isolated Sandbox)

```bash
# 1. Run full unit, security-guardrail, and dual-.deb packaging tests
python3 -m unittest discover -s tests -v

# 2. Build both double-clickable Host and Node .deb packages into dist/
python3 deb_builder/build_debs.py

# 3. Launch the isolated loopback sandbox HUD (no live system changes)
python3 -m fritshield_unity.hud_server --role host --host 127.0.0.1 --port 8797 --open-browser
```

---

## License, Legal Disclosures & Security

- **License:** Apache License, Version 2.0 — see [`LICENSE`](LICENSE) and mandatory [`NOTICE`](NOTICE).
- **Legal Notice, Experimental Disclaimers & BYOK Privacy:** See [`LEGAL.md`](LEGAL.md).
- **Security & Vulnerability Reporting:** See [`SECURITY.md`](SECURITY.md).
- **Independent Project:** Fritbjörn Labs / MindHive Systems is not affiliated with Google, Ollama, Canonical/Ubuntu, Debian, ClamAV, or GitHub.
