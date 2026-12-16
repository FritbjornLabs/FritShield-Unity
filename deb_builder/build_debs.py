#!/usr/bin/env python3
"""
Dual Debian (.deb) Package Builder for FritShield Unity:
  - fritshield-unity-host_<ver>_amd64.deb
  - fritshield-unity-node_<ver>_amd64.deb

Builds real, double-clickable Ubuntu/Debian .deb archives into dist/ using `dpkg-deb`
without modifying anything on the live host filesystem. Enforces the Pull-Only End-User
Security Boundary before packaging.
"""

from __future__ import annotations

import argparse
import os
import shutil
import stat
import subprocess
import tempfile
from pathlib import Path
from typing import Dict, List

REPO_ROOT = Path(__file__).resolve().parent.parent
PKG_VERSION = "0.3.0"
ARCH = "amd64"

FORBIDDEN_PACKAGE_PATTERNS = (
    "publish-release",
    "sftp-mirror",
    "repo-push",
    ".env",
    "id_ed25519",
    "id_rsa",
    ".key",
)

ROLE_SPECS: Dict[str, Dict[str, str]] = {
    "host": {
        "package": "fritshield-unity-host",
        "conflicts": "fritshield-unity-node",
        "depends": (
            "python3 (>= 3.10), python3-cryptography, python3-pydantic, "
            "auditd, ufw, clamav, clamav-daemon, clamav-freshclam, "
            "openssh-server, usbguard, libnotify-bin, polkitd | policykit-1"
        ),
        "summary": "FritShield Unity (Experimental) Host Edition — Zero-CLI Security Hub & HUD",
        "description": (
            "FritShield Unity (Experimental) Host Edition wraps FritShield AI, KernelShield EDR,\n"
            " Hub-and-Spoke Host Hive (:8790), Local/BYOK AI skillset engine, and the\n"
            " zero-CLI FritShield Unity HUD into a single double-clickable Ubuntu/Debian package."
        ),
        "desktop_name": "FritShield Unity Host HUD (Experimental)",
        "desktop_comment": "Launch FritShield Unity (Experimental) Host zero-CLI security & fleet control center",
    },
    "node": {
        "package": "fritshield-unity-node",
        "conflicts": "fritshield-unity-host",
        "depends": (
            "python3 (>= 3.10), python3-cryptography, python3-pydantic, "
            "auditd, ufw, clamav, clamav-freshclam, libnotify-bin, polkitd | policykit-1"
        ),
        "summary": "FritShield Unity (Experimental) Node Edition — Zero-CLI Workstation Agent & HUD",
        "description": (
            "FritShield Unity (Experimental) Node Edition wraps the adaptive Tier 0-3 edge agent,\n"
            " lightweight auditd watch rules, Ed25519 Hub-and-Spoke C2 client, pull-only\n"
            " auto-updater, and zero-CLI Unity Node HUD into a lightweight Ubuntu/Debian package."
        ),
        "desktop_name": "FritShield Unity Node HUD (Experimental)",
        "desktop_comment": "Launch FritShield Unity (Experimental) Node zero-CLI workstation security HUD",
    },
}


def _write_text(path: Path, content: str, mode: int = 0o644) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    os.chmod(path, mode)


def _assert_clean_stage(stage_dir: Path) -> None:
    """Enforce Pull-Only End-User Security Boundary and no-secrets gate across every staged package file."""
    for p in stage_dir.rglob("*"):
        name_low = p.name.lower()
        for pat in FORBIDDEN_PACKAGE_PATTERNS:
            if name_low == pat or name_low.endswith(pat):
                raise RuntimeError(f"Security build gate blocked forbidden file in .deb: {p}")


