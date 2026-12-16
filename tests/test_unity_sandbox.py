"""Comprehensive test suite for the FritShield Unity sandbox."""

from __future__ import annotations

import http.client
import json
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path

from fritshield_unity.ai_router import UnityAIRouter, validate_genui_blueprint
from fritshield_unity.hive_bus import HubAndSpokeHiveBus
from fritshield_unity.hud_server import UnityRuntime, create_unity_server
from fritshield_unity.orchestrator import UnityOrchestrator
from fritshield_unity.skillset import SkillExecutor, SkillSecurityError, UnityAuditLedger
from deb_builder.build_debs import build_all


class TestUnitySandbox(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.root = Path(self.tmpdir.name)
        self.ledger = UnityAuditLedger(self.root / "unity_audit.jsonl")
        self.bus = HubAndSpokeHiveBus(
            sandbox_mode=True,
            live_hive_snapshot=str(self.root / "no_live_hive.json"),
            live_updater_status=str(self.root / "no_live_updater.json"),
        )

    def tearDown(self) -> None:
        self.tmpdir.cleanup()

    def test_tiered_guardrails_audit_chain_and_role_isolation(self) -> None:
        host_exec = SkillExecutor(role="host", audit_ledger=self.ledger, sandbox_mode=True, hive_bus=self.bus)
        node_exec = SkillExecutor(role="node", audit_ledger=self.ledger, sandbox_mode=True, hive_bus=self.bus)

        # 1. Read-only auto-executes immediately
        ro = host_exec.request_skill("hive_fleet_status")
        self.assertEqual(ro["status"], "executed")
        self.assertTrue(ro["ok"])
        self.assertIn("laptop-tier0-sandbox", ro["output"])

        # 2. Mutating/privileged requires 1-click HUD approval card
        pending = host_exec.request_skill("clam_scan_path", {"path": "/tmp"})
        self.assertEqual(pending["status"], "approval_required")
        apr_id = pending["approval"]["approval_id"]
        self.assertEqual(len(host_exec.list_approvals()), 1)

        # Approve executes once and rejects replay
        approved = host_exec.decide_approval(apr_id, approve=True)
        self.assertEqual(approved["status"], "executed")
        self.assertEqual(approved["mode"], "sandbox_simulated")
        with self.assertRaises(SkillSecurityError):
            host_exec.decide_approval(apr_id, approve=True)

        # Reject path never executes
        p2 = host_exec.request_skill("pull_suite_updates")
        rej = host_exec.decide_approval(p2["approval"]["approval_id"], approve=False)
        self.assertEqual(rej["status"], "rejected")

        # 3. Path traversal & injection rejected
        for bad_path in ("/etc/shadow", "/tmp/../etc/passwd", "/tmp; rm -rf /"):
            with self.assertRaises(SkillSecurityError):
                host_exec.request_skill("clam_scan_path", {"path": bad_path})

        # 4. Host-only skills NEVER exposed or runnable on Node role
        node_skill_ids = {s["id"] for s in node_exec.list_skills()}
        for host_only in (
            "generate_pair_code",
            "dispatch_node_command",
            "post_install_doctor_fix",
            "c2_set_posture",
            "apply_advice",
            "webshield_baseline",
            "usbguard_block_device",
        ):
            self.assertNotIn(host_only, node_skill_ids)
        self.assertIn("pair_with_host", node_skill_ids)
        self.assertIn("discover_host", node_skill_ids)
        with self.assertRaises(SkillSecurityError):
            node_exec.request_skill("generate_pair_code")
        with self.assertRaises(SkillSecurityError):
            node_exec.request_skill("c2_set_posture", {"node_id": "*", "posture": "CONTAINMENT"})

        # 5. SHA-256 forensic audit chain verifies cleanly
        ver = self.ledger.verify()
        self.assertTrue(ver["valid"])
        self.assertGreaterEqual(ver["entries"], 5)

    def test_ai_router_skills_genui_and_hub_pairing_roundtrip(self) -> None:
        host_exec = SkillExecutor(role="host", audit_ledger=self.ledger, sandbox_mode=True, hive_bus=self.bus)
        host_ai = UnityAIRouter(executor=host_exec, hive_bus=self.bus, use_ollama=False)

        # Pull-only boundary blocks publish/push prompts
        blocked = host_ai.handle_request("run git push and publish-release")
        self.assertFalse(blocked["ok"])
        self.assertEqual(blocked["intent"], "blocked")

        # GenUI layout synthesis
        gen = host_ai.handle_request("build a fleet dashboard layout")
        self.assertTrue(gen["ok"])
        self.assertEqual(gen["intent"], "genui")
        self.assertEqual(gen["blueprint"]["name"], "Fleet & Hub-and-Spoke C2")

        # Conversational layout refinement adds widgets without wiping existing view
        refined = host_ai.handle_request(
            "add usbguard and webshield to my dashboard",
            current_blueprint=gen["blueprint"],
        )
        self.assertTrue(refined["ok"])
        self.assertEqual(refined["intent"], "genui")
        wtypes = {w["type"] for w in refined["blueprint"]["widgets"]}
        self.assertIn("usbguard_matrix", wtypes)
        self.assertIn("webshield_panel", wtypes)
        self.assertIn("fleet_map", wtypes)

        # Hub-and-spoke AI message relay
        msg = host_ai.handle_request("message laptop-tier0-sandbox: verify auditd rules")
        self.assertTrue(msg["ok"])
        self.assertEqual(msg["intent"], "fleet_message")
        self.assertEqual(msg["fleet_result"]["routed_via"], "host-hub")

        # Host issues pairing code via AI -> Operator approves -> Node redeems via AI -> Operator approves
        pair_req = host_ai.handle_request("generate a new pairing key for laptop")
        self.assertEqual(pair_req["intent"], "approval_required")
        issued_exec = host_exec.decide_approval(pair_req["approval"]["approval_id"], approve=True)
        issued_code = json.loads(issued_exec["output"])["issued"]["pair_code"]
        self.assertTrue(issued_code.startswith("FRIT-"))

        node_exec = SkillExecutor(role="node", audit_ledger=self.ledger, sandbox_mode=True, hive_bus=self.bus)
        node_ai = UnityAIRouter(executor=node_exec, hive_bus=self.bus, use_ollama=False)
        node_req = node_ai.handle_request(f"pair with host using {issued_code}")
        self.assertEqual(node_req["intent"], "approval_required")
        paired_exec = node_exec.decide_approval(node_req["approval"]["approval_id"], approve=True)
        paired_data = json.loads(paired_exec["output"])["paired"]
        self.assertTrue(paired_data["ok"])
        self.assertEqual(paired_data["token_mode"], "0600 fritshield:fritshield")

    def test_hud_http_loopback_csrf_and_role_switch(self) -> None:
        # Must refuse non-loopback binding
        with self.assertRaises(ValueError):
            create_unity_server(host="0.0.0.0", port=0)

        rt = UnityRuntime(role="host", state_dir=self.root / "hud_state", sandbox_mode=True)
        srv, _ = create_unity_server(host="127.0.0.1", port=0, runtime=rt)
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        t.start()
        try:
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            # GET / injects token and returns HTML
            conn.request("GET", "/", headers={"Host": f"127.0.0.1:{port}"})
            r = conn.getresponse()
            html = r.read().decode("utf-8")
            self.assertEqual(r.status, 200)
            self.assertIn(rt.token, html)

            # POST without X-Unity-Token is rejected (401)
            conn.request(
                "POST",
                "/api/v1/ai/ask",
                body=json.dumps({"prompt": "check system health"}),
                headers={"Host": f"127.0.0.1:{port}", "Content-Type": "application/json"},
            )
            r_unauth = conn.getresponse()
            r_unauth.read()
            self.assertEqual(r_unauth.status, 401)

            # POST with valid token works
            auth_headers = {
                "Host": f"127.0.0.1:{port}",
                "Origin": f"http://127.0.0.1:{port}",
                "Content-Type": "application/json",
                "X-Unity-Token": rt.token,
            }
            conn.request("POST", "/api/v1/pipeline/next", body="{}", headers=auth_headers)
            r_pipe = conn.getresponse()
            pipe_data = json.loads(r_pipe.read().decode("utf-8"))
            self.assertEqual(r_pipe.status, 200)
            self.assertEqual(pipe_data["pipeline"]["completed_stages"], 1)

            # Switch sandbox role to node and verify Host-only skills disappear
            conn.request("POST", "/api/v1/sandbox/role", body=json.dumps({"role": "node"}), headers=auth_headers)
            r_role = conn.getresponse()
            role_data = json.loads(r_role.read().decode("utf-8"))
            self.assertEqual(r_role.status, 200)
            self.assertEqual(role_data["state"]["package_name"], "fritshield-unity-node")
            self.assertEqual(role_data["state"]["pipeline"]["total_stages"], 5)
            conn.close()
        finally:
            srv.shutdown()
            srv.server_close()

    def test_dual_deb_builder_host_and_node_packages(self) -> None:
        dist = self.root / "dist"
        host_deb, node_deb = build_all(dist, version="0.1.0")
        self.assertTrue(host_deb.is_file())
        self.assertTrue(node_deb.is_file())

        host_ctrl = subprocess.run(["dpkg-deb", "--info", str(host_deb)], check=True, capture_output=True, text=True).stdout
        node_ctrl = subprocess.run(["dpkg-deb", "--info", str(node_deb)], check=True, capture_output=True, text=True).stdout
        self.assertIn("Package: fritshield-unity-host", host_ctrl)
        self.assertIn("clamav-daemon", host_ctrl)
        self.assertIn("usbguard", host_ctrl)
        self.assertIn("Package: fritshield-unity-node", node_ctrl)
        self.assertIn("auditd", node_ctrl)
        self.assertNotIn("clamav-daemon", node_ctrl)
        self.assertNotIn("usbguard", node_ctrl)

        for deb_file, expected_desktop in (
            (host_deb, "fritshield-unity-host.desktop"),
            (node_deb, "fritshield-unity-node.desktop"),
        ):
            contents = subprocess.run(["dpkg-deb", "--contents", str(deb_file)], check=True, capture_output=True, text=True).stdout
            self.assertIn("/usr/bin/fritshield-unity-hud", contents)
            self.assertIn(expected_desktop, contents)
            self.assertIn("/etc/fritshield-unity/role.conf", contents)
            for forbidden in ("publish-release", "sftp-mirror", ".env", "id_ed25519"):
                self.assertNotIn(forbidden, contents)

    def test_genui_blueprint_validation_rejects_unknown_widgets(self) -> None:
        bp = validate_genui_blueprint(
            {
                "name": "Test",
                "widgets": [
                    {"type": "evil_xss_script", "title": "bad", "col_span": 12},
                    {"type": "fleet_map", "title": "Good", "col_span": 99},
                ],
            }
        )
        self.assertEqual(len(bp["widgets"]), 1)
        self.assertEqual(bp["widgets"][0]["type"], "fleet_map")
        self.assertEqual(bp["widgets"][0]["col_span"], 12)

    def test_cli_in_ui_slash_commands_and_cloud_byok_engine(self) -> None:
        import os
        from unittest import mock
        from fritshield_unity.ai_router import CloudKeyStore

        key_store = CloudKeyStore(self.root / "cloud_gemini.key")
        saved = key_store.save_key("EXAMPLE-SANDBOX-KEY-0000-12345678")
        self.assertTrue(saved["configured"])
        self.assertEqual(saved["fingerprint"], "****5678")
        self.assertNotIn("EXAMPLE-SANDBOX-KEY", json.dumps(saved))
        self.assertEqual(os.stat(self.root / "cloud_gemini.key").st_mode & 0o777, 0o600)

        host_exec = SkillExecutor(role="host", audit_ledger=self.ledger, sandbox_mode=True, hive_bus=self.bus)
        ai = UnityAIRouter(executor=host_exec, hive_bus=self.bus, cloud_keys=key_store, provider="cloud_gemini")

        # Embedded CLI-in-UI slash commands
        help_res = ai.handle_request("/help")
        self.assertTrue(help_res["ok"])
        self.assertEqual(help_res["provider"], "cli_in_ui")

        doc_res = ai.handle_request("/doctor")
        self.assertTrue(doc_res["ok"])
        self.assertEqual(doc_res["intent"], "skill_executed")
        self.assertIn("IPv4/DNS Hygiene", doc_res["execution"]["output"])

        c2_res = ai.handle_request("/c2 elevated laptop-tier0-sandbox")
        self.assertTrue(c2_res["ok"])
        self.assertEqual(c2_res["intent"], "approval_required")
        self.assertEqual(c2_res["approval"]["skill_id"], "c2_set_posture")

        # Mock Cloud Gemini response proposing a privileged skill -> STILL gated behind Approval Card!
        fake_cloud_body = json.dumps(
            {
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {
                                    "text": json.dumps(
                                        {
                                            "intent": "run_skill",
                                            "skill_id": "clam_scan_path",
                                            "params": {"path": "/var/tmp"},
                                        }
                                    )
                                }
                            ]
                        }
                    }
                ]
            }
        ).encode("utf-8")

        class _FakeResp:
            def __enter__(self):
                return self
            def __exit__(self, *a):
                return False
            def read(self, n=-1):
                return fake_cloud_body

        with mock.patch("urllib.request.urlopen", return_value=_FakeResp()):
            cloud_res = ai.handle_request("please scan temporary files with cloud reasoning")
        self.assertTrue(cloud_res["ok"])
        self.assertEqual(cloud_res["provider"], "cloud_gemini:gemini-3.1-flash-lite")
        self.assertEqual(cloud_res["intent"], "approval_required")
        self.assertEqual(cloud_res["approval"]["params"]["path"], "/var/tmp")

        # Clear key cleanly
        cleared = key_store.clear_key()
        self.assertFalse(cleared["configured"])

    def test_program_aware_cli_knowledge_pipes_autocomplete_and_approvals(self) -> None:
        rt = UnityRuntime(role="host", state_dir=self.root / "cli_state", sandbox_mode=True)
        cli = rt.cli_engine

        # Program knowledge: man, explain, apropos, live-state ask
        man_c2 = cli.execute("man c2")
        self.assertTrue(man_c2["ok"])
        self.assertIn("ed25519", man_c2["output"].lower())

        man_skill = cli.execute("man doctor_check")
        self.assertTrue(man_skill["ok"])
        self.assertIn("READ_ONLY", man_skill["output"])

        ask_nodes = cli.execute("ask which nodes are currently paired?")
        self.assertTrue(ask_nodes["ok"])
        self.assertIn("laptop-tier0-sandbox", ask_nodes["output"])

        ask_svcs = cli.execute("ask what services can I restart?")
        self.assertTrue(ask_svcs["ok"])
        self.assertIn("sentinel-healer.service", ask_svcs["output"])

        apropos = cli.execute("apropos usbguard")
        self.assertTrue(apropos["ok"])
        self.assertIn("usbguard", apropos["output"].lower())

        # Safe in-process pipes (zero shell)
        piped = cli.execute("skills | grep -i host | count")
        self.assertTrue(piped["ok"])
        self.assertIn("lines=", piped["output"])

        # Context-aware tab autocomplete
        comp_c2 = cli.complete("c2 ")
        vals_c2 = {s["value"] for s in comp_c2["suggestions"]}
        self.assertIn("attest", vals_c2)
        self.assertIn("posture", vals_c2)

        comp_svc = cli.complete("service restart au")
        self.assertTrue(any(s["value"] == "auditd.service" for s in comp_svc["suggestions"]))

        comp_node = cli.complete("fleet query lap")
        self.assertTrue(any(s["value"] == "laptop-tier0-sandbox" for s in comp_node["suggestions"]))

        # Approval triage directly inside CLI
        scan_req = cli.execute("scan /tmp")
        self.assertTrue(scan_req["ok"])
        self.assertEqual(scan_req["intent"], "approval_required")
        apr_id = scan_req["approval"]["approval_id"]

        apr_list = cli.execute("approvals")
        self.assertIn(apr_id, apr_list["output"])

        approved = cli.execute(f"approve {apr_id}")
        self.assertTrue(approved["ok"])
        self.assertEqual(approved["intent"], "approval_decided")
        self.assertIn("SANDBOX DRY-RUN APPROVED", approved["output"])

        # Runbook spawns interactive stepper GenUI workspace
        rb = cli.execute("runbook incident-containment --spawn-ui")
        self.assertTrue(rb["ok"])
        self.assertEqual(rb["intent"], "genui")
        self.assertEqual(rt.active_blueprint["widgets"][0]["type"], "composed")
        self.assertTrue(any(c["kind"] == "stepper" for c in rt.active_blueprint["widgets"][0]["components"]))

        # Security guardrails: pull-only & zero-shell enforcement in CLI
        for bad_cmd in ("git push origin main", "sudo rm -rf /", "bash -c id", "doctor && whoami"):
            blocked = cli.execute(bad_cmd)
            self.assertFalse(blocked["ok"])
            self.assertEqual(blocked["intent"], "blocked")

        # Role isolation in CLI: switching to node blocks Host-only C2
        sw = cli.execute("role node")
        self.assertTrue(sw["ok"])
        denied = cli.execute("c2 attest *")
        self.assertFalse(denied["ok"])
        self.assertEqual(denied["intent"], "blocked")

    def test_true_composable_genui_v2_synthesis_refinement_security_and_http_apis(self) -> None:
        rt = UnityRuntime(role="host", state_dir=self.root / "genui_state", sandbox_mode=True)
        srv, _ = create_unity_server(host="127.0.0.1", port=0, runtime=rt)
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        t.start()
        try:
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            headers = {
                "Host": f"127.0.0.1:{port}",
                "Origin": f"http://127.0.0.1:{port}",
                "Content-Type": "application/json",
                "X-Unity-Token": rt.token,
            }

            # 1. GET /api/v1/cli/knowledge returns full command/topic/primitive index
            conn.request("GET", "/api/v1/cli/knowledge", headers={"Host": f"127.0.0.1:{port}"})
            r_know = conn.getresponse()
            know_data = json.loads(r_know.read().decode("utf-8"))
            self.assertEqual(r_know.status, 200)
            self.assertIn("action_form", know_data["genui_primitives"])
            self.assertIn("mini_chart", know_data["genui_primitives"])

            # 2. Synthesize a targeted node war room via /api/v1/genui/compose
            conn.request(
                "POST",
                "/api/v1/genui/compose",
                body=json.dumps({"prompt": "build a containment war room for laptop-tier0-sandbox", "mode": "generate"}),
                headers=headers,
            )
            r_war = conn.getresponse()
            war_data = json.loads(r_war.read().decode("utf-8"))
            self.assertEqual(r_war.status, 200)
            self.assertIn("laptop-tier0-sandbox", war_data["blueprint"]["name"])
            all_kinds = {
                c["kind"]
                for w in war_data["blueprint"]["widgets"]
                if w["type"] == "composed"
                for c in w.get("components", [])
            }
            self.assertTrue({"callout", "kpi_strip", "action_form", "stepper", "mini_chart"}.issubset(all_kinds))

            # 3. Synthesize a tabbed all-in-one admin cockpit
            conn.request(
                "POST",
                "/api/v1/genui/compose",
                body=json.dumps({"prompt": "build an all-in-one tabbed admin cockpit", "mode": "generate"}),
                headers=headers,
            )
            r_tab = conn.getresponse()
            tab_data = json.loads(r_tab.read().decode("utf-8"))
            self.assertEqual(r_tab.status, 200)
            tab_kinds = {
                c["kind"]
                for w in tab_data["blueprint"]["widgets"]
                if w["type"] == "composed"
                for c in w.get("components", [])
            }
            self.assertIn("tabs", tab_kinds)
            self.assertIn("data_table", tab_kinds)

            # 4. Conversational refinement adds a chart & renames workspace
            conn.request(
                "POST",
                "/api/v1/genui/compose",
                body=json.dumps({"prompt": "add a chart of fleet attestation", "mode": "refine"}),
                headers=headers,
            )
            r_ref = conn.getresponse()
            ref_data = json.loads(r_ref.read().decode("utf-8"))
            self.assertEqual(r_ref.status, 200)
            self.assertGreater(len(ref_data["blueprint"]["widgets"]), len(tab_data["blueprint"]["widgets"]))

            # 5. Undo / Redo works
            conn.request("POST", "/api/v1/genui/undo", body="{}", headers=headers)
            r_undo = conn.getresponse()
            undo_data = json.loads(r_undo.read().decode("utf-8"))
            self.assertTrue(undo_data["ok"])
            self.assertEqual(undo_data["blueprint"]["name"], tab_data["blueprint"]["name"])

            conn.request("POST", "/api/v1/genui/redo", body="{}", headers=headers)
            r_redo = conn.getresponse()
            redo_data = json.loads(r_redo.read().decode("utf-8"))
            self.assertTrue(redo_data["ok"])
            self.assertEqual(redo_data["blueprint"]["name"], ref_data["blueprint"]["name"])

            # 6. Save, Load, and Delete custom workspace
            conn.request("POST", "/api/v1/genui/workspaces/save", body=json.dumps({"name": "Night Shift Ops"}), headers=headers)
            r_save = conn.getresponse()
            save_data = json.loads(r_save.read().decode("utf-8"))
            self.assertEqual(r_save.status, 200)
            ws_id = save_data["workspace"]["id"]

            conn.request("POST", "/api/v1/genui/workspaces/load", body=json.dumps({"id": ws_id}), headers=headers)
            r_load = conn.getresponse()
            self.assertEqual(r_load.status, 200)
            r_load.read()

            conn.request("DELETE", f"/api/v1/genui/workspaces/{ws_id}", headers=headers)
            r_del = conn.getresponse()
            self.assertEqual(r_del.status, 200)
            r_del.read()

            # 7. CLI exec + complete over HTTP
            conn.request("POST", "/api/v1/cli/exec", body=json.dumps({"command": "ui build service manager with restart form"}), headers=headers)
            r_cli = conn.getresponse()
            cli_data = json.loads(r_cli.read().decode("utf-8"))
            self.assertEqual(r_cli.status, 200)
            self.assertEqual(cli_data["intent"], "genui")
            self.assertIn("Service Control Center", cli_data["blueprint"]["name"])

            conn.request("POST", "/api/v1/cli/complete", body=json.dumps({"input": "ui "}), headers=headers)
            r_cmp = conn.getresponse()
            cmp_data = json.loads(r_cmp.read().decode("utf-8"))
            self.assertEqual(r_cmp.status, 200)
            self.assertTrue(any(s["value"] == "build" for s in cmp_data["suggestions"]))

            # 8. Security: XSS payload rejected by raw blueprint editor endpoint
            xss_bp = {
                "name": "Evil",
                "widgets": [
                    {
                        "type": "composed",
                        "title": "Bad",
                        "col_span": 6,
                        "components": [{"kind": "callout", "title": "x", "text": "<script>alert(1)</script>"}],
                    }
                ],
            }
            conn.request("POST", "/api/v1/genui/blueprint", body=json.dumps({"blueprint": xss_bp}), headers=headers)
            r_xss = conn.getresponse()
            r_xss.read()
            self.assertEqual(r_xss.status, 400)

            # 9. Role isolation: Host-only skill actions stripped when validating Node blueprint
            node_bp = validate_genui_blueprint(
                {
                    "name": "Node Test",
                    "widgets": [
                        {
                            "type": "composed",
                            "title": "Mixed",
                            "col_span": 6,
                            "components": [
                                {
                                    "kind": "action_bar",
                                    "actions": [
                                        {"type": "skill", "label": "Forbidden C2", "skill_id": "c2_set_posture", "params": {"node_id": "*", "posture": "CONTAINMENT"}},
                                        {"type": "skill", "label": "Allowed Doctor", "skill_id": "doctor_check", "params": {}},
                                    ],
                                }
                            ],
                        }
                    ],
                },
                allowed_skill_ids={"doctor_check", "system_health"},
            )
            acts = node_bp["widgets"][0]["components"][0]["actions"]
            self.assertEqual(len(acts), 1)
            self.assertEqual(acts[0]["skill_id"], "doctor_check")

            conn.close()
        finally:
            srv.shutdown()
            srv.server_close()

    def test_live_mode_bridge_adapters_and_coinstall_script(self) -> None:
        import os

        # Write a synthetic live sentinel-console-bridge snapshot to verify live-mode reading
        snap_path = self.root / "bridge_snapshot.json"
        snap_path.write_text(
            json.dumps(
                {
                    "collected_at": 1700000000.0,
                    "bridge_version": "1.0",
                    "status": {"service_active": True, "vault_snapshot_count": 15, "pending_advice_count": 1},
                    "advice": [{"index": 0, "risk": "low", "anomaly": "LIVE_BRIDGE_TEST_EVENT"}],
                    "ledger": {"valid": True, "entries": 42},
                    "knowledge_gaps": {"daemon_unresolved_gaps": 2, "daemon_resolved_gaps": 9},
                }
            ),
            encoding="utf-8",
        )
        live_exec = SkillExecutor(
            role="host",
            audit_ledger=self.ledger,
            sandbox_mode=False,
            hive_bus=self.bus,
            bridge_snapshot_path=str(snap_path),
        )
        st = live_exec.request_skill("sentinel_status")
        self.assertTrue(st["ok"])
        st_json = json.loads(st["output"])
        self.assertEqual(st_json["source"], "live_bridge")
        self.assertEqual(st_json["status"]["vault_snapshot_count"], 15)

        adv = live_exec.request_skill("sentinel_advice")
        adv_json = json.loads(adv["output"])
        self.assertEqual(adv_json["source"], "live_bridge")
        self.assertEqual(adv_json["pending"][0]["anomaly"], "LIVE_BRIDGE_TEST_EVENT")

        led = live_exec.request_skill("verify_ledger")
        led_json = json.loads(led["output"])
        self.assertEqual(led_json["source"], "live_bridge+unity")
        self.assertEqual(led_json["host_forensic_ledger"]["entries"], 42)

        gaps = live_exec.request_skill("inspect_knowledge_gaps")
        gaps_json = json.loads(gaps["output"])
        self.assertEqual(gaps_json["daemon_unresolved_gaps"], 2)

        # Verify install.sh runs cleanly into an isolated HOME without requiring root or a systemd user bus
        fake_home = self.root / "fake_home"
        fake_home.mkdir()
        env = dict(os.environ)
        env["HOME"] = str(fake_home)
        env["XDG_RUNTIME_DIR"] = str(self.root / "no_runtime_dir")
        repo_root = Path(__file__).resolve().parent.parent
        proc = subprocess.run(
            ["bash", str(repo_root / "install.sh"), "--role", "node"],
            env=env,
            capture_output=True,
            text=True,
            timeout=15,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertTrue((fake_home / ".local/bin/fritshield-unity-hud").is_file())
        self.assertTrue((fake_home / ".local/bin/fritshield-unity-ui").is_file())
        unit_file = fake_home / ".config/systemd/user/fritshield-unity-hud.service"
        self.assertTrue(unit_file.is_file())
        unit_text = unit_file.read_text(encoding="utf-8")
        self.assertIn("--role node", unit_text)
        self.assertIn("--host 127.0.0.1 --port 8797 --live", unit_text)
        self.assertTrue((fake_home / ".local/share/applications/fritshield-unity.desktop").is_file())

    def test_live_telemetry_collector_sparklines_cli_vitals_and_http_endpoint(self) -> None:
        rt = UnityRuntime(role="host", state_dir=self.root / "tel_state", sandbox_mode=True)
        # Take two samples so rolling history builds cleanly
        s1 = rt.telemetry.sample_once(include_slow=True)
        s2 = rt.telemetry.sample_once(include_slow=False)
        self.assertIn("cpu_pct", s1)
        self.assertIn("memory", s2)
        self.assertIn("disk", s2)
        self.assertGreaterEqual(len(s2["history"]), 2)

        # CLI `vitals` and `logs` + `explain telemetry`
        vit = rt.cli_engine.execute("vitals")
        self.assertTrue(vit["ok"])
        self.assertIn("LIVE TELEMETRY", vit["output"])
        self.assertIn("Memory", vit["output"])

        man_tel = rt.cli_engine.execute("explain telemetry")
        self.assertTrue(man_tel["ok"])
        self.assertIn("journald", man_tel["output"].lower())

        # GenUI v2 synthesizes live system monitor with sparklines & top processes
        mon = rt.cli_engine.execute("ui build live system monitor with CPU sparklines and journal")
        self.assertTrue(mon["ok"])
        self.assertEqual(mon["intent"], "genui")
        bp = mon["blueprint"]
        all_comps = [c for w in bp["widgets"] if w["type"] == "composed" for c in w.get("components", [])]
        self.assertTrue(any(c["kind"] == "mini_chart" and c["chart_type"] == "sparkline" for c in all_comps))
        self.assertTrue(any(c["kind"] == "data_table" and c["source"] == "telemetry.top_processes" for c in all_comps))
        self.assertTrue(any(c["kind"] == "log_stream" and c["source"] == "telemetry.journal_events" for c in all_comps))

        # HTTP GET /api/v1/telemetry returns live snapshot
        srv, _ = create_unity_server(host="127.0.0.1", port=0, runtime=rt)
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        t.start()
        try:
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            conn.request("GET", "/api/v1/telemetry", headers={"Host": f"127.0.0.1:{port}"})
            resp = conn.getresponse()
            data = json.loads(resp.read().decode("utf-8"))
            self.assertEqual(resp.status, 200)
            self.assertTrue(data["ok"])
            self.assertIn("memory", data["telemetry"])
            self.assertIn("services", data["telemetry"])
            conn.close()
        finally:
            srv.shutdown()
            srv.server_close()


if __name__ == "__main__":
    unittest.main()
