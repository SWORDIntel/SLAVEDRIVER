#!/usr/bin/env bash
# HIGHGRAVITY — Localhost mitmproxy setup for extension ↔ language server traffic.
#
# The Antigravity extension communicates with the Go language server over
# localhost HTTPS (self-signed cert.pem). This script sets up mitmproxy
# as a transparent proxy to intercept that traffic.
#
# Usage:
#   ./intercept_localhost.sh              # Interactive mode
#   ./intercept_localhost.sh --dump       # Dump mode (mitmdump)
#   ./intercept_localhost.sh --stop       # Stop and clean up

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
FINDINGS_DIR="${SCRIPT_DIR}/findings"
MITM_PORT=8888
MITM_WEB_PORT=8889
TIMESTAMP="$(date +%Y%m%d_%H%M%S)"
DUMP_FILE="${FINDINGS_DIR}/mitm_dump_${TIMESTAMP}.flow"
LOG_FILE="${FINDINGS_DIR}/mitm_log_${TIMESTAMP}.txt"

# Antigravity language server ports (discovered via recon)
LANG_PORTS=(40561 39573 36213 33615)

mkdir -p "${FINDINGS_DIR}"

stop_mitm() {
    echo "[*] Stopping mitmproxy..."
    pkill -f "mitmdump.*${MITM_PORT}" 2>/dev/null || true
    pkill -f "mitmproxy.*${MITM_PORT}" 2>/dev/null || true

    # Remove iptables rules
    echo "[*] Removing iptables redirect rules..."
    for port in "${LANG_PORTS[@]}"; do
        sudo iptables -t nat -D OUTPUT -p tcp --dport "${port}" \
            -m owner ! --uid-owner "$(id -u)" \
            -j REDIRECT --to-port "${MITM_PORT}" 2>/dev/null || true
    done

    echo "[+] Cleanup complete."
}

setup_iptables() {
    echo "[*] Setting up iptables transparent proxy rules..."
    for port in "${LANG_PORTS[@]}"; do
        # Redirect traffic to language server ports through mitmproxy
        # Exclude mitmproxy's own traffic (by UID) to avoid loops
        sudo iptables -t nat -A OUTPUT -p tcp --dport "${port}" \
            -m owner ! --uid-owner "$(id -u)" \
            -j REDIRECT --to-port "${MITM_PORT}" 2>/dev/null || {
            echo "[!] Failed to set iptables rule for port ${port}"
            echo "    Try: sudo iptables -t nat -L OUTPUT -n"
        }
    done
    echo "[+] iptables rules set for ports: ${LANG_PORTS[*]}"
}

show_status() {
    echo "=== HIGHGRAVITY Localhost Intercept Status ==="
    echo ""

    # Check mitmproxy
    if pgrep -f "mitm.*${MITM_PORT}" >/dev/null 2>&1; then
        echo "[+] mitmproxy: RUNNING on port ${MITM_PORT}"
    else
        echo "[-] mitmproxy: NOT RUNNING"
    fi

    # Check iptables rules
    echo ""
    echo "[*] iptables NAT rules:"
    sudo iptables -t nat -L OUTPUT -n 2>/dev/null | grep -E "REDIRECT|${MITM_PORT}" || echo "    (none)"

    # Check language server
    echo ""
    echo "[*] Language server ports:"
    for port in "${LANG_PORTS[@]}"; do
        if ss -tlnp 2>/dev/null | grep -q ":${port}"; then
            echo "    [+] Port ${port}: LISTENING"
        else
            echo "    [-] Port ${port}: not found"
        fi
    done
    echo ""
}

