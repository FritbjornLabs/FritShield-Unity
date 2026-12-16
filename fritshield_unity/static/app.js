(() => {
  const token = document.querySelector('meta[name="unity-token"]')?.content || "";
  let currentState = null;

  function esc(val) {
    return String(val ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  async function apiGet(path) {
    const res = await fetch(path, { cache: "no-store" });
    return res.json();
  }

  async function apiMutate(method, path, body = {}) {
    const res = await fetch(path, {
      method,
      headers: {
        "Content-Type": "application/json",
        "X-Unity-Token": token,
      },
      body: method === "DELETE" ? undefined : JSON.stringify(body),
    });
    return res.json();
  }

  const apiPost = (path, body = {}) => apiMutate("POST", path, body);

  function renderChips(role) {
    const hostChips = [
      "/help",
      "/doctor",
      "/advice",
      "/fleet",
      "/scan /tmp",
      "/c2 attest *",
      "add usbguard and webshield to dashboard",
      "generate pairing key",
    ];
    const nodeChips = [
      "/help",
      "/doctor",
      "/auditd",
      "/fleet",
      "/scan /tmp",
      "pull latest updates",
      "add service matrix to dashboard",
    ];
    const container = document.getElementById("quick-chips");
    container.innerHTML = "";
    for (const label of role === "host" ? hostChips : nodeChips) {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "chip";
      btn.textContent = label;
      btn.addEventListener("click", () => {
        document.getElementById("ai-prompt").value = label;
        submitPrompt(label);
      });
      container.appendChild(btn);
    }
  }

  function renderTranscript(items) {
    const box = document.getElementById("stage-transcript");
    if (!items || !items.length) {
      box.innerHTML = '<div class="muted">Stage cleared. Enter a request or /help above.</div>';
      return;
    }
    box.innerHTML = items
      .map(
        (it) => `
      <div class="stage-entry ${it.ok === false ? "err" : ""}">
        <div class="stage-meta">
          <span><code>${esc(it.input)}</code></span>
          <span class="pill pill-cyan">${esc(it.provider)} &bull; ${esc(it.intent)}</span>
        </div>
        <div>${esc(it.reply)}</div>
        ${it.output ? `<pre>${esc(it.output)}</pre>` : ""}
      </div>`
      )
      .join("");
  }

  function renderApprovals(approvals) {
    const sec = document.getElementById("approvals-section");
    const list = document.getElementById("approvals-list");
    if (!approvals || approvals.length === 0) {
      sec.classList.add("hidden");
      list.innerHTML = "";
      return;
    }
    sec.classList.remove("hidden");
    list.innerHTML = approvals
      .map(
        (a) => `
      <div class="approval-card">
        <div style="display:flex;justify-content:space-between;align-items:center;gap:0.5rem;">
          <strong>${esc(a.title)}</strong>
          <span class="pill pill-gold">${esc(a.risk.toUpperCase())}${a.requires_root ? " &bull; PKEXEC" : ""}</span>
        </div>
        <div class="muted" style="margin-top:0.25rem;">Requested by ${esc(a.requested_by)} &mdash; ${esc(a.reason)}</div>
        <code>${esc(a.command_preview)}</code>
        <div class="btn-row">
          <button class="btn btn-emerald btn-sm" data-approve="${esc(a.approval_id)}" type="button">Approve &amp; Run</button>
          <button class="btn btn-danger btn-sm" data-reject="${esc(a.approval_id)}" type="button">Reject</button>
        </div>
      </div>`
      )
      .join("");

    list.querySelectorAll("[data-approve]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        await apiPost(`/api/v1/approvals/${btn.dataset.approve}/approve`);
        await refreshState();
      });
    });
    list.querySelectorAll("[data-reject]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        await apiPost(`/api/v1/approvals/${btn.dataset.reject}/reject`);
        await refreshState();
      });
    });
  }

  function renderPipeline(pipeline) {
    document.getElementById("pipeline-title").textContent = `Self-Ordering Deployment Pipeline (${pipeline.package_name})`;
    document.getElementById("pipeline-subtitle").textContent = `${pipeline.completed_stages}/${pipeline.total_stages} stages verified (${pipeline.percent}%)`;
    document.getElementById("pipeline-fill").style.width = `${pipeline.percent}%`;
    document.getElementById("pipeline-stages").innerHTML = pipeline.stages
      .map(
        (s) => `
      <div class="stage-card ${s.status === "completed" ? "completed" : ""}">
        <span class="pill ${s.status === "completed" ? "pill-emerald" : "pill-cyan"}">Stage ${s.stage} &bull; ${esc(s.status)}</span>
        <h4>${esc(s.title)}</h4>
        <div class="muted">${esc(s.detail || s.description)}</div>
      </div>`
      )
      .join("");
  }

  function renderWidgetContent(w, state) {
    const isHost = state.role === "host";
    const eng = state.ai_engine || {};
    const ckey = eng.cloud_key || {};

    if (w.type === "security_posture") {
      return `
        <div>
          <div class="node-row"><span>Posture</span><span class="pill pill-emerald">${esc(state.fleet.host_posture)}</span></div>
          <div class="node-row"><span>Package</span><code>${esc(state.package_name)}</code></div>
          <div class="node-row"><span>Topology</span><span>Hub-and-Spoke (Ed25519)</span></div>
          <div class="node-row"><span>Update Boundary</span><span class="pill pill-cyan">Pull-Only Enforced</span></div>
        </div>
        <div class="btn-row" style="margin-top:0.55rem;">
          <button class="btn btn-sm" data-quick-skill="${isHost ? "sentinel_status" : "system_health"}" type="button">Check Status</button>
          <button class="btn btn-ghost btn-sm" data-switch-preset="incident_response" type="button">Incident Layout</button>
        </div>
      `;
    }
    if (w.type === "system_gauges") {
      return `
        <div>
          <div class="node-row"><span>Active AI Engine</span><span class="pill pill-cyan">${esc(eng.provider)}</span></div>
          <div class="node-row"><span>Pending Approvals</span><strong>${state.approvals.length}</strong></div>
          <div class="node-row"><span>Audit Entries</span><strong>${state.audit_verify.entries}</strong></div>
          <div class="node-row"><span>Paired Nodes</span><strong>${state.fleet.node_count}</strong></div>
        </div>
        <div class="btn-row" style="margin-top:0.55rem;">
          <button class="btn btn-sm" data-quick-skill="disk_usage" type="button">Disk Usage</button>
          <button class="btn btn-sm" data-quick-skill="network_interfaces" type="button">LAN Ports</button>
        </div>
      `;
    }
    if (w.type === "policy_control_center") {
      return `
        <div>
          <div class="node-row"><span>Cloud AI Key (BYOK)</span><span class="pill ${ckey.configured ? "pill-emerald" : "pill-gold"}">${ckey.configured ? `SET (${esc(ckey.fingerprint)})` : "NOT SET"}</span></div>
          <div class="node-row"><span>Cloud Model</span><code>${esc(eng.cloud_model || "gemini-3.1-flash-lite")}</code></div>
          <div class="inline-form">
            <input id="inp-cloud-key" type="password" placeholder="Optional Gemini API key (0600 local)">
            <button class="btn btn-emerald btn-sm" id="btn-save-cloud-key" type="button">Save Key</button>
            ${ckey.configured ? '<button class="btn btn-danger btn-sm" id="btn-clear-cloud-key" type="button">Clear</button>' : ""}
          </div>
        </div>
        <div class="btn-row" style="margin-top:0.55rem;">
          <button class="btn btn-gold btn-sm" data-quick-skill="pause_monitoring" type="button">Pause (Game Mode)</button>
          <button class="btn btn-emerald btn-sm" data-quick-skill="resume_monitoring" type="button">Resume</button>
          ${isHost ? '<button class="btn btn-sm" data-quick-skill="test_alert" type="button">Test Alert</button>' : ""}
        </div>
      `;
    }
    if (w.type === "advice_queue") {
      if (!isHost) {
        return '<div class="muted">AI Advice Triage is Host-only. Nodes forward ambiguous anomalies to the Host Hub.</div>';
      }
      return `
        <div>
          <div class="node-row"><span>#0 EDR_KERNEL_MODULE_ACTIVITY</span><span class="pill pill-cyan">low &bull; 92%</span></div>
          <div class="muted" style="margin:0.35rem 0;">Routine desktop modprobe event awaiting review, Cloud escalation, or safe remediation.</div>
        </div>
        <div class="btn-row" style="margin-top:0.55rem;">
          <button class="btn btn-sm" data-quick-skill="sentinel_advice" type="button">Refresh Queue</button>
          <button class="btn btn-gold btn-sm" data-quick-skill="escalate_advice" data-params='{"index":0}' type="button">Escalate #0 &rarr; Cloud</button>
          <button class="btn btn-emerald btn-sm" data-quick-skill="apply_advice" data-params='{"index":0}' type="button">Apply #0</button>
        </div>
      `;
    }
    if (w.type === "c2_command_panel") {
      if (!isHost) {
        return '<div class="muted">Ed25519 C2 Console is Host-only and never exposed on Node packages.</div>';
      }
      const opts = ['<option value="*">ALL NODES (BROADCAST)</option>']
        .concat((state.fleet.nodes || []).map((n) => `<option value="${esc(n.node_id)}">${esc(n.node_id)}</option>`))
        .join("");
      return `
        <div>
          <div class="inline-form">
            <select id="sel-c2-node">${opts}</select>
          </div>
        </div>
        <div class="btn-row" style="margin-top:0.55rem;">
          <button class="btn btn-sm" id="btn-c2-attest" type="button">Attest</button>
          <button class="btn btn-gold btn-sm" id="btn-c2-elevated" type="button">ELEVATED</button>
          <button class="btn btn-danger btn-sm" id="btn-c2-contain" type="button">CONTAINMENT</button>
          <button class="btn btn-emerald btn-sm" id="btn-c2-normal" type="button">Restore NORMAL</button>
          <button class="btn btn-sm" id="btn-c2-purge" type="button">Purge AI Context</button>
        </div>
      `;
    }
    if (w.type === "doctor_workbench") {
      return `
        <div>
          <div class="node-row"><span>IPv4/DNS + UFW + Auditd</span><span class="pill pill-emerald">VERIFIED</span></div>
          <div class="node-row"><span>Ed25519 Pinning + Pull-Only Gate</span><span class="pill pill-emerald">VERIFIED</span></div>
        </div>
        <div class="btn-row" style="margin-top:0.55rem;">
          <button class="btn btn-sm" data-quick-skill="doctor_check" type="button">Run Doctor Check</button>
          ${isHost ? '<button class="btn btn-emerald btn-sm" data-quick-skill="post_install_doctor_fix" type="button">Auto-Fix All (1 pkexec)</button>' : ""}
        </div>
      `;
    }
    if (w.type === "usbguard_matrix") {
      return `
        <div>
          <div class="node-row"><span>Lockout-Safe Keyboard/Mouse Policy</span><span class="pill pill-emerald">PROTECTED</span></div>
          <div class="muted" style="margin-top:0.35rem;">Inspect attached USB hardware or allow/block devices without terminal commands.</div>
        </div>
        <div class="btn-row" style="margin-top:0.55rem;">
          <button class="btn btn-sm" data-quick-skill="usb_devices" type="button">List USB Devices</button>
          ${isHost ? '<button class="btn btn-emerald btn-sm" data-quick-skill="usbguard_allow_device" data-params=\'{"device_id":1}\' type="button">Allow #1</button>' : ""}
          ${isHost ? '<button class="btn btn-danger btn-sm" data-quick-skill="usbguard_block_device" data-params=\'{"device_id":1}\' type="button">Block #1</button>' : ""}
        </div>
      `;
    }
    if (w.type === "vault_fim_explorer") {
      return `
        <div>
          <div class="node-row"><span>Golden-Master Vault</span><span class="pill pill-emerald">15 Files Sealed</span></div>
          <div class="node-row"><span>SHA-256 Audit Ledger</span><span class="pill pill-cyan">${state.audit_verify.valid ? "INTACT" : "CHECK"} (${state.audit_verify.entries})</span></div>
        </div>
        <div class="btn-row" style="margin-top:0.55rem;">
          ${isHost ? '<button class="btn btn-sm" data-quick-skill="verify_ledger" type="button">Verify Ledger</button>' : '<button class="btn btn-sm" data-quick-skill="auditd_status" type="button">Check Auditd</button>'}
        </div>
      `;
    }
    if (w.type === "quarantine_manager") {
      return `
        <div>
          <div class="inline-form">
            <select id="sel-clam-path">
              <option value="/tmp">/tmp (allowlisted)</option>
              <option value="/var/tmp">/var/tmp (allowlisted)</option>
              <option value="/home">/home (allowlisted)</option>
            </select>
            <button class="btn btn-emerald btn-sm" id="btn-clam-scan" type="button">Request Scan</button>
          </div>
        </div>
      `;
    }
    if (w.type === "webshield_panel") {
      if (!isHost) {
        return '<div class="muted">WebShield SFTP Monitor is a Host-only capability.</div>';
      }
      return `
        <div>
          <div class="node-row"><span>/var/www/site-primary</span><span class="pill pill-emerald">20 CLEAN</span></div>
          <div class="node-row"><span>/var/www/site-support</span><span class="pill pill-emerald">20 CLEAN</span></div>
        </div>
        <div class="btn-row" style="margin-top:0.55rem;">
          <button class="btn btn-sm" data-quick-skill="webshield_scan" type="button">Scan Webroots</button>
          <button class="btn btn-gold btn-sm" data-quick-skill="webshield_baseline" type="button">Accept Baseline</button>
        </div>
      `;
    }
    if (w.type === "knowledge_trainer_studio") {
      if (!isHost) {
        return '<div class="muted">Knowledgebank training &amp; 24-drill harness run on the Host.</div>';
      }
      return `
        <div>
          <div class="node-row"><span>Knowledgebank v2.1</span><span class="pill pill-emerald">24/24 Drills</span></div>
          <div class="node-row"><span>Fleet Agreement Rate</span><span class="pill pill-cyan">96%</span></div>
        </div>
        <div class="btn-row" style="margin-top:0.55rem;">
          <button class="btn btn-sm" data-quick-skill="inspect_knowledge_gaps" type="button">Inspect Gaps</button>
          <button class="btn btn-emerald btn-sm" data-quick-skill="run_gemma_drills" type="button">Run 24 Drills</button>
          <button class="btn btn-gold btn-sm" data-quick-skill="rebuild_gemma_models" type="button">Rebuild Gemma</button>
        </div>
      `;
    }
    if (w.type === "updater_card") {
      const u = state.updater || {};
      return `
        <div>
          <div class="node-row"><span>Auto-Update (15m)</span><span class="pill pill-emerald">${u.auto_update ? "ACTIVE" : "PAUSED"}</span></div>
          <div class="node-row"><span>Boundary</span><span>Pull-Only (End-User Safe)</span></div>
        </div>
        <div class="btn-row" style="margin-top:0.55rem;">
          <button class="btn btn-sm" data-quick-skill="updater_status" type="button">Status</button>
          <button class="btn btn-emerald btn-sm" data-quick-skill="pull_suite_updates" type="button">Pull Updates</button>
        </div>
      `;
    }
    if (w.type === "fleet_map") {
      const nodes = state.fleet.nodes || [];
      const rows = nodes
        .map(
          (n) => `
          <div class="node-row">
            <div><strong>${esc(n.node_id)}</strong><div class="muted">Tier ${esc(n.hardware_tier)} &bull; ${esc(n.ai_mode)}</div></div>
            <span class="pill pill-emerald">${esc(n.posture)} &bull; ${esc(n.attestation_score)}</span>
          </div>`
        )
        .join("");
      const pairControl = isHost
        ? `<div class="inline-form"><button class="btn btn-emerald btn-sm" data-quick-skill="generate_pair_code" type="button">Generate Pairing Key</button><button class="btn btn-sm" data-quick-skill="dispatch_node_command" data-params='{"node_id":"*","cmd":"suite_update"}' type="button">Push Update to Nodes</button></div>`
        : `<div class="inline-form"><input id="node-pair-input" placeholder="FRIT-XXXX-XXXX-XXXX"><button class="btn btn-emerald btn-sm" id="btn-node-pair" type="button">Pair With Host</button></div>`;
      return `<div>${rows || '<div class="muted">No nodes paired yet.</div>'}</div>${pairControl}`;
    }
    if (w.type === "service_matrix") {
      const units = isHost
        ? ["sentinel-healer", "fritnet-host-hive", "auditd", "clamav-daemon", "fritshield-updater"]
        : ["fritnet-client-ai", "auditd", "clamav-freshclam", "fritshield-updater"];
      return `<div>${units.map((u) => `<div class="node-row"><code>${esc(u)}.service</code><span class="pill pill-emerald">managed</span></div>`).join("")}</div>`;
    }
    if (w.type === "skill_audit_log") {
      const items = (state.audit_recent || []).slice(0, 6);
      return `<div>${items.map((e) => `<div class="audit-row"><span>#${esc(e.seq)} <strong>${esc(e.event_type)}</strong></span><code class="muted">${esc(String(e.entry_hash || "").slice(0, 12))}</code></div>`).join("") || '<div class="muted">No audit events yet.</div>'}</div>`;
    }
    return '<div class="muted">Live widget ready.</div>';
  }

  function renderGenUI(state) {
    const bp = state.blueprint;
    document.getElementById("genui-title").textContent = bp.name;
    document.getElementById("genui-desc").textContent = bp.description;
    const grid = document.getElementById("genui-grid");
    grid.innerHTML = bp.widgets
      .map(
        (w) => `
      <div class="widget" style="grid-column: span ${Number(w.col_span || 6)};">
        <h3><span>${esc(w.title)}</span><span class="muted">${esc(w.type)}</span></h3>
        ${renderWidgetContent(w, state)}
      </div>`
      )
      .join("");

    grid.querySelectorAll("[data-quick-skill]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const params = btn.dataset.params ? JSON.parse(btn.dataset.params) : {};
        runSkill(btn.dataset.quickSkill, params);
      });
    });
    grid.querySelectorAll("[data-switch-preset]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        await apiPost("/api/v1/genui/preset", { preset: btn.dataset.switchPreset });
        await refreshState();
      });
    });

    document.getElementById("btn-save-cloud-key")?.addEventListener("click", async () => {
      const key = document.getElementById("inp-cloud-key")?.value || "";
      const res = await apiPost("/api/v1/ai/cloud-key", { api_key: key });
      if (!res.ok) window.alert(res.error || "Could not save key");
      await refreshState();
    });
    document.getElementById("btn-clear-cloud-key")?.addEventListener("click", async () => {
      await apiMutate("DELETE", "/api/v1/ai/cloud-key");
      await refreshState();
    });
    document.getElementById("btn-clam-scan")?.addEventListener("click", () => {
      const p = document.getElementById("sel-clam-path")?.value || "/tmp";
      runSkill("clam_scan_path", { path: p });
    });
    document.getElementById("btn-node-pair")?.addEventListener("click", () => {
      const code = document.getElementById("node-pair-input")?.value || "";
      runSkill("pair_with_host", { pair_code: code });
    });

    const getC2Node = () => document.getElementById("sel-c2-node")?.value || "*";
    document.getElementById("btn-c2-attest")?.addEventListener("click", () => runSkill("c2_attest_node", { node_id: getC2Node() }));
    document.getElementById("btn-c2-elevated")?.addEventListener("click", () => runSkill("c2_set_posture", { node_id: getC2Node(), posture: "ELEVATED" }));
    document.getElementById("btn-c2-contain")?.addEventListener("click", () => runSkill("c2_set_posture", { node_id: getC2Node(), posture: "CONTAINMENT" }));
    document.getElementById("btn-c2-normal")?.addEventListener("click", () => runSkill("c2_set_posture", { node_id: getC2Node(), posture: "NORMAL" }));
    document.getElementById("btn-c2-purge")?.addEventListener("click", () => runSkill("c2_purge_context", { node_id: getC2Node() }));
  }

  function renderSkills(skills) {
    document.getElementById("skill-count").textContent = String(skills.length);
    const grid = document.getElementById("skills-grid");
    grid.innerHTML = skills
      .map(
        (s) => `
      <div class="skill-card">
        <div>
          <div style="display:flex;justify-content:space-between;align-items:center;gap:0.4rem;margin-bottom:0.35rem;">
            <span class="pill ${s.risk === "read_only" ? "pill-cyan" : "pill-gold"}">${s.risk === "read_only" ? "AUTO READ-ONLY" : "1-CLICK APPROVAL"}</span>
            <span class="muted">${esc(s.category)}</span>
          </div>
          <h4>${esc(s.title)}</h4>
          <p>${esc(s.description)}</p>
        </div>
        <button class="btn btn-sm" data-run-skill="${esc(s.id)}" type="button">${s.risk === "read_only" ? "Run on Stage" : "Request Approval"}</button>
      </div>`
      )
      .join("");

    grid.querySelectorAll("[data-run-skill]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const sid = btn.dataset.runSkill;
        const defaults = {};
        if (sid === "clam_scan_path") defaults.path = "/tmp";
        if (sid === "restart_sentinel_service") defaults.service = currentState.role === "host" ? "auditd.service" : "fritnet-client-ai.service";
        if (sid === "dispatch_node_command") { defaults.node_id = "*"; defaults.cmd = "endpoint_check"; }
        if (sid === "c2_set_posture") { defaults.node_id = "*"; defaults.posture = "ELEVATED"; }
        if (sid === "c2_attest_node" || sid === "c2_purge_context") defaults.node_id = "*";
        if (sid === "c2_rotate_keys" || sid === "node_query_status") {
          const first = (currentState.fleet.nodes || [])[0];
          defaults.node_id = first ? first.node_id : "laptop-tier0-sandbox";
        }
        if (sid === "escalate_advice" || sid === "apply_advice") defaults.index = 0;
        if (sid === "usbguard_allow_device" || sid === "usbguard_block_device") defaults.device_id = 1;
        if (sid === "pair_with_host") {
          const code = window.prompt("Enter Host pairing key (FRIT-XXXX-XXXX-XXXX):", "");
          if (!code) return;
          defaults.pair_code = code;
        }
        runSkill(sid, defaults);
      });
    });
  }

  async function runSkill(skillId, params = {}) {
    await apiPost("/api/v1/skills/run", { skill_id: skillId, params });
    await refreshState();
  }

  async function submitPrompt(promptText) {
    const provider = document.getElementById("sel-ai-provider").value;
    await apiPost("/api/v1/ai/ask", { prompt: promptText, provider });
    await refreshState();
  }

  async function refreshState() {
    currentState = await apiGet("/api/v1/state");
    const rolePill = document.getElementById("role-pill");
    rolePill.textContent = currentState.role === "host" ? "HOST EDITION" : "NODE EDITION";
    rolePill.className = `pill ${currentState.role === "host" ? "pill-emerald" : "pill-cyan"}`;
    document.getElementById("btn-role-host").classList.toggle("active", currentState.role === "host");
    document.getElementById("btn-role-node").classList.toggle("active", currentState.role === "node");
    document.getElementById("sel-ai-provider").value = currentState.ai_engine?.provider || "deterministic";
    document.getElementById("ledger-pill").textContent = `Ledger: ${currentState.audit_verify.valid ? "INTACT" : "TAMPERED"} (${currentState.audit_verify.entries})`;
    renderChips(currentState.role);
    renderTranscript(currentState.stage_transcript);
    renderApprovals(currentState.approvals);
    renderGenUI(currentState);
    renderPipeline(currentState.pipeline);
    renderSkills(currentState.skills);
  }

  document.getElementById("ai-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const input = document.getElementById("ai-prompt");
    const val = input.value.trim();
    if (!val) return;
    await submitPrompt(val);
    input.value = "";
  });

  document.getElementById("sel-ai-provider").addEventListener("change", async (e) => {
    await apiPost("/api/v1/ai/engine", { provider: e.target.value });
    await refreshState();
  });
  document.getElementById("btn-clear-stage").addEventListener("click", async () => {
    await apiPost("/api/v1/stage/clear");
    await refreshState();
  });
  document.getElementById("btn-role-host").addEventListener("click", async () => {
    await apiPost("/api/v1/sandbox/role", { role: "host" });
    await refreshState();
  });
  document.getElementById("btn-role-node").addEventListener("click", async () => {
    await apiPost("/api/v1/sandbox/role", { role: "node" });
    await refreshState();
  });
  document.getElementById("btn-stage-next").addEventListener("click", async () => {
    await apiPost("/api/v1/pipeline/next");
    await refreshState();
  });
  document.getElementById("btn-stage-reset").addEventListener("click", async () => {
    await apiPost("/api/v1/pipeline/reset");
    await refreshState();
  });
  document.querySelectorAll(".preset-btn").forEach((btn) => {
    btn.addEventListener("click", async () => {
      await apiPost("/api/v1/genui/preset", { preset: btn.dataset.preset });
      await refreshState();
    });
  });

  refreshState();
})();
