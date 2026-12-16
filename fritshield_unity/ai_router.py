"""
Unified Local + Optional Cloud BYOK AI Orchestrator & GenUI Engine for FritShield Unity (v0.2).

Supports 4 selectable engines right inside the HUD:
- `deterministic` : $0.00 / 0 MB RAM instant skill, slash-command, and GenUI planner
- `local_ollama`  : $0.00 / 100% private loopback Ollama (`gemma4-fast` / `gemma4-smart`)
- `cloud_gemini`  : Opt-in BYOK Cloud Gemini (`gemini-3.1-flash-lite` via Google AI Studio)
- `hybrid_auto`   : Local Ollama first -> optional Cloud Gemini -> Deterministic fallback

Security invariant:
Every engine — including Cloud Gemini — produces ONLY structured JSON intents that pass
through the exact same `SkillExecutor` allowlist, Pull-Only boundary, GenUI schema validator,
and 1-click HUD Approval Card guardrail. Neither Local nor Cloud AI can execute arbitrary shell.
"""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional

from .hive_bus import HubAndSpokeHiveBus
from .skillset import ALLOWED_NODE_C2_ACTIONS, ALLOWED_POSTURES, SkillExecutor, SkillSecurityError

VALID_PROVIDERS = ("deterministic", "local_ollama", "cloud_gemini", "hybrid_auto")

ALLOWED_WIDGET_TYPES = {
    "security_posture",
    "system_gauges",
    "advice_queue",
    "c2_command_panel",
    "doctor_workbench",
    "policy_control_center",
    "usbguard_matrix",
    "vault_fim_explorer",
    "quarantine_manager",
    "webshield_panel",
    "knowledge_trainer_studio",
    "fleet_map",
    "service_matrix",
    "updater_card",
    "skill_audit_log",
}

WIDGET_KEYWORDS = {
    "advice": ("advice_queue", "AI Advice Triage Queue", 6),
    "c2": ("c2_command_panel", "Host Ed25519 C2 Console", 6),
    "doctor": ("doctor_workbench", "Post-Install Doctor", 6),
    "policy": ("policy_control_center", "Policy, Pause & Cloud AI Config", 6),
    "pause": ("policy_control_center", "Policy, Pause & Cloud AI Config", 6),
    "cloud": ("policy_control_center", "Policy, Pause & Cloud AI Config", 6),
    "usb": ("usbguard_matrix", "USBGuard Device Matrix", 6),
    "vault": ("vault_fim_explorer", "Golden-Master Vault & FIM", 6),
    "fim": ("vault_fim_explorer", "Golden-Master Vault & FIM", 6),
    "quarantine": ("quarantine_manager", "ClamAV & Quarantine Manager", 6),
    "clam": ("quarantine_manager", "ClamAV & Quarantine Manager", 6),
    "webshield": ("webshield_panel", "WebShield SFTP Monitor", 6),
    "website": ("webshield_panel", "WebShield SFTP Monitor", 6),
    "knowledge": ("knowledge_trainer_studio", "Self-Improving AI & Drills", 6),
    "drill": ("knowledge_trainer_studio", "Self-Improving AI & Drills", 6),
    "fleet": ("fleet_map", "Hub-and-Spoke Fleet", 6),
    "service": ("service_matrix", "Role Services Matrix", 6),
    "updater": ("updater_card", "Pull-Only Auto-Updater", 4),
    "audit": ("skill_audit_log", "SHA-256 Skill Audit Trail", 6),
    "gauge": ("system_gauges", "Live System Telemetry", 4),
    "posture": ("security_posture", "Security Posture", 4),
}

