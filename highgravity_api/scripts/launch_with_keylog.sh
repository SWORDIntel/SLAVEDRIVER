#!/usr/bin/env bash
# HIGHGRAVITY — Launch Antigravity with SSLKEYLOGFILE for TLS decryption
# Chromium/BoringSSL natively dumps TLS pre-master secrets when SSLKEYLOGFILE is set.
# Feed the resulting file to Wireshark/tshark for full HTTP/2 + gRPC decryption.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
KEYLOG_DIR="${SCRIPT_DIR}/findings"
KEYLOG_FILE="${KEYLOG_DIR}/sslkeys_$(date +%Y%m%d_%H%M%S).log"
ANTIGRAVITY_BIN="/usr/share/antigravity/antigravity"

mkdir -p "${KEYLOG_DIR}"

# Check if Antigravity is already running
if pgrep -f "${ANTIGRAVITY_BIN}" >/dev/null 2>&1; then
    echo "[!] Antigravity is already running."
    echo "    To use SSLKEYLOGFILE, you must restart it with this script."
    echo ""
    echo "    Option 1: Kill existing and relaunch"
    echo "      pkill -f antigravity && sleep 2 && $0"
    echo ""
    echo "    Option 2: Attach to existing process (Electron only)"
    echo "      For the running Electron process, SSLKEYLOGFILE must be set BEFORE launch."
    echo "      Use frida_go_tls_hook.js for live process hooking instead."
    echo ""
    read -rp "Kill existing Antigravity and relaunch? [y/N] " answer
    if [[ "${answer}" =~ ^[Yy] ]]; then
        echo "[*] Killing Antigravity..."
        pkill -f "${ANTIGRAVITY_BIN}" || true
        sleep 2
    else
        echo "[*] Aborted. Use attach_frida.py for live process hooking."
        exit 0
    fi
fi

echo "[*] HIGHGRAVITY — Electron TLS Key Logger"
echo "[*] Key log file: ${KEYLOG_FILE}"
echo "[*] Use with tshark:"
echo "    tshark -i lo -o tls.keylog_file:${KEYLOG_FILE} -Y 'http2'"
echo ""

# Create symlink for latest keylog
ln -sf "${KEYLOG_FILE}" "${KEYLOG_DIR}/sslkeys_latest.log"

# Launch Antigravity with SSLKEYLOGFILE
export SSLKEYLOGFILE="${KEYLOG_FILE}"

# Also set for Node.js layer (Electron's renderer)
export NODE_TLS_REJECT_UNAUTHORIZED=0

echo "[*] Launching Antigravity with SSLKEYLOGFILE..."
exec "${ANTIGRAVITY_BIN}" "$@" &

AG_PID=$!
echo "[*] Antigravity PID: ${AG_PID}"
echo "[*] Monitoring key log file..."

# Wait for keys to start appearing
for i in $(seq 1 30); do
    if [[ -s "${KEYLOG_FILE}" ]]; then
        KEY_COUNT=$(wc -l < "${KEYLOG_FILE}")
        echo "[+] TLS keys captured: ${KEY_COUNT} entries"
        echo "[+] Decryption active. Run net_capture.sh in another terminal."
        break
    fi
    sleep 1
done

if [[ ! -s "${KEYLOG_FILE}" ]]; then
    echo "[!] No TLS keys captured after 30s. SSLKEYLOGFILE may not be supported."
    echo "    Falling back to Frida-based interception."
fi

echo "[*] Antigravity running. Key log: ${KEYLOG_FILE}"
echo "[*] Press Ctrl+C to stop monitoring (Antigravity will continue running)."

# Tail the key log
tail -f "${KEYLOG_FILE}" 2>/dev/null
