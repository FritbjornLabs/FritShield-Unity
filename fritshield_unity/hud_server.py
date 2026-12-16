"""
Strictly Loopback Zero-CLI Unity HUD HTTP Server (v0.2).

The HUD is the central stage, control center, and embedded governed CLI-in-UI:
- 4 selectable AI engines: Deterministic, Local Ollama, Cloud Gemini (BYOK 0600), Hybrid Auto
- Embedded CLI-in-UI slash commands + natural language + live stage transcript
- 14 action-bound GenUI widgets + conversational refinement + Incident Response preset
- 1-click Approval Cards for mutating/privileged skills
- Strictly loopback binding, ephemeral `X-Unity-Token` CSRF defense, pull-only boundary
"""

from __future__ import annotations

import argparse
import hmac
import json
import os
import secrets
import threading
import time
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List, Tuple
from urllib.parse import urlparse

from . import __version__
from .ai_router import (
    DEFAULT_GENUI_PRESETS,
    CloudKeyStore,
    UnityAIRouter,
    validate_genui_blueprint,
)
from .hive_bus import HubAndSpokeHiveBus
from .orchestrator import UnityOrchestrator
from .skillset import SkillExecutor, SkillSecurityError, UnityAuditLedger

ALLOWED_LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}
STATIC_DIR = Path(__file__).resolve().parent / "static"


class UnityRuntime:
    """In-process state container powering the FritShield Unity HUD."""

    def __init__(
        self,
        *,
        role: str = "host",
        state_dir: Path | None = None,
        sandbox_mode: bool = True,
        provider: str = "deterministic",
        use_ollama: bool = False,
        ollama_model: str = "gemma4-fast",
        cloud_model: str = "gemini-3.1-flash-lite",
    ) -> None:
        self.sandbox_mode = bool(sandbox_mode)
        self.state_dir = Path(
            state_dir or (Path.home() / ".local" / "state" / "fritshield-unity-sandbox")
        )
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self.token = secrets.token_hex(32)
        self.audit = UnityAuditLedger(self.state_dir / "unity_audit.jsonl")
        self.cloud_keys = CloudKeyStore(self.state_dir / "cloud_gemini.key")
        self.hive_bus = HubAndSpokeHiveBus(sandbox_mode=self.sandbox_mode)
        self.orchestrator = UnityOrchestrator(role=role, sandbox_mode=self.sandbox_mode)
        self.executor = SkillExecutor(
            role=role,
            audit_ledger=self.audit,
            sandbox_mode=self.sandbox_mode,
            hive_bus=self.hive_bus,
        )
        self.ai_router = UnityAIRouter(
            executor=self.executor,
            hive_bus=self.hive_bus,
            cloud_keys=self.cloud_keys,
            provider=provider,
            ollama_model=ollama_model,
            cloud_model=cloud_model,
            use_ollama=use_ollama,
        )
        self._lock = threading.RLock()
        self.active_blueprint: Dict[str, Any] = dict(
            DEFAULT_GENUI_PRESETS["minimal_tier0" if role == "node" else "command_center"]
        )
        self.stage_transcript: List[Dict[str, Any]] = [
            {
                "id": "boot-0",
                "ts_epoch": round(time.time(), 3),
                "input": "system:boot",
                "provider": "unity_hud",
                "intent": "chat",
                "reply": (
                    f"FritShield Unity {__version__} Stage online ({role.upper()} package, "
                    f"sandbox={self.sandbox_mode}). Type natural language or /help for embedded CLI commands."
                ),
                "output": "",
            }
        ]
        self.audit.append("unity_hud_started", {"role": role, "sandbox_mode": self.sandbox_mode, "version": __version__})

    def record_stage_entry(self, *, user_input: str, res: Dict[str, Any]) -> None:
        raw_out = ""
        if isinstance(res.get("execution"), dict):
            raw_out = str(res["execution"].get("output") or "")
        elif res.get("output"):
            raw_out = str(res.get("output") or "")
        elif res.get("fleet_result"):
            raw_out = json.dumps(res["fleet_result"], indent=2)
        entry = {
            "id": f"st-{secrets.token_hex(4)}",
            "ts_epoch": round(time.time(), 3),
            "input": user_input[:240],
            "provider": str(res.get("provider") or res.get("mode") or "unity"),
            "intent": str(res.get("intent") or res.get("status") or "info"),
            "ok": bool(res.get("ok", True)),
            "reply": str(res.get("reply") or res.get("error") or res.get("title") or "Done"),
            "output": raw_out[:4000],
        }
        with self._lock:
            self.stage_transcript.append(entry)
            if len(self.stage_transcript) > 40:
                self.stage_transcript = self.stage_transcript[-40:]

    def set_role(self, role: str) -> Dict[str, Any]:
        if not self.sandbox_mode:
            raise SkillSecurityError("Role switching is only allowed in sandbox mode.")
        if role not in ("host", "node"):
            raise ValueError("role must be 'host' or 'node'")
        with self._lock:
            self.executor.set_role(role)
            self.orchestrator.set_role(role)
            self.active_blueprint = dict(
                DEFAULT_GENUI_PRESETS["minimal_tier0" if role == "node" else "command_center"]
            )
        self.audit.append("sandbox_role_switched", {"role": role})
        return self.get_state()

    def get_state(self) -> Dict[str, Any]:
        with self._lock:
            return {
                "version": __version__,
                "role": self.executor.role,
                "package_name": f"fritshield-unity-{self.executor.role}",
                "sandbox_mode": self.sandbox_mode,
                "pull_only_boundary": True,
                "topology": "hub_and_spoke",
                "ai_engine": self.ai_router.engine_status(),
                "pipeline": self.orchestrator.get_pipeline(),
                "skills": self.executor.list_skills(),
                "approvals": self.executor.list_approvals(),
                "fleet": self.hive_bus.get_fleet_snapshot(),
                "updater": self.hive_bus.get_updater_status(),
                "audit_verify": self.audit.verify(),
                "audit_recent": self.audit.recent(25),
                "blueprint": self.active_blueprint,
                "presets": list(DEFAULT_GENUI_PRESETS.keys()),
                "stage_transcript": list(reversed(self.stage_transcript[-20:])),
            }


