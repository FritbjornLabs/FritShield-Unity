# FritShield Unity (Experimental)

> **Experimental Pre-Release Sandbox:** FritShield Unity is an isolated, experimental architecture under active development. By default it runs strictly on `127.0.0.1` in `sandbox_mode=True` (dry-run simulation for mutating/privileged actions) so you can safely test workflows without touching live host services or networks. Please read [`LEGAL.md`](LEGAL.md) and [`NOTICE`](NOTICE) before building or running this software.

**FritShield Unity (Experimental)** explores wrapping the FritShield Linux security suite into **two zero-CLI native Ubuntu/Debian `.deb` packages** where **the HUD runs the entire show** — acting as the central stage, visual control center, GenUI workspace, hub-and-spoke fleet console, and embedded governed CLI-in-UI (no terminal windows required).

---

## Core Architecture

1. **Dual Native `.deb` Packages (`deb_builder/build_debs.py`)**
   - **`fritshield-unity-host_<ver>_amd64.deb`** (Host Edition): 6-stage self-ordering Host setup, Host Hive Hub (`:8790`), Ed25519 C2 signing, local/hybrid AI skillset engine, and zero-CLI Host HUD desktop app.
   - **`fritshield-unity-node_<ver>_amd64.deb`** (Node/Workstation Edition): Lightweight 5-stage setup, Tier-0 zero-RAM Host-delegated AI (or Tier 1–3 local Ollama), lightweight `auditd`, ClamAV CLI (no idle daemon), 1-click in-HUD Host pairing, and Node-only HUD (Host-only controls never leak onto Nodes).
   - Both packages enforce a **Pull-Only End-User Security Boundary** and secret-hygiene gate at build time and runtime.

2. **HUD as Stage, Control Center & Embedded CLI-in-UI (`fritshield_unity/hud_server.py`)**
   - Strictly loopback (`127.0.0.1` only) with ephemeral `X-Unity-Token` CSRF/Origin protection and CSP headers.
   - Supports natural language **and** embedded `/slash` commands (`/help`, `/skills`, `/run <skill_id>`, `/doctor`, `/advice`, `/fleet`, `/ledger`, `/scan /tmp`, `/c2 attest *`, `/layout <preset>`) directly inside the HUD stage transcript — zero external terminals spawned.

3. **Selectable 4-Mode AI Engine (`fritshield_unity/ai_router.py`)**
   - **Deterministic (`$0 / 0 MB`)** — instant zero-RAM planner and slash-command engine.
   - **Local Ollama (`Private $0`)** — loopback `127.0.0.1:11434` (`gemma4-fast` / `gemma4-smart`).
   - **Cloud AI (`BYOK Gemini`, opt-in)** — optional user-supplied Google AI Studio key stored locally at `0600` (never echoed back in API responses, zero pip dependencies).
   - **Hybrid Auto (`Local -> Cloud -> Deterministic`)**.
   - Every engine obeys the **exact same governed security boundary**: `shell=False` allowlisted argv builders, strict parameter validation, tiered auto-run (`read_only`) vs. **1-click HUD Approval Cards** (`mutating` / `privileged`), and a SHA-256 hash-chained audit ledger (`unity_audit.jsonl`).

4. **14 Action-Bound GenUI Widgets & Conversational Refinement**
   - Interactive widgets wired directly to governed skills (`security_posture`, `system_gauges`, `advice_queue`, `c2_command_panel`, `doctor_workbench`, `policy_control_center`, `usbguard_matrix`, `vault_fim_explorer`, `quarantine_manager`, `webshield_panel`, `knowledge_trainer_studio`, `fleet_map`, `service_matrix`, `updater_card`, `skill_audit_log`).
   - 5 instant presets (`Command Center`, `Incident Response`, `Fleet & C2`, `AI & WebShield`, `Minimal Tier-0`) plus incremental refinement (e.g., `"add usbguard and webshield to dashboard"`).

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
