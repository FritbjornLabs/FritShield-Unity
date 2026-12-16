# Security Policy — FritShield Unity (Experimental)

Fritbjörn Labs / MindHive Systems takes the security of **FritShield Unity (Experimental)** seriously.

## Reporting a Vulnerability Privately

If you discover a security vulnerability in this repository (such as an allowlist bypass, path traversal, CSRF/Origin bypass, privilege-escalation flaw, or `.deb` packaging issue), please **do not** open a public issue or disclose exploit details publicly before giving us a chance to investigate and patch it.

Report vulnerabilities privately to:

- **Security Email:** `fritbjorn@fritbjornlabs.com` (include `[SECURITY][FritShield-Unity]` in the subject line)
- **Website:** [https://fritbjornlabs.com](https://fritbjornlabs.com)
- **Telegram:** [@fritbjorn_labs](https://t.me/fritbjorn_labs)

Please include:
1. Affected component (`skillset.py`, `ai_router.py`, `hud_server.py`, `deb_builder/`, etc.) and commit SHA;
2. Clear reproduction steps verified strictly on your own isolated local environment;
3. Impact summary and any suggested fix.

## Good-Faith Research Safe Harbor & Scope

We welcome good-faith security research conducted exclusively on **your own local installations, forks, or isolated test sandboxes**.

**Strictly Out of Scope:**
- Active scanning, brute-forcing, DoS/DDoS, or unauthorized testing against `fritbjornlabs.com` infrastructure, third-party AI APIs (Google AI Studio / Ollama registries), GitHub, or any host you do not own or hold explicit written permission to test.

## Third-Party Vulnerabilities

Vulnerabilities in upstream third-party projects or packages (Ubuntu/Debian, Ollama, Google Gemini APIs, ClamAV, `auditd`, `ufw`, `usbguard`, `polkit`) should be reported directly to their respective upstream maintainers. See [`LEGAL.md`](LEGAL.md) for our Third-Party Non-Affiliation & Disclaimer notice.