DEFAULT_GENUI_PRESETS: Dict[str, Dict[str, Any]] = {
    "command_center": {
        "name": "Unity Command Center",
        "description": "Balanced zero-CLI stage: posture, telemetry, AI advice, fleet hub, doctor & audit trail.",
        "widgets": [
            {"id": "w1", "type": "security_posture", "title": "Security Posture", "col_span": 4},
            {"id": "w2", "type": "system_gauges", "title": "Live Telemetry", "col_span": 4},
            {"id": "w3", "type": "policy_control_center", "title": "Policy, Pause & AI Engine", "col_span": 4},
            {"id": "w4", "type": "fleet_map", "title": "Hub-and-Spoke Fleet", "col_span": 6},
            {"id": "w5", "type": "advice_queue", "title": "AI Advice Triage Queue", "col_span": 6},
            {"id": "w6", "type": "doctor_workbench", "title": "Post-Install Doctor", "col_span": 6},
            {"id": "w7", "type": "skill_audit_log", "title": "SHA-256 Skill Audit Trail", "col_span": 6},
        ],
    },
    "incident_response": {
        "name": "Incident Response & Containment",
        "description": "Auto-focused workspace for active threats: Ed25519 C2, AI advice, ClamAV quarantine & Vault FIM.",
        "widgets": [
            {"id": "w1", "type": "c2_command_panel", "title": "Host Ed25519 C2 Console", "col_span": 6},
            {"id": "w2", "type": "advice_queue", "title": "AI Advice Triage Queue", "col_span": 6},
            {"id": "w3", "type": "quarantine_manager", "title": "ClamAV & Quarantine Manager", "col_span": 6},
            {"id": "w4", "type": "vault_fim_explorer", "title": "Golden-Master Vault & FIM", "col_span": 6},
            {"id": "w5", "type": "usbguard_matrix", "title": "USBGuard Device Matrix", "col_span": 6},
            {"id": "w6", "type": "skill_audit_log", "title": "Forensic Audit Chain", "col_span": 6},
        ],
    },
    "fleet_c2": {
        "name": "Fleet & Hub-and-Spoke C2",
        "description": "Paired workstations, Ed25519 C2 directives, LAN services, and pull-only updates.",
        "widgets": [
            {"id": "w1", "type": "fleet_map", "title": "Paired Workstations & Hub Relay", "col_span": 6},
            {"id": "w2", "type": "c2_command_panel", "title": "Host Ed25519 C2 Console", "col_span": 6},
            {"id": "w3", "type": "service_matrix", "title": "Managed Security Daemons", "col_span": 6},
            {"id": "w4", "type": "updater_card", "title": "Pull-Only 15m Auto-Updater", "col_span": 6},
        ],
    },
    "ai_lab": {
        "name": "Self-Improving AI & WebShield Studio",
        "description": "Knowledgebank v2.1 drills, gap escalation, Cloud BYOK controls, and WebShield SFTP monitoring.",
        "widgets": [
            {"id": "w1", "type": "knowledge_trainer_studio", "title": "Self-Improving AI & 24 Drills", "col_span": 6},
            {"id": "w2", "type": "webshield_panel", "title": "WebShield SFTP Monitor", "col_span": 6},
            {"id": "w3", "type": "policy_control_center", "title": "AI Engine & Alerting Policy", "col_span": 6},
            {"id": "w4", "type": "vault_fim_explorer", "title": "Vault & Forensic Ledger", "col_span": 6},
        ],
    },
    "minimal_tier0": {
        "name": "Minimal Tier-0 Workstation",
        "description": "Lightweight low-CPU Node workspace for 2-core laptops (Host-delegated AI).",
        "widgets": [
            {"id": "w1", "type": "security_posture", "title": "Node Attestation", "col_span": 4},
            {"id": "w2", "type": "updater_card", "title": "15m Pull-Only Updater", "col_span": 4},
            {"id": "w3", "type": "policy_control_center", "title": "Pause & AI Engine", "col_span": 4},
            {"id": "w4", "type": "fleet_map", "title": "Host Hub Connection & Pairing", "col_span": 6},
            {"id": "w5", "type": "quarantine_manager", "title": "ClamAV Quick Scan", "col_span": 6},
            {"id": "w6", "type": "skill_audit_log", "title": "Recent Actions", "col_span": 12},
        ],
    },
}


def validate_genui_blueprint(bp: Dict[str, Any]) -> Dict[str, Any]:
    name = str(bp.get("name") or "Custom Unity Layout")[:80]
    desc = str(bp.get("description") or "AI-composed FritShield Unity workspace.")[:220]
    raw_widgets = bp.get("widgets")
    if not isinstance(raw_widgets, list) or not raw_widgets:
        raise ValueError("Blueprint must include a non-empty 'widgets' list.")
    clean_widgets: List[Dict[str, Any]] = []
    for idx, w in enumerate(raw_widgets[:10], start=1):
        if not isinstance(w, dict):
            continue
        wtype = str(w.get("type") or "").strip()
        if wtype not in ALLOWED_WIDGET_TYPES:
            continue
        col = max(3, min(12, int(w.get("col_span") or 6)))
        clean_widgets.append(
            {
                "id": f"w{idx}",
                "type": wtype,
                "title": str(w.get("title") or wtype.replace("_", " ").title())[:60],
                "col_span": col,
            }
        )
    if not clean_widgets:
        raise ValueError("No valid widget types in blueprint.")
    return {"name": name, "description": desc, "widgets": clean_widgets}


