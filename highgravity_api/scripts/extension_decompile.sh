#!/usr/bin/env bash
# HIGHGRAVITY — Extension JS extraction and analysis.
# Beautifies extension.js and searches for rate limit, auth, and quota logic.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
FINDINGS_DIR="${SCRIPT_DIR}/findings"
EXT_JS="/usr/share/antigravity/resources/app/extensions/antigravity/dist/extension.js"
OUT_DIR="${FINDINGS_DIR}/extension_analysis"
DECOMPILED="${OUT_DIR}/extension.decompiled.js"

mkdir -p "${OUT_DIR}"

check_tools() {
    local missing=()
    for tool in node npm; do
        command -v "${tool}" >/dev/null 2>&1 || missing+=("${tool}")
    done
    if [[ ${#missing[@]} -gt 0 ]]; then
        echo "[!] Missing: ${missing[*]}"
        echo "    Install: sudo apt install -y nodejs npm"
        return 1
    fi
    # Check for js-beautify
    if ! command -v js-beautify >/dev/null 2>&1; then
        echo "[*] Installing js-beautify..."
        npm install -g js-beautify 2>/dev/null || {
            echo "[!] Cannot install js-beautify globally. Trying local..."
            npm install js-beautify 2>/dev/null || {
                echo "[!] js-beautify unavailable. Using basic formatting."
                return 2
            }
        }
    fi
    return 0
}

decompile() {
    echo "[*] Source: ${EXT_JS} ($(wc -c < "${EXT_JS}") bytes)"
    echo "[*] Output: ${DECOMPILED}"

    if check_tools; then
        echo "[*] Beautifying with js-beautify..."
        js-beautify --indent-size 2 --max-preserve-newlines 2 \
            "${EXT_JS}" > "${DECOMPILED}" 2>/dev/null || \
        node -e "
const fs = require('fs');
const code = fs.readFileSync('${EXT_JS}', 'utf8');
// Basic formatting: add newlines after ; { }
const fmt = code
    .replace(/;(?!\n)/g, ';\n')
    .replace(/\{(?!\n)/g, '{\n')
    .replace(/\}(?!\n)/g, '}\n');
fs.writeFileSync('${DECOMPILED}', fmt);
console.log('Basic formatting done.');
"
    else
        echo "[*] Falling back to basic line splitting..."
        node -e "
const fs = require('fs');
const code = fs.readFileSync('${EXT_JS}', 'utf8');
const fmt = code.replace(/;(?!\n)/g, ';\n').replace(/\{/g, '{\n').replace(/\}/g, '\n}');
fs.writeFileSync('${DECOMPILED}', fmt);
" 2>/dev/null || {
            # Pure bash fallback
            sed 's/;/;\n/g; s/{/{\n/g; s/}/\n}/g' "${EXT_JS}" > "${DECOMPILED}"
        }
    fi

    echo "[+] Decompiled: $(wc -l < "${DECOMPILED}") lines"
}

search_patterns() {
    local src="${1:-${DECOMPILED}}"
    [[ -f "${src}" ]] || src="${EXT_JS}"

    echo ""
    echo "=== Rate Limit / Retry Logic ==="
    grep -oP '.{0,80}(rateLimit|rate_limit|RateLimit|RESOURCE_EXHAUSTED|429|retryAfter|Retry-After|backoff|throttl).{0,80}' \
        "${src}" 2>/dev/null | sort -u | head -30

    echo ""
    echo "=== OAuth / Token Handling ==="
    grep -oP '.{0,80}(refreshToken|accessToken|getAccessToken|Bearer|OAuthTokenInfo|tokenRefresh|ya29).{0,80}' \
        "${src}" 2>/dev/null | sort -u | head -20

    echo ""
    echo "=== Quota / Model Config ==="
    grep -oP '.{0,80}(QuotaInfo|quotaExceeded|ModelConfig|modelConfig|tierInfo|g1-pro|g1-ultra|TeamsTier).{0,80}' \
        "${src}" 2>/dev/null | sort -u | head -20

    echo ""
    echo "=== API Endpoints ==="
    grep -oP 'https?://[a-zA-Z0-9._/-]+' "${src}" 2>/dev/null | sort -u | head -30

    echo ""
    echo "=== gRPC Methods ==="
    grep -oP '(CloudCode|exa\.[a-zA-Z]+)[./][A-Za-z]+' "${src}" 2>/dev/null | sort -u | head -30

    echo ""
    echo "=== CSRF / Auth Headers ==="
    grep -oP '.{0,60}(csrf|CSRF|x-csrf|X-CSRF|x-api-key|X-Api-Key|Authorization).{0,60}' \
        "${src}" 2>/dev/null | sort -u | head -20
}

extract_functions() {
    local src="${DECOMPILED}"
    [[ -f "${src}" ]] || { echo "[!] Decompile first: $0 --decompile"; return 1; }

    echo ""
    echo "=== Rate Limit Handler Functions ==="
    # Extract ~20 lines around each rate limit reference
    grep -n "rateLimit\|RESOURCE_EXHAUSTED\|429\|retryAfter" "${src}" 2>/dev/null | \
        head -20 | while IFS=: read -r linenum rest; do
        echo "--- Line ${linenum}: ${rest:0:80} ---"
        sed -n "$((linenum-3)),$((linenum+15))p" "${src}" 2>/dev/null
        echo ""
    done

    echo ""
    echo "=== Token Refresh Functions ==="
    grep -n "refreshToken\|tokenRefresh\|getAccessToken" "${src}" 2>/dev/null | \
        head -10 | while IFS=: read -r linenum rest; do
        echo "--- Line ${linenum}: ${rest:0:80} ---"
        sed -n "$((linenum-2)),$((linenum+10))p" "${src}" 2>/dev/null
        echo ""
    done
}

save_extracts() {
    echo "[*] Saving pattern extracts to ${OUT_DIR}/"

    grep -oP '.{0,120}(rateLimit|RESOURCE_EXHAUSTED|429|retryAfter|backoff|throttl).{0,120}' \
        "${EXT_JS}" 2>/dev/null | sort -u > "${OUT_DIR}/rate_limit_patterns.txt"
    echo "[+] rate_limit_patterns.txt: $(wc -l < "${OUT_DIR}/rate_limit_patterns.txt") lines"

    grep -oP '.{0,120}(refreshToken|accessToken|OAuthTokenInfo|Bearer|tokenRefresh).{0,120}' \
        "${EXT_JS}" 2>/dev/null | sort -u > "${OUT_DIR}/auth_patterns.txt"
    echo "[+] auth_patterns.txt: $(wc -l < "${OUT_DIR}/auth_patterns.txt") lines"

    grep -oP 'https?://[a-zA-Z0-9._/:%?&=-]+' "${EXT_JS}" 2>/dev/null | sort -u \
        > "${OUT_DIR}/endpoints.txt"
    echo "[+] endpoints.txt: $(wc -l < "${OUT_DIR}/endpoints.txt") lines"

    grep -oP '(CloudCode|exa\.[a-zA-Z_]+)[./][A-Za-z]+' "${EXT_JS}" 2>/dev/null | sort -u \
        > "${OUT_DIR}/grpc_methods.txt"
    echo "[+] grpc_methods.txt: $(wc -l < "${OUT_DIR}/grpc_methods.txt") lines"

    grep -oP '.{0,120}(QuotaInfo|ModelConfig|tierInfo|g1-pro|g1-ultra|TeamsTier).{0,120}' \
        "${EXT_JS}" 2>/dev/null | sort -u > "${OUT_DIR}/quota_patterns.txt"
    echo "[+] quota_patterns.txt: $(wc -l < "${OUT_DIR}/quota_patterns.txt") lines"
}

case "${1:-}" in
    --decompile|-d)
        decompile
        ;;
    --search|-s)
        search_patterns "${2:-}"
        ;;
    --functions|-f)
        extract_functions
        ;;
    --save)
        save_extracts
        ;;
    --all|-a)
        decompile
        save_extracts
        search_patterns
        ;;
    --help|-h)
        echo "Usage: $0 [--decompile|--search|--functions|--save|--all]"
        echo ""
        echo "  --decompile   Beautify extension.js → findings/extension_analysis/"
        echo "  --search      Search for rate limit / auth patterns"
        echo "  --functions   Extract rate limit and token handler functions"
        echo "  --save        Save all pattern extracts to files"
        echo "  --all         Run all steps"
        ;;
    *)
        echo "[*] HIGHGRAVITY Extension Decompiler"
        echo "[*] Source: ${EXT_JS}"
        echo ""
        save_extracts
        echo ""
        search_patterns "${EXT_JS}"
        ;;
esac
