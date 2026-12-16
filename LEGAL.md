# FritShield Unity (Experimental) — Legal Notice, Agreements, Privacy & Risk Disclosures

**Publisher:** Fritbjörn Labs / MindHive Systems (`https://fritbjornlabs.com`)  
**Project:** **FritShield Unity (Experimental)** — Isolated Sandbox & Dual-Package Zero-CLI Architecture  
**License:** Apache License, Version 2.0 (with mandatory `NOTICE` attribution)  
**Effective Date:** December 2026

> **IMPORTANT — BY DOWNLOADING, CLONING, BUILDING, INSTALLING, OR RUNNING THIS REPOSITORY OR ANY `.deb` PACKAGE BUILT FROM IT, YOU ACKNOWLEDGE AND AGREE TO THE LICENSE TERMS, EXPERIMENTAL SOFTWARE WARNINGS, PRIVACY DISCLOSURES, AND LIMITATIONS OF LIABILITY BELOW.**

---

## 1. Experimental Software Status & Non-Production Warning

**FritShield Unity (Experimental)** is an **early-stage, experimental sandbox repository** exploring a zero-CLI dual-package (`fritshield-unity-host` / `fritshield-unity-node`) HUD, governed AI skillset execution, and hub-and-spoke fleet orchestration.

- **Sandbox Default:** By default, the HUD runs strictly in `sandbox_mode=True` on `127.0.0.1` (dry-run simulation for mutating/privileged actions) so you can evaluate workflows safely without altering live host services, firewall rules, or networks.
- **No Production Guarantee:** Interfaces, skill schemas, `.deb` package structures, and GenUI blueprints may change without notice. Do **not** rely on experimental builds as your sole security control on critical production hosts or networks.

---

## 2. Open-Source License Agreement (Apache-2.0 + Mandatory `NOTICE`)

This repository is licensed under the **Apache License, Version 2.0** (see [`LICENSE`](LICENSE)).

- You may freely use, copy, modify, fork, self-host, and redistribute this software for personal or commercial purposes, subject to the conditions of the Apache License 2.0.
- **Mandatory Attribution (`NOTICE`):** Under Section 4(d) of the Apache License 2.0, any redistribution or derivative work must preserve the [`LICENSE`](LICENSE) file and the [`NOTICE`](NOTICE) attribution crediting **Fritbjörn Labs / MindHive Systems (`https://fritbjornlabs.com`)**.
- **Inbound = Outbound Contributions:** Under Section 5 of the Apache License 2.0, any contribution you intentionally submit for inclusion in this repository is licensed under the Apache License 2.0 without additional terms or conditions.
- **External System Utilities Boundary:** Optional system tools invoked or depended upon by packaged Linux distributions (such as `auditd`, `ufw`, `clamav`, `openssh-server`, `usbguard`, `ollama`, `systemd`, `polkit`) remain separate upstream works governed solely by their own licenses.

---

## 3. Third-Party Non-Affiliation & Trademark Disclaimer

Fritbjörn Labs and MindHive Systems are independent projects and are **not** affiliated with, endorsed by, sponsored by, or officially associated with **Google** (including **Gemini** and **Gemma**), **Ollama**, **Ubuntu**, **Canonical**, **Debian**, **ClamAV**, **GitHub**, or any other third-party entity, software project, model, or service.

All third-party trademarks, trade names, and logos belong to their respective owners and are used strictly in a descriptive, nominative sense to describe compatibility or optional user-configured integrations.

---

## 4. Privacy, Zero-Telemetry & Optional Cloud AI (BYOK) Disclosure

- **Zero Fritbjörn Labs Telemetry:** FritShield Unity contains **no** analytics, tracking beacons, or phone-home telemetry to Fritbjörn Labs.
- **Strictly Loopback HUD:** The Unity HUD server binds exclusively to loopback (`127.0.0.1`, `localhost`, or `::1`) and refuses non-loopback network binding.
- **Pull-Only End-User Security Boundary:** End-user packages and UI controls are strictly pull-only; no repository publishing, pushing, or maintainer release credentials are shipped or accepted.
- **Local AI (`local_ollama`) & Deterministic Mode:** Run 100% locally on your own hardware at `$0.00` inference cost with zero external network transmission.
- **Optional Cloud AI (`cloud_gemini` / `hybrid_auto` — BYOK):**
  - Cloud AI is **strictly opt-in**. If you choose to configure your own third-party API key (e.g., Google AI Studio / Gemini), the key is stored locally on your machine with mode `0600` (`cloud_gemini.key`) and is never sent to Fritbjörn Labs.
  - When Cloud AI mode is explicitly enabled by you, prompt text and skill catalog metadata are sent directly from your machine to your chosen third-party AI provider under **that provider's own terms of service, privacy policy, and billing rates**. You are solely responsible for any API charges, rate limits, and data-handling compliance with your chosen provider.

---

## 5. Governed Execution, AI Output & Operator Responsibility

- **No Autonomous Unapproved Mutations:** Although FritShield Unity enforces `shell=False` allowlisted command builders, strict parameter validation, and 1-click operator Approval Cards for mutating/privileged actions, AI models (local or cloud) can still misunderstand intent, misclassify anomalies, or propose suboptimal diagnostics.
- **Human Operator Accountability:** You are solely responsible for reviewing every Approval Card, command preview, and `pkexec` elevation prompt before authorizing execution on any machine or paired node.
- **High-Risk & Life-Safety Exclusion:** This software is **not** fault-tolerant and is **not** designed or licensed for use in life-support systems, medical devices, nuclear facilities, aviation/vehicle control, weapons systems, or any hazardous environment where software failure could lead to death, personal injury, or severe physical/environmental damage.

---

## 6. Lawful Use & Export Compliance

You agree to use FritShield Unity only on systems, networks, and paired nodes that you own or have explicit written authorization to administer, and in compliance with all applicable local, national, and international laws, privacy regulations, and export controls.

---

## 7. Disclaimer of Warranties & Limitation of Liability

### 7.1 "AS IS" Disclaimer of Warranties
TO THE MAXIMUM EXTENT PERMITTED BY APPLICABLE LAW, THIS SOFTWARE AND DOCUMENTATION ARE PROVIDED **"AS IS"** AND **"AS AVAILABLE"**, WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, EITHER EXPRESS OR IMPLIED, INCLUDING, WITHOUT LIMITATION, ANY IMPLIED WARRANTIES OF TITLE, NON-INFRINGEMENT, MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE, ACCURACY, OR SECURITY EFFECTIVENESS.

### 7.2 Limitation of Liability
TO THE MAXIMUM EXTENT PERMITTED BY APPLICABLE LAW, IN NO EVENT SHALL FRITBJÖRN LABS, MINDHIVE SYSTEMS, OR ITS CONTRIBUTORS BE LIABLE FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES (INCLUDING LOSS OF DATA, SYSTEM LOCKOUT, NETWORK DISRUPTION, API CHARGES, OR BUSINESS INTERRUPTION) ARISING IN ANY WAY OUT OF THE USE OF OR INABILITY TO USE THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE. NOTHING IN THIS NOTICE LIMITS LIABILITY THAT CANNOT BE EXCLUDED UNDER MANDATORY APPLICABLE LAW.

---

## 8. Contact & Security Reporting

- **General & Legal Contact:** `fritbjorn@fritbjornlabs.com`
- **Website:** `https://fritbjornlabs.com` (`license.html` / `privacy.html`)
- **Security Vulnerabilities:** See [`SECURITY.md`](SECURITY.md)
- **Community Channel:** `https://t.me/fritbjorn_labs`