def refine_blueprint_conversationally(current_bp: Dict[str, Any], instruction: str) -> Optional[Dict[str, Any]]:
    """Incrementally add/remove widgets in the active GenUI layout without wiping the user's view."""
    low = instruction.lower()
    is_add = any(tok in low for tok in ("add ", "include ", "show me ", "pin "))
    is_remove = any(tok in low for tok in ("remove ", "hide ", "drop "))
    if not (is_add or is_remove):
        return None

    widgets = [dict(w) for w in (current_bp.get("widgets") or [])]
    changed = False
    for kw, (wtype, title, span) in WIDGET_KEYWORDS.items():
        if kw not in low:
            continue
        if is_remove:
            new_w = [w for w in widgets if w.get("type") != wtype]
            if len(new_w) != len(widgets) and new_w:
                widgets = new_w
                changed = True
        elif is_add:
            if not any(w.get("type") == wtype for w in widgets):
                widgets.append({"id": f"w{len(widgets)+1}", "type": wtype, "title": title, "col_span": span})
                changed = True

    if not changed:
        return None
    return validate_genui_blueprint(
        {
            "name": f"{current_bp.get('name', 'Unity Layout')} (Refined)",
            "description": f"Refined via prompt: {instruction[:120]}",
            "widgets": widgets,
        }
    )