def create_unity_server(
    *,
    host: str = "127.0.0.1",
    port: int = 8797,
    runtime: UnityRuntime | None = None,
) -> Tuple[ThreadingHTTPServer, UnityRuntime]:
    if host not in ALLOWED_LOOPBACK_HOSTS:
        raise ValueError(f"Refusing non-loopback HUD bind address: {host!r}")
    rt = runtime or UnityRuntime()

    class UnityRequestHandler(BaseHTTPRequestHandler):
        server_version = "FritShieldUnityHUD/0.2"

        def log_message(self, fmt: str, *args: Any) -> None:
            return

        def _send_json(self, status: int, payload: Dict[str, Any]) -> None:
            body = json.dumps(payload).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.end_headers()
            self.wfile.write(body)

        def _send_file(self, path: Path, content_type: str, *, inject_token: bool = False) -> None:
            data = path.read_bytes()
            if inject_token:
                data = data.replace(b"__UNITY_TOKEN__", rt.token.encode("utf-8"))
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'",
            )
            self.end_headers()
            self.wfile.write(data)

        def _check_host_header(self) -> bool:
            raw_host = (self.headers.get("Host") or "").split(":")[0].strip("[]").lower()
            return raw_host in ALLOWED_LOOPBACK_HOSTS

        def _check_mutating_auth(self) -> bool:
            if not self._check_host_header():
                return False
            origin = self.headers.get("Origin")
            if origin:
                parsed = urlparse(origin)
                if (parsed.hostname or "").lower() not in ALLOWED_LOOPBACK_HOSTS:
                    return False
            supplied = (self.headers.get("X-Unity-Token") or "").strip()
            return bool(supplied) and hmac.compare_digest(supplied, rt.token)

        def _read_json_body(self) -> Dict[str, Any]:
            length = int(self.headers.get("Content-Length") or "0")
            if length < 0 or length > 65536:
                raise ValueError("Request body too large.")
            if length == 0:
                return {}
            raw = self.rfile.read(length).decode("utf-8")
            obj = json.loads(raw)
            if not isinstance(obj, dict):
                raise ValueError("JSON body must be an object.")
            return obj

        def do_GET(self) -> None:
            if not self._check_host_header():
                self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "error": "invalid_host_header"})
                return
            path = urlparse(self.path).path
            if path in ("/", "/index.html"):
                self._send_file(STATIC_DIR / "index.html", "text/html; charset=utf-8", inject_token=True)
                return
            if path == "/styles.css":
                self._send_file(STATIC_DIR / "styles.css", "text/css; charset=utf-8")
                return
            if path == "/app.js":
                self._send_file(STATIC_DIR / "app.js", "application/javascript; charset=utf-8")
                return
            if path == "/api/v1/health":
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "ok": True,
                        "version": __version__,
                        "role": rt.executor.role,
                        "sandbox_mode": rt.sandbox_mode,
                        "ai_provider": rt.ai_router.provider,
                    },
                )
                return
            if path == "/api/v1/state":
                self._send_json(HTTPStatus.OK, rt.get_state())
                return
            self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "not_found"})

        def do_DELETE(self) -> None:
            if not self._check_mutating_auth():
                self._send_json(HTTPStatus.UNAUTHORIZED, {"ok": False, "error": "unauthorized_or_bad_origin"})
                return
            path = urlparse(self.path).path
            if path == "/api/v1/ai/cloud-key":
                status = rt.cloud_keys.clear_key()
                rt.audit.append("cloud_key_cleared", {"role": rt.executor.role})
                self._send_json(HTTPStatus.OK, {"ok": True, "cloud_key": status})
                return
            self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "not_found"})

        def do_POST(self) -> None:
            if not self._check_mutating_auth():
                self._send_json(HTTPStatus.UNAUTHORIZED, {"ok": False, "error": "unauthorized_or_bad_origin"})
                return
            path = urlparse(self.path).path
            try:
                body = self._read_json_body()
                if path == "/api/v1/ai/ask":
                    prompt_str = str(body.get("prompt") or "")
                    res = rt.ai_router.handle_request(
                        prompt_str,
                        provider_override=body.get("provider"),
                        allow_ollama=body.get("allow_ollama"),
                        current_blueprint=rt.active_blueprint,
                    )
                    if res.get("intent") == "genui" and res.get("blueprint"):
                        with rt._lock:
                            rt.active_blueprint = res["blueprint"]
                    rt.record_stage_entry(user_input=prompt_str, res=res)
                    self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
                    return

                if path == "/api/v1/ai/engine":
                    eng = rt.ai_router.configure_engine(
                        provider=body.get("provider"),
                        ollama_model=body.get("ollama_model"),
                        cloud_model=body.get("cloud_model"),
                    )
                    rt.audit.append("ai_engine_configured", {"provider": eng["provider"], "cloud_model": eng["cloud_model"]})
                    self._send_json(HTTPStatus.OK, {"ok": True, "ai_engine": eng})
                    return

                if path == "/api/v1/ai/cloud-key":
                    status = rt.cloud_keys.save_key(str(body.get("api_key") or ""))
                    rt.audit.append("cloud_key_saved", {"source": status["source"], "fingerprint": status["fingerprint"]})
                    self._send_json(HTTPStatus.OK, {"ok": True, "cloud_key": status})
                    return

                if path == "/api/v1/stage/clear":
                    with rt._lock:
                        rt.stage_transcript.clear()
                    self._send_json(HTTPStatus.OK, {"ok": True})
                    return

                if path == "/api/v1/skills/run":
                    sid = str(body.get("skill_id") or "")
                    res = rt.executor.request_skill(
                        sid,
                        dict(body.get("params") or {}),
                        requested_by="hud_click",
                        reason=str(body.get("reason") or ""),
                    )
                    rt.record_stage_entry(user_input=f"/run {sid}", res=res)
                    self._send_json(HTTPStatus.OK, res)
                    return

                if path.startswith("/api/v1/approvals/") and path.endswith(("/approve", "/reject")):
                    parts = path.strip("/").split("/")
                    approval_id = parts[3]
                    approve = parts[4] == "approve"
                    res = rt.executor.decide_approval(approval_id, approve=approve)
                    rt.record_stage_entry(
                        user_input=f"{'approve' if approve else 'reject'}:{approval_id}",
                        res=res,
                    )
                    self._send_json(HTTPStatus.OK, res)
                    return

                if path == "/api/v1/genui/preset":
                    preset = str(body.get("preset") or "")
                    if preset in DEFAULT_GENUI_PRESETS:
                        bp = dict(DEFAULT_GENUI_PRESETS[preset])
                    elif isinstance(body.get("blueprint"), dict):
                        bp = validate_genui_blueprint(body["blueprint"])
                    else:
                        raise ValueError("Provide a valid 'preset' name or 'blueprint' object.")
                    with rt._lock:
                        rt.active_blueprint = bp
                    self._send_json(HTTPStatus.OK, {"ok": True, "blueprint": bp})
                    return

                if path == "/api/v1/pipeline/next":
                    res = rt.orchestrator.run_next_stage()
                    rt.audit.append("pipeline_stage_executed", {"role": rt.executor.role, "stage": res.get("executed_stage")})
                    self._send_json(HTTPStatus.OK, res)
                    return

                if path == "/api/v1/pipeline/reset":
                    pipe = rt.orchestrator.reset_pipeline()
                    self._send_json(HTTPStatus.OK, {"ok": True, "pipeline": pipe})
                    return

                if path == "/api/v1/sandbox/role":
                    state = rt.set_role(str(body.get("role") or ""))
                    self._send_json(HTTPStatus.OK, {"ok": True, "state": state})
                    return

                self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "not_found"})
            except (SkillSecurityError, ValueError) as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            except Exception as exc:
                self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "error": str(exc)})

    httpd = ThreadingHTTPServer((host, port), UnityRequestHandler)
    return httpd, rt


