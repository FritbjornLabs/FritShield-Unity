#!/usr/bin/env bash
# install.sh — Non-root user co-installation for FritShield Unity HUD (strictly loopback 127.0.0.1:8797).
# Safe co-install: runs alongside existing sentinel-stack daemons and sentinel-console (:8787)
# with zero daemon downtime and strict Pull-Only boundary.
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROLE=""

while [[ $# -gt 0 ]]; do
    case "$1" in
        --role)
            ROLE="${2:-}"
            shift 2
            ;;
        --role=*)
            ROLE="${1#*=}"
            shift
            ;;
        *)
            shift
            ;;
    esac
done

# Auto-detect role from installed FritShield layers when not explicitly supplied
if [[ -z "${ROLE}" ]]; then
    if [[ -f /etc/fritshield-unity/role.conf ]]; then
        # shellcheck disable=SC1091
        . /etc/fritshield-unity/role.conf || true
        ROLE="${FRITSHIELD_UNITY_ROLE:-}"
    fi
fi
if [[ -z "${ROLE}" ]]; then
    if [[ -x /usr/local/bin/sentinel-healer || -f /etc/systemd/system/sentinel-healer.service ]]; then
        ROLE="host"
    elif [[ -f /etc/fritnet/client_tier.json || -f /etc/systemd/system/fritnet-client-ai.service ]]; then
        ROLE="node"
    else
        ROLE="host"
    fi
fi
if [[ "${ROLE}" != "host" && "${ROLE}" != "node" ]]; then
    echo "[ERROR] Invalid role '${ROLE}'. Expected 'host' or 'node'." >&2
    exit 1
fi

BIN_DIR="${HOME}/.local/bin"
SYSTEMD_USER_DIR="${HOME}/.config/systemd/user"
DESKTOP_DIR="${HOME}/.local/share/applications"
CONFIG_DIR="${HOME}/.config/fritshield-unity"

mkdir -p "${BIN_DIR}" "${SYSTEMD_USER_DIR}" "${DESKTOP_DIR}" "${CONFIG_DIR}"

cat > "${CONFIG_DIR}/role.conf" <<EOF
FRITSHIELD_UNITY_ROLE=${ROLE}
EOF
chmod 644 "${CONFIG_DIR}/role.conf"

# 1. Install CLI & desktop launcher (~/.local/bin/fritshield-unity-hud)
cat > "${BIN_DIR}/fritshield-unity-hud" <<EOF
#!/usr/bin/env bash
set -euo pipefail
ROLE="${ROLE}"
if [[ -f "${CONFIG_DIR}/role.conf" ]]; then
    # shellcheck disable=SC1091
    . "${CONFIG_DIR}/role.conf"
    ROLE="\${FRITSHIELD_UNITY_ROLE:-${ROLE}}"
fi
export PYTHONPATH="${REPO_DIR}\${PYTHONPATH:+:\${PYTHONPATH}}"
exec /usr/bin/python3 -m fritshield_unity.hud_server --role "\${ROLE}" --host 127.0.0.1 --port 8797 --live "\$@"
EOF
chmod 755 "${BIN_DIR}/fritshield-unity-hud"

# 2. Install browser quick-opener (~/.local/bin/fritshield-unity-ui)
cat > "${BIN_DIR}/fritshield-unity-ui" <<EOF
#!/usr/bin/env bash
set -euo pipefail
URL="http://127.0.0.1:8797/"
if ! curl -fsS --max-time 2 "\${URL}api/v1/health" >/dev/null 2>&1; then
    systemctl --user start fritshield-unity-hud.service >/dev/null 2>&1 || true
    sleep 1
fi
if command -v xdg-open >/dev/null 2>&1; then
    exec xdg-open "\${URL}"
fi
echo "FritShield Unity HUD: \${URL}"
EOF
chmod 755 "${BIN_DIR}/fritshield-unity-ui"

# 3. Install user systemd unit (strictly loopback 127.0.0.1:8797, live mode)
cat > "${SYSTEMD_USER_DIR}/fritshield-unity-hud.service" <<EOF
[Unit]
Description=FritShield Unity HUD (${ROLE^^} Edition — Loopback 127.0.0.1:8797)
After=network-online.target

[Service]
Type=simple
WorkingDirectory=${REPO_DIR}
Environment=PYTHONPATH=${REPO_DIR}
Environment=FRITSHIELD_UNITY_ROLE=${ROLE}
ExecStart=/usr/bin/python3 -m fritshield_unity.hud_server --role ${ROLE} --host 127.0.0.1 --port 8797 --live
Restart=on-failure
RestartSec=3

[Install]
WantedBy=default.target
EOF
chmod 644 "${SYSTEMD_USER_DIR}/fritshield-unity-hud.service"

# 4. Install desktop application entry (zero-CLI app launcher)
cat > "${DESKTOP_DIR}/fritshield-unity.desktop" <<EOF
[Desktop Entry]
Version=1.0
Type=Application
Name=FritShield Unity HUD (${ROLE^^})
GenericName=Zero-CLI Security Control Center
Comment=FritShield Unity Program-Aware CLI & Composable GenUI Control Center
Exec=${BIN_DIR}/fritshield-unity-ui
Icon=security-high
Terminal=false
Categories=System;Security;Monitor;
StartupNotify=true
EOF
chmod 644 "${DESKTOP_DIR}/fritshield-unity.desktop"

# 5. Enable & start user systemd service when a user session bus is reachable
if command -v systemctl >/dev/null 2>&1 && systemctl --user show-environment >/dev/null 2>&1; then
    systemctl --user daemon-reload || true
    systemctl --user enable fritshield-unity-hud.service || true
    systemctl --user restart fritshield-unity-hud.service || true
fi

if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database -q "${DESKTOP_DIR}" || true
fi

echo "[OK] FritShield Unity HUD (${ROLE^^} edition) co-installed for user '$(whoami)'."
echo "     Local URL:    http://127.0.0.1:8797/"
echo "     CLI launcher: ${BIN_DIR}/fritshield-unity-hud"
echo "     UI launcher:  ${BIN_DIR}/fritshield-unity-ui"
echo "     User unit:    systemctl --user status fritshield-unity-hud.service --no-pager"