start_dump_mode() {
    echo "[*] HIGHGRAVITY — Localhost MITM (dump mode)"
    echo "[*] Dump file: ${DUMP_FILE}"
    echo "[*] Log file: ${LOG_FILE}"
    echo "[*] Proxy port: ${MITM_PORT}"
    echo ""

    # Custom mitmdump script to extract OAuth tokens and rate limit info
    cat > "${FINDINGS_DIR}/mitm_addon_${TIMESTAMP}.py" << 'PYEOF'
"""HIGHGRAVITY mitmproxy addon — Extract OAuth tokens and rate limit data."""
import json
import time
from mitmproxy import http, ctx

class HighGravityAddon:
    def __init__(self):
        self.request_count = 0
        self.token_changes = []
        self.rate_limit_events = []
        self.last_token_hash = None
        self.start_time = time.time()

    def request(self, flow: http.HTTPFlow):
        self.request_count += 1
        # Extract OAuth token from Authorization header
        auth = flow.request.headers.get("authorization", "")
        if auth.startswith("Bearer "):
            token = auth[7:]
            token_hash = hash(token)
            if token_hash != self.last_token_hash:
                self.token_changes.append({
                    "time": time.time() - self.start_time,
                    "prefix": token[:20],
                    "length": len(token),
                })
                self.last_token_hash = token_hash
                ctx.log.warn(f"[OAUTH] Token changed: {token[:20]}...{token[-8:]} ({len(token)} chars)")

        # Log gRPC method
        path = flow.request.path
        if "/google.internal" in path or "/exa." in path or "/CloudCode" in path:
            ctx.log.info(f"[gRPC] {flow.request.method} {path}")

    def response(self, flow: http.HTTPFlow):
        status = flow.response.status_code

        # Detect rate limiting
        if status == 429:
            retry_after = flow.response.headers.get("retry-after", "unknown")
            self.rate_limit_events.append({
                "time": time.time() - self.start_time,
                "path": flow.request.path,
                "retry_after": retry_after,
                "headers": dict(flow.response.headers),
            })
            ctx.log.warn(f"[RATE-LIMIT] 429 on {flow.request.path}, Retry-After: {retry_after}")

        # Check for rate limit headers
        for hdr in ["x-ratelimit-remaining", "x-ratelimit-limit", "x-ratelimit-reset",
                     "ratelimit-remaining", "ratelimit-limit", "ratelimit-reset"]:
            val = flow.response.headers.get(hdr)
            if val:
                ctx.log.info(f"[RATE-HDR] {hdr}: {val}")

        # Check for gRPC RESOURCE_EXHAUSTED
        grpc_status = flow.response.headers.get("grpc-status")
        if grpc_status == "8":  # RESOURCE_EXHAUSTED
            ctx.log.warn(f"[gRPC] RESOURCE_EXHAUSTED on {flow.request.path}")
            self.rate_limit_events.append({
                "time": time.time() - self.start_time,
                "path": flow.request.path,
                "grpc_status": 8,
            })

    def done(self):
        elapsed = time.time() - self.start_time
        ctx.log.info(f"[SUMMARY] {self.request_count} requests in {elapsed:.1f}s")
        ctx.log.info(f"[SUMMARY] {len(self.token_changes)} token changes")
        ctx.log.info(f"[SUMMARY] {len(self.rate_limit_events)} rate limit events")

addons = [HighGravityAddon()]
PYEOF

    echo "[*] Starting mitmdump in transparent mode..."
    echo "[*] Addon: ${FINDINGS_DIR}/mitm_addon_${TIMESTAMP}.py"

    # Start mitmdump with:
    # - Transparent proxy mode
    # - SSL insecure (accept self-signed certs)
    # - Custom addon for token/rate-limit extraction
    # - Flow dump for later replay/analysis
    mitmdump \
        --mode transparent \
        --listen-port "${MITM_PORT}" \
        --ssl-insecure \
        --set flow_detail=2 \
        -s "${FINDINGS_DIR}/mitm_addon_${TIMESTAMP}.py" \
        -w "${DUMP_FILE}" \
        2>&1 | tee "${LOG_FILE}"
}

start_interactive() {
    echo "[*] HIGHGRAVITY — Localhost MITM (interactive mode)"
    echo "[*] Web interface: http://127.0.0.1:${MITM_WEB_PORT}"
    echo ""

    mitmproxy \
        --mode transparent \
        --listen-port "${MITM_PORT}" \
        --ssl-insecure \
        --set flow_detail=2
}

# --- Main ---

case "${1:-}" in
    --stop)
        stop_mitm
        ;;
    --status)
        show_status
        ;;
    --dump)
        show_status
        echo ""
        setup_iptables
        start_dump_mode
        ;;
    --help|-h)
        echo "Usage: $0 [--dump|--stop|--status|--help]"
        echo ""
        echo "  (default)  Interactive mitmproxy mode"
        echo "  --dump     Headless mitmdump mode with logging"
        echo "  --stop     Stop mitmproxy and remove iptables rules"
        echo "  --status   Show current intercept status"
        ;;
    *)
        show_status
        echo ""
        setup_iptables
        start_interactive
        ;;
esac