class CloudKeyStore:
    """Write-only 0600 local BYOK storage for optional Cloud Gemini API key (never echoed back)."""

    def __init__(self, key_file: Path) -> None:
        self.path = Path(key_file)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def save_key(self, api_key: str) -> Dict[str, Any]:
        clean = str(api_key or "").strip()
        if len(clean) < 16 or any(ch.isspace() for ch in clean):
            raise ValueError("Cloud API key appears invalid (must be >=16 non-whitespace characters).")
        if self.path.is_symlink():
            raise ValueError("Refusing symlink cloud key path.")
        flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0)
        fd = os.open(str(self.path), flags, 0o600)
        try:
            os.fchmod(fd, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(clean + "\n")
        except Exception:
            raise
        return self.status()

    def clear_key(self) -> Dict[str, Any]:
        if self.path.exists() and not self.path.is_symlink():
            self.path.unlink()
        return self.status()

    def get_key_internal(self) -> str:
        env_key = os.environ.get("FRITSHIELD_UNITY_GEMINI_API_KEY", "").strip() or os.environ.get("GEMINI_API_KEY", "").strip()
        if self.path.is_file() and not self.path.is_symlink():
            try:
                file_key = self.path.read_text(encoding="utf-8").strip()
                if file_key:
                    return file_key
            except OSError:
                pass
        return env_key

    def status(self) -> Dict[str, Any]:
        key = self.get_key_internal()
        source = "none"
        if self.path.is_file() and not self.path.is_symlink():
            source = "local_0600_vault"
        elif key:
            source = "environment"
        return {
            "configured": bool(key),
            "source": source,
            "fingerprint": f"****{key[-4:]}" if len(key) >= 8 else None,
        }


class UnityAIRouter:
    """
    Routes natural-language prompts and `/slash` CLI-in-UI commands across:
    1. Governed CLI Skillset Execution (tiered auto-run vs 1-click Approval Card)
    2. Action-Bound GenUI Layout Synthesis & Conversational Refinement
    3. Hub-and-Spoke Fleet Communication
    Supporting 4 selectable AI engines (`deterministic`, `local_ollama`, `cloud_gemini`, `hybrid_auto`).
    """

    def __init__(
        self,
        *,
        executor: SkillExecutor,
        hive_bus: HubAndSpokeHiveBus,
        cloud_keys: Optional[CloudKeyStore] = None,
        provider: str = "deterministic",
        ollama_url: str = "http://127.0.0.1:11434/api/chat",
        ollama_model: str = "gemma4-fast",
        cloud_model: str = "gemini-3.1-flash-lite",
        use_ollama: bool = False,
    ) -> None:
        self.executor = executor
        self.hive_bus = hive_bus
        self.cloud_keys = cloud_keys
        self.provider = "local_ollama" if use_ollama else (provider if provider in VALID_PROVIDERS else "deterministic")
        self.ollama_url = ollama_url
        self.ollama_model = ollama_model
        self.cloud_model = cloud_model

    @property
    def use_ollama(self) -> bool:
        return self.provider in ("local_ollama", "hybrid_auto")

    def configure_engine(
        self,
        *,
        provider: Optional[str] = None,
        ollama_model: Optional[str] = None,
        cloud_model: Optional[str] = None,
    ) -> Dict[str, Any]:
        if provider is not None:
            if provider not in VALID_PROVIDERS:
                raise ValueError(f"Unsupported AI provider {provider!r}; choose from {VALID_PROVIDERS}")
            self.provider = provider
        if ollama_model:
            clean_om = str(ollama_model).strip()[:64]
            if re.match(r"^[A-Za-z0-9._:-]+$", clean_om):
                self.ollama_model = clean_om
        if cloud_model:
            clean_cm = str(cloud_model).strip()[:64]
            if re.match(r"^[A-Za-z0-9._-]+$", clean_cm):
                self.cloud_model = clean_cm
        return self.engine_status()

    def engine_status(self) -> Dict[str, Any]:
        return {
            "provider": self.provider,
            "available_providers": list(VALID_PROVIDERS),
            "ollama_model": self.ollama_model,
            "cloud_model": self.cloud_model,
            "cloud_key": self.cloud_keys.status() if self.cloud_keys else {"configured": False, "source": "none", "fingerprint": None},
        }

    def handle_request(
        self,
        prompt: str,
        *,
        provider_override: Optional[str] = None,
        allow_ollama: Optional[bool] = None,
        current_blueprint: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        text = str(prompt or "").strip()
        if not text:
            return {"ok": False, "error": "Enter a natural-language request or /command."}

        # 0. Direct CLI-in-UI slash commands (/help, /skills, /run <id>, /scan <path>, /layout <preset>, etc.)
        if text.startswith("/"):
            slash_res = self._handle_slash_command(text)
            if slash_res is not None:
                return slash_res

        active_provider = provider_override or (
            "local_ollama" if allow_ollama is True else ("deterministic" if allow_ollama is False else self.provider)
        )
        if active_provider not in VALID_PROVIDERS:
            active_provider = self.provider

        # 1. Plan structured JSON intent using selected engine chain
        intent: Optional[Dict[str, Any]] = None
        used_provider = "deterministic"

        if active_provider == "local_ollama":
            intent = self._try_ollama_plan(text)
            if intent is not None:
                used_provider = f"local_ollama:{self.ollama_model}"
        elif active_provider == "cloud_gemini":
            intent = self._try_cloud_gemini_plan(text)
            if intent is not None:
                used_provider = f"cloud_gemini:{self.cloud_model}"
        elif active_provider == "hybrid_auto":
            intent = self._try_ollama_plan(text)
            if intent is not None:
                used_provider = f"local_ollama:{self.ollama_model}"
            else:
                intent = self._try_cloud_gemini_plan(text)
                if intent is not None:
                    used_provider = f"cloud_gemini:{self.cloud_model}"

        if intent is None:
            intent = self._deterministic_plan(text, current_blueprint=current_blueprint)
            if active_provider == "cloud_gemini" and not (self.cloud_keys and self.cloud_keys.get_key_internal()):
                used_provider = "deterministic (cloud key not configured)"
            else:
                used_provider = "deterministic_router"

        return self._dispatch_intent(intent, text=text, provider=used_provider)

    def _handle_slash_command(self, raw: str) -> Optional[Dict[str, Any]]:
        tokens = raw.strip().split()
        cmd = tokens[0].lower()
        rest = tokens[1:]

        if cmd in ("/help", "/?"):
            return {
                "ok": True,
                "provider": "cli_in_ui",
                "intent": "chat",
                "reply": (
                    "Embedded Unity CLI-in-UI commands: "
                    "/skills | /run <skill_id> [k=v] | /status | /disk | /fleet | /doctor | "
                    "/advice | /ledger | /gaps | /drills | /webscan | /scan <path> | /pair [CODE] | "
                    "/c2 <attest|elevated|containment|normal> [node] | /layout <command_center|incident_response|fleet_c2|ai_lab|minimal_tier0>"
                ),
            }
        if cmd == "/skills":
            skills = self.executor.list_skills()
            lines = [f"{s['id']:26} [{s['risk']:10}] {s['title']}" for s in skills]
            return {
                "ok": True,
                "provider": "cli_in_ui",
                "intent": "skill_executed",
                "reply": f"{len(skills)} governed skills available in {self.executor.role.upper()} mode.",
                "execution": {
                    "ok": True,
                    "title": "Available Governed Skills",
                    "mode": "cli_in_ui",
                    "duration_ms": 0.1,
                    "output": "\n".join(lines),
                },
            }
        if cmd == "/layout":
            preset = rest[0] if rest else "command_center"
            if preset not in DEFAULT_GENUI_PRESETS:
                return {"ok": False, "provider": "cli_in_ui", "error": f"Unknown preset '{preset}'. Choices: {', '.join(DEFAULT_GENUI_PRESETS)}"}
            return self._dispatch_intent({"intent": "genui", "blueprint": DEFAULT_GENUI_PRESETS[preset]}, text=raw, provider="cli_in_ui")
        if cmd == "/run" and rest:
            sid = rest[0]
            params: Dict[str, Any] = {}
            for tok in rest[1:]:
                if "=" in tok:
                    k, v = tok.split("=", 1)
                    params[k.strip()] = v.strip()
            return self._dispatch_intent({"intent": "run_skill", "skill_id": sid, "params": params}, text=raw, provider="cli_in_ui")

        shortcuts = {
            "/status": ("sentinel_status" if self.executor.role == "host" else "system_health", {}),
            "/disk": ("disk_usage", {}),
            "/services": ("service_status", {}),
            "/network": ("network_interfaces", {}),
            "/firewall": ("firewall_status", {}),
            "/usb": ("usb_devices", {}),
            "/auditd": ("auditd_status", {}),
            "/models": ("ollama_models", {}),
            "/fleet": ("hive_fleet_status", {}),
            "/updates": ("updater_status", {}),
            "/doctor": ("doctor_check", {}),
            "/advice": ("sentinel_advice", {}),
            "/ledger": ("verify_ledger", {}),
            "/gaps": ("inspect_knowledge_gaps", {}),
            "/drills": ("run_gemma_drills", {}),
            "/webscan": ("webshield_scan", {}),
        }
        if cmd in shortcuts:
            sid, params = shortcuts[cmd]
            return self._dispatch_intent({"intent": "run_skill", "skill_id": sid, "params": params}, text=raw, provider="cli_in_ui")
        if cmd == "/scan":
            return self._dispatch_intent({"intent": "run_skill", "skill_id": "clam_scan_path", "params": {"path": rest[0] if rest else "/tmp"}}, text=raw, provider="cli_in_ui")
        if cmd == "/pair":
            if rest:
                return self._dispatch_intent({"intent": "run_skill", "skill_id": "pair_with_host", "params": {"pair_code": rest[0]}}, text=raw, provider="cli_in_ui")
            return self._dispatch_intent({"intent": "run_skill", "skill_id": "generate_pair_code", "params": {}}, text=raw, provider="cli_in_ui")
        if cmd == "/c2" and rest:
            sub = rest[0].lower()
            node = rest[1] if len(rest) > 1 else "*"
            if sub == "attest":
                return self._dispatch_intent({"intent": "run_skill", "skill_id": "c2_attest_node", "params": {"node_id": node}}, text=raw, provider="cli_in_ui")
            if sub.upper() in ALLOWED_POSTURES:
                return self._dispatch_intent({"intent": "run_skill", "skill_id": "c2_set_posture", "params": {"node_id": node, "posture": sub.upper()}}, text=raw, provider="cli_in_ui")
        return {"ok": False, "provider": "cli_in_ui", "error": f"Unknown slash command '{cmd}'. Type /help for available commands."}

    def _dispatch_intent(self, intent: Dict[str, Any], *, text: str, provider: str) -> Dict[str, Any]:
        kind = intent.get("intent", "chat")

        if kind == "genui":
            bp = validate_genui_blueprint(intent["blueprint"])
            return {
                "ok": True,
                "provider": provider,
                "intent": "genui",
                "reply": f"Composed '{bp['name']}' workspace with {len(bp['widgets'])} action-bound widget(s).",
                "blueprint": bp,
            }

        if kind == "fleet_message":
            relayed = self.hive_bus.relay_peer_message(
                from_node=f"{self.executor.role}-hud-ai",
                to_node=str(intent.get("to_node") or "BROADCAST"),
                message=str(intent.get("message") or text),
            )
            return {
                "ok": True,
                "provider": provider,
                "intent": "fleet_message",
                "reply": f"Relayed message to {relayed['message']['to']} via Host Hub.",
                "fleet_result": relayed,
            }

        if kind == "run_skill":
            skill_id = str(intent["skill_id"])
            params = dict(intent.get("params") or {})
            try:
                outcome = self.executor.request_skill(
                    skill_id,
                    params,
                    requested_by=f"unity_ai ({provider})",
                    reason=f"Requested: {text[:160]}",
                )
            except SkillSecurityError as exc:
                return {
                    "ok": False,
                    "provider": provider,
                    "intent": "blocked",
                    "reply": f"Blocked by Unity guardrails: {exc}",
                    "error": str(exc),
                }

            if outcome.get("status") == "approval_required":
                apr = outcome["approval"]
                return {
                    "ok": True,
                    "provider": provider,
                    "intent": "approval_required",
                    "reply": (
                        f"Prepared '{apr['title']}' ({apr['risk']}). "
                        "Review the exact command preview and click Approve & Run in the HUD."
                    ),
                    "approval": apr,
                }

            first_line = (outcome.get("output") or "").splitlines()[0] if outcome.get("output") else "completed"
            return {
                "ok": True,
                "provider": provider,
                "intent": "skill_executed",
                "reply": f"Ran '{outcome['title']}' ({outcome['duration_ms']} ms): {first_line[:180]}",
                "execution": outcome,
            }

        custom_reply = intent.get("reply")
        return {
            "ok": True,
            "provider": provider,
            "intent": "chat",
            "reply": str(custom_reply) if custom_reply else (
                f"Unity AI ({self.executor.role.upper()} mode, engine={self.provider}) ready. "
                "Ask in plain English or type /help for CLI-in-UI slash commands (e.g. /doctor, /fleet, /advice, /scan /tmp, /layout incident_response)."
            ),
        }

    def _deterministic_plan(self, text: str, *, current_blueprint: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        low = text.lower()

        if any(tok in low for tok in ("git push", "sftp-mirror", "publish-release", "repo-push")):
            return {"intent": "run_skill", "skill_id": "forbidden_publish_action", "params": {}}

        # Conversational layout refinement ("add usbguard to my dashboard")
        if current_blueprint is not None and any(w in low for w in ("layout", "dashboard", "workspace", "widget", "panel")):
            refined = refine_blueprint_conversationally(current_blueprint, text)
            if refined is not None:
                return {"intent": "genui", "blueprint": refined}

        if any(w in low for w in ("layout", "dashboard", "widget", "genui", "redesign", "compose view")):
            if "incident" in low or "breach" in low or "containment" in low:
                return {"intent": "genui", "blueprint": DEFAULT_GENUI_PRESETS["incident_response"]}
            if "fleet" in low or "c2" in low or "node" in low:
                return {"intent": "genui", "blueprint": DEFAULT_GENUI_PRESETS["fleet_c2"]}
            if "ai" in low or "drill" in low or "webshield" in low or "lab" in low:
                return {"intent": "genui", "blueprint": DEFAULT_GENUI_PRESETS["ai_lab"]}
            if "minimal" in low or "compact" in low or "tier 0" in low:
                return {"intent": "genui", "blueprint": DEFAULT_GENUI_PRESETS["minimal_tier0"]}
            return {"intent": "genui", "blueprint": DEFAULT_GENUI_PRESETS["command_center"]}

        m_msg = re.search(r"(?:message|notify|tell\s+node)\s+([A-Za-z0-9._-]+)\s*[:,-]\s*(.+)$", text, re.I)
        if m_msg:
            return {"intent": "fleet_message", "to_node": m_msg.group(1), "message": m_msg.group(2).strip()}

        m_pair = re.search(r"\b(FRIT-[A-Z0-9]{4}-[A-Z0-9]{4}-[A-Z0-9]{4})\b", text, re.I)
        if m_pair:
            return {"intent": "run_skill", "skill_id": "pair_with_host", "params": {"pair_code": m_pair.group(1).upper()}}
        if ("pair" in low or "pairing" in low) and any(w in low for w in ("generate", "create", "new", "code", "key", "laptop", "node")):
            return {"intent": "run_skill", "skill_id": "generate_pair_code", "params": {}}

        # C2 posture & directives
        for posture in ALLOWED_POSTURES:
            if posture.lower() in low and ("posture" in low or "enforce" in low or "c2" in low or "restore" in low):
                m_node = re.search(r"(?:on|to)\s+([A-Za-z0-9._-]+)", text, re.I)
                target = m_node.group(1) if m_node and m_node.group(1).lower() not in ("all", "nodes", "fleet") else "*"
                return {"intent": "run_skill", "skill_id": "c2_set_posture", "params": {"node_id": target, "posture": posture}}
        if "attest" in low:
            return {"intent": "run_skill", "skill_id": "c2_attest_node", "params": {"node_id": "*"}}
        if "purge" in low and "context" in low:
            return {"intent": "run_skill", "skill_id": "c2_purge_context", "params": {"node_id": "*"}}

        for cmd in ALLOWED_NODE_C2_ACTIONS:
            if cmd in low or (cmd == "suite_update" and "push update" in low):
                m_node = re.search(r"(?:on|to)\s+([A-Za-z0-9._-]+)", text, re.I)
                target = m_node.group(1) if m_node and m_node.group(1).lower() not in ("all", "nodes", "fleet") else "*"
                return {"intent": "run_skill", "skill_id": "dispatch_node_command", "params": {"node_id": target, "cmd": cmd}}

        # Advice escalation / application
        m_esc = re.search(r"escalate\s+advice\s+(\d+)", low)
        if m_esc:
            return {"intent": "run_skill", "skill_id": "escalate_advice", "params": {"index": int(m_esc.group(1))}}
        m_app = re.search(r"apply\s+advice\s+(\d+)", low)
        if m_app:
            return {"intent": "run_skill", "skill_id": "apply_advice", "params": {"index": int(m_app.group(1))}}
        if "advice" in low:
            return {"intent": "run_skill", "skill_id": "sentinel_advice", "params": {}}

        # USBGuard allow/block
        m_usb_a = re.search(r"allow\s+usb(?:\s+device)?\s+(\d+)", low)
        if m_usb_a:
            return {"intent": "run_skill", "skill_id": "usbguard_allow_device", "params": {"device_id": int(m_usb_a.group(1))}}
        m_usb_b = re.search(r"block\s+usb(?:\s+device)?\s+(\d+)", low)
        if m_usb_b:
            return {"intent": "run_skill", "skill_id": "usbguard_block_device", "params": {"device_id": int(m_usb_b.group(1))}}

        # Pause / Resume
        if "pause" in low and ("monitor" in low or "game" in low or "sentinel" in low):
            return {"intent": "run_skill", "skill_id": "pause_monitoring", "params": {}}
        if "resume" in low and ("monitor" in low or "sentinel" in low):
            return {"intent": "run_skill", "skill_id": "resume_monitoring", "params": {}}

        # WebShield
        if ("website" in low or "webshield" in low) and "baseline" in low:
            return {"intent": "run_skill", "skill_id": "webshield_baseline", "params": {}}
        if "website" in low or "webshield" in low:
            return {"intent": "run_skill", "skill_id": "webshield_scan", "params": {}}

        # Drills & Knowledge trainer
        if "drill" in low:
            return {"intent": "run_skill", "skill_id": "run_gemma_drills", "params": {}}
        if "rebuild" in low and "gemma" in low:
            return {"intent": "run_skill", "skill_id": "rebuild_gemma_models", "params": {}}
        if "knowledge gap" in low or "gaps" in low:
            if "escalate" in low or "cloud" in low:
                return {"intent": "run_skill", "skill_id": "escalate_gaps_cloud", "params": {}}
            return {"intent": "run_skill", "skill_id": "inspect_knowledge_gaps", "params": {}}

        if "test alert" in low or "test-alert" in low:
            return {"intent": "run_skill", "skill_id": "test_alert", "params": {}}
        if "ledger" in low or "vault" in low:
            return {"intent": "run_skill", "skill_id": "verify_ledger", "params": {}}

        if "clam" in low or "malware" in low or "virus" in low or low.startswith("scan "):
            m_path = re.search(r"(/[A-Za-z0-9._/@+-]+)", text)
            return {"intent": "run_skill", "skill_id": "clam_scan_path", "params": {"path": m_path.group(1) if m_path else "/tmp"}}

        if "doctor" in low or "post-install" in low or "fix host" in low:
            if "fix" in low or "repair" in low:
                return {"intent": "run_skill", "skill_id": "post_install_doctor_fix", "params": {}}
            return {"intent": "run_skill", "skill_id": "doctor_check", "params": {}}

        if any(w in low for w in ("pull update", "update now", "update fritshield", "check for update")):
            if "status" in low or "when" in low:
                return {"intent": "run_skill", "skill_id": "updater_status", "params": {}}
            return {"intent": "run_skill", "skill_id": "pull_suite_updates", "params": {}}

        m_rst = re.search(r"restart\s+([A-Za-z0-9._-]+(?:\.service)?)", text, re.I)
        if m_rst:
            svc = m_rst.group(1)
            if not svc.endswith(".service"):
                svc += ".service"
            return {"intent": "run_skill", "skill_id": "restart_sentinel_service", "params": {"service": svc}}

        for node in self.hive_bus.get_fleet_snapshot().get("nodes", []):
            nid = node["node_id"]
            if nid.lower() in low:
                return {"intent": "run_skill", "skill_id": "node_query_status", "params": {"node_id": nid}}

        if "discover" in low and "host" in low:
            return {"intent": "run_skill", "skill_id": "discover_host", "params": {}}
        if any(w in low for w in ("fleet", "workstation", "nodes", "checking in", "hive")):
            return {"intent": "run_skill", "skill_id": "hive_fleet_status", "params": {}}
        if any(w in low for w in ("disk", "storage", "drive", "space")):
            return {"intent": "run_skill", "skill_id": "disk_usage", "params": {}}
        if any(w in low for w in ("auditd", "audit")):
            return {"intent": "run_skill", "skill_id": "auditd_status", "params": {}}
        if any(w in low for w in ("firewall", "ufw")):
            return {"intent": "run_skill", "skill_id": "firewall_status", "params": {}}
        if "ssh" in low:
            return {"intent": "run_skill", "skill_id": "ssh_status", "params": {}}
        if "samba" in low or "smb" in low:
            return {"intent": "run_skill", "skill_id": "samba_status", "params": {}}
        if any(w in low for w in ("network", "ip ", "port", "interface")):
            return {"intent": "run_skill", "skill_id": "network_interfaces", "params": {}}
        if "usb" in low:
            return {"intent": "run_skill", "skill_id": "usb_devices", "params": {}}
        if any(w in low for w in ("ollama", "model", "gemma")):
            return {"intent": "run_skill", "skill_id": "ollama_models", "params": {}}
        if any(w in low for w in ("service", "daemon", "running")):
            return {"intent": "run_skill", "skill_id": "service_status", "params": {}}
        if any(w in low for w in ("updater", "version")):
            return {"intent": "run_skill", "skill_id": "updater_status", "params": {}}
        if any(w in low for w in ("health", "uptime", "cpu", "load", "memory", "ram", "status")):
            return {"intent": "run_skill", "skill_id": "system_health", "params": {}}

        return {"intent": "chat"}

    def _build_planner_system_prompt(self) -> str:
        skills_brief = [
            {"id": s["id"], "risk": s["risk"], "params": s["params_schema"], "desc": s["description"]}
            for s in self.executor.list_skills()
        ]
        return (
            "You are FritShield Unity AI control-center router. Output ONLY valid JSON (no markdown).\n"
            "Never suggest arbitrary shell commands or internal git push/release scripts.\n"
            "Choose one intent:\n"
            '1) {"intent":"run_skill","skill_id":"<id from catalog>","params":{...}}\n'
            '2) {"intent":"genui","blueprint":{"name":"...","description":"...","widgets":[{"type":"<allowed_widget>","title":"...","col_span":6}]}}\n'
            '3) {"intent":"fleet_message","to_node":"<node_id or BROADCAST>","message":"..."}\n'
            '4) {"intent":"chat","reply":"<concise helpful answer>"}\n'
            f"Allowed widgets: {sorted(ALLOWED_WIDGET_TYPES)}\n"
            f"Role={self.executor.role}. Catalog={json.dumps(skills_brief)}"
        )

    def _try_ollama_plan(self, text: str) -> Optional[Dict[str, Any]]:
        if not self.ollama_url.startswith(("http://127.0.0.1:", "http://localhost:")):
            return None
        payload = {
            "model": self.ollama_model,
            "stream": False,
            "format": "json",
            "messages": [
                {"role": "system", "content": self._build_planner_system_prompt()},
                {"role": "user", "content": f"<USER_REQUEST>{text[:800]}</USER_REQUEST>"},
            ],
            "options": {"temperature": 0.1, "num_predict": 320},
        }
        req = urllib.request.Request(
            self.ollama_url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=8) as resp:
                body = json.loads(resp.read(32768).decode("utf-8"))
            content = ((body.get("message") or {}).get("content") or "").strip()
            parsed = json.loads(content)
            if isinstance(parsed, dict) and parsed.get("intent") in ("run_skill", "genui", "fleet_message", "chat"):
                return parsed
        except Exception:
            return None
        return None

    def _try_cloud_gemini_plan(self, text: str) -> Optional[Dict[str, Any]]:
        """Opt-in BYOK Cloud Gemini structured intent planner (pure stdlib HTTPS, zero pip deps)."""
        api_key = self.cloud_keys.get_key_internal() if self.cloud_keys else ""
        if not api_key:
            return None
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{self.cloud_model}:generateContent"
        payload = {
            "systemInstruction": {"parts": [{"text": self._build_planner_system_prompt()}]},
            "contents": [{"role": "user", "parts": [{"text": f"<USER_REQUEST>{text[:800]}</USER_REQUEST>"}]}],
            "generationConfig": {"temperature": 0.1, "responseMimeType": "application/json", "maxOutputTokens": 384},
        }
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json", "x-goog-api-key": api_key},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=12) as resp:
                body = json.loads(resp.read(65536).decode("utf-8"))
            candidates = body.get("candidates") or []
            if not candidates:
                return None
            parts = ((candidates[0].get("content") or {}).get("parts")) or []
            raw_text = "".join(str(p.get("text") or "") for p in parts).strip()
            parsed = json.loads(raw_text)
            if isinstance(parsed, dict) and parsed.get("intent") in ("run_skill", "genui", "fleet_message", "chat"):
                return parsed
        except Exception:
            return None
        return None