def main() -> int:
    parser = argparse.ArgumentParser(description="FritShield Unity Zero-CLI HUD Server")
    parser.add_argument("--role", choices=("host", "node"), default=os.environ.get("FRITSHIELD_UNITY_ROLE", "host"))
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8797)
    parser.add_argument("--live", action="store_true", help="Disable sandbox dry-run simulation for approved mutations")
    parser.add_argument("--provider", choices=("deterministic", "local_ollama", "cloud_gemini", "hybrid_auto"), default="deterministic")
    parser.add_argument("--use-ollama", action="store_true", help="Shortcut for --provider local_ollama")
    parser.add_argument("--ollama-model", default="gemma4-fast")
    parser.add_argument("--cloud-model", default="gemini-3.1-flash-lite")
    parser.add_argument("--open-browser", action="store_true", help="Launch Unity HUD in local desktop browser")
    args = parser.parse_args()

    rt = UnityRuntime(
        role=args.role,
        sandbox_mode=not args.live,
        provider=args.provider,
        use_ollama=args.use_ollama,
        ollama_model=args.ollama_model,
        cloud_model=args.cloud_model,
    )
    httpd, _ = create_unity_server(host=args.host, port=args.port, runtime=rt)
    url = f"http://{args.host}:{httpd.server_address[1]}/"
    print(f"[fritshield-unity] HUD listening on {url} (role={args.role}, sandbox={not args.live}, engine={rt.ai_router.provider})", flush=True)
    if args.open_browser:
        threading.Timer(0.4, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