def build_deb(role: str, out_dir: Path, version: str = PKG_VERSION) -> Path:
    if role not in ROLE_SPECS:
        raise ValueError(f"Unsupported role: {role}")
    spec = ROLE_SPECS[role]
    pkg_name = spec["package"]
    out_dir.mkdir(parents=True, exist_ok=True)
    deb_path = out_dir / f"{pkg_name}_{version}_{ARCH}.deb"

    with tempfile.TemporaryDirectory(prefix=f"unity-deb-{role}-") as td:
        root = Path(td) / f"{pkg_name}_{version}_{ARCH}"
        debian = root / "DEBIAN"
        lib_dir = root / "usr" / "lib" / "fritshield-unity"
        bin_dir = root / "usr" / "bin"
        apps_dir = root / "usr" / "share" / "applications"
        user_unit_dir = root / "usr" / "lib" / "systemd" / "user"
        etc_dir = root / "etc" / "fritshield-unity"

        # Copy Python package + static HUD assets
        src_pkg = REPO_ROOT / "fritshield_unity"
        shutil.copytree(
            src_pkg,
            lib_dir / "fritshield_unity",
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo"),
        )

        # Role config file (locks package to Host or Node)
        _write_text(etc_dir / "role.conf", f"FRITSHIELD_UNITY_ROLE={role}\n", 0o644)

        # Zero-CLI launcher binary (/usr/bin/fritshield-unity-hud)
        launcher = f"""#!/usr/bin/env bash
set -euo pipefail
ROLE="{role}"
if [ -f /etc/fritshield-unity/role.conf ]; then
    # shellcheck disable=SC1091
    . /etc/fritshield-unity/role.conf
    ROLE="${{FRITSHIELD_UNITY_ROLE:-{role}}}"
fi
export PYTHONPATH="/usr/lib/fritshield-unity:${{PYTHONPATH:-}}"
exec /usr/bin/python3 -m fritshield_unity.hud_server --role "$ROLE" --host 127.0.0.1 --port 8797 --live --open-browser "$@"
"""
        _write_text(bin_dir / "fritshield-unity-hud", launcher, 0o755)

        # Desktop entry (appears directly in Ubuntu App Grid — zero terminal required)
        desktop = f"""[Desktop Entry]
Type=Application
Name={spec['desktop_name']}
Comment={spec['desktop_comment']}
Exec=/usr/bin/fritshield-unity-hud
Icon=security-high
Terminal=false
Categories=System;Security;Monitor;
StartupNotify=true
"""
        _write_text(apps_dir / f"{pkg_name}.desktop", desktop, 0o644)

        # User systemd service for background loopback HUD
        unit = f"""[Unit]
Description={spec['desktop_name']} (Strictly Loopback 127.0.0.1)
After=network-online.target

[Service]
Type=simple
Environment=PYTHONPATH=/usr/lib/fritshield-unity
Environment=FRITSHIELD_UNITY_ROLE={role}
ExecStart=/usr/bin/python3 -m fritshield_unity.hud_server --role {role} --host 127.0.0.1 --port 8797 --live
Restart=on-failure
RestartSec=3

[Install]
WantedBy=default.target
"""
        _write_text(user_unit_dir / "fritshield-unity-hud.service", unit, 0o644)

        # DEBIAN/control
        control = f"""Package: {pkg_name}
Version: {version}
Section: admin
Priority: optional
Architecture: {ARCH}
Maintainer: Fritbjorn Labs <fritbjorn@fritbjornlabs.com>
Depends: {spec['depends']}
Conflicts: {spec['conflicts']}
Description: {spec['summary']}
 {spec['description']}
"""
        _write_text(debian / "control", control, 0o644)

        # DEBIAN/conffiles
        _write_text(debian / "conffiles", "/etc/fritshield-unity/role.conf\n", 0o644)

        # DEBIAN/postinst
        postinst = f"""#!/bin/sh
set -e
if [ "$1" = "configure" ]; then
    if ! getent group fritshield >/dev/null 2>&1; then
        groupadd --system fritshield || true
    fi
    if ! id -u fritshield >/dev/null 2>&1; then
        useradd --system --gid fritshield --no-create-home --home-dir /nonexistent --shell /usr/sbin/nologin fritshield || true
    fi
    mkdir -p /etc/fritshield /var/lib/fritshield /var/lib/fritshield/quarantine /run/fritshield
    chown root:fritshield /etc/fritshield
    chmod 750 /etc/fritshield
    chown -R fritshield:fritshield /var/lib/fritshield
    chmod 700 /var/lib/fritshield /var/lib/fritshield/quarantine
    chown fritshield:fritshield /run/fritshield
    chmod 755 /run/fritshield
    if command -v update-desktop-database >/dev/null 2>&1; then
        update-desktop-database -q /usr/share/applications || true
    fi
fi
exit 0
"""
        _write_text(debian / "postinst", postinst, 0o755)

        # DEBIAN/prerm
        prerm = """#!/bin/sh
set -e
exit 0
"""
        _write_text(debian / "prerm", prerm, 0o755)

        _assert_clean_stage(root)

        subprocess.run(
            ["dpkg-deb", "--build", "--root-owner-group", str(root), str(deb_path)],
            check=True,
            capture_output=True,
            text=True,
        )

    return deb_path


def build_all(out_dir: Path, version: str = PKG_VERSION) -> List[Path]:
    return [build_deb("host", out_dir, version), build_deb("node", out_dir, version)]


def main() -> int:
    parser = argparse.ArgumentParser(description="Build FritShield Unity dual Host + Node .deb packages")
    parser.add_argument("--out-dir", default=str(REPO_ROOT / "dist"))
    parser.add_argument("--version", default=PKG_VERSION)
    parser.add_argument("--role", choices=("all", "host", "node"), default="all")
    args = parser.parse_args()

    out = Path(args.out_dir)
    built = build_all(out, args.version) if args.role == "all" else [build_deb(args.role, out, args.version)]
    for p in built:
        print(f"[OK] Built {p} ({p.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
