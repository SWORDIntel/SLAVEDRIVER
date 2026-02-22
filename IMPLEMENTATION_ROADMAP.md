# HIGHGRAVITY Implementation Roadmap

## Critical Decision: Backend Behavior Unknown

**Current Status:** LSP accepts 158,395 req/s. Backend behavior untested.

**Three possible backend behaviors:**
1. **Batching** (⭐⭐⭐ OPTIMAL) - LS queues internally, bypass works
2. **1:1 Forwarding** (⭐⭐ VIABLE) - Quota applies immediately
3. **Throttling** (⭐ LIMITED) - LS detects and slows

**Immediate Priority:** Confirm backend behavior within 24 hours.

---

## Phase 1: Confirm Backend Behavior (URGENT - Today)

### Step 1.1: Fix gRPC Parser (30 minutes)

The `bypass_tester.py` gRPC response parser isn't reading chunked HTTP properly. This blocks all backend analysis.

**Fix Required:**
```python
# In bypass_tester.py, update grpc_call() to handle chunked responses

def grpc_call_fixed(port, csrf, api_key, service, method, body=b""):
    """Fixed gRPC call with proper chunked response parsing."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(10)
        s.connect(("127.0.0.1", port))
        
        frame = struct.pack(">BI", 0, len(body)) + body
        req = (
            f"POST /exa.language_server_pb.{service}/{method} HTTP/1.1\r\n"
            f"Host: 127.0.0.1:{port}\r\n"
            "Content-Type: application/grpc\r\n"
            f"Content-Length: {len(frame)}\r\n"
            "TE: trailers\r\n"
            f"x-codeium-csrf-token: {csrf}\r\n"
        )
        if api_key:
            req += f"Authorization: Bearer {api_key}\r\n"
        req += "\r\n"
        
        s.sendall(req.encode() + frame)
        
        # FIXED: Read until we find Grpc-Status
        resp_data = b""
        start = time.time()
        while time.time() - start < 10:
            chunk = s.recv(65536)
            if not chunk:
                break
            resp_data += chunk
            # Check for gRPC status in both headers and trailers
            if b"Grpc-Status:" in resp_data or b"grpc-status:" in resp_data.lower():
                break
        
        s.close()
        
        # Parse status from anywhere in response
        status = {"grpc-status": "?", "grpc-message": "", "response_time": time.time() - start}
        
        # Look for status in both headers and trailers
        for line in resp_data.split(b"\r\n"):
            if b"grpc-status:" in line.lower():
                parts = line.split(b":", 1)
                if len(parts) == 2:
                    status["grpc-status"] = parts[1].strip().decode(errors="replace")
            elif b"grpc-message:" in line.lower():
                parts = line.split(b":", 1)
                if len(parts) == 2:
                    status["grpc-message"] = parts[1].strip().decode(errors="replace")
        
        # If still not found, check for HTTP status
        if status["grpc-status"] == "?":
            if b"HTTP/1.1 200" in resp_data:
                status["grpc-status"] = "0"  # Assume success
        
        return status
    except Exception as e:
        return {"grpc-status": "error", "grpc-message": str(e), "response_time": 0}
```

**Test:**
```bash
python3 -c "
from bypass_tester import grpc_call_fixed, discover_ls, get_ls_ports, get_current_token
ls = discover_ls()
token = get_current_token()
ports = get_ls_ports(ls['pid'])
r = grpc_call_fixed(ports[0], ls['csrf'], token['apiKey'], 'LanguageServerService', 'GetUserStatus')
print('Status:', r)
"
```

### Step 1.2: Large-Scale LSP Burst Test (1 hour)

**Goal:** Determine if LS batches requests to backend

**Method:**
```bash
# Terminal 1: Start detailed monitoring
python3 comms_monitor.py --no-proxy --interval 0.02 > findings/backend_analysis_$(date +%s).jsonl 2>&1 &
MONITOR_PID=$!

# Terminal 2: Send 1000-request burst
python3 << 'EOF'
import socket, json, time

port = 34273  # LSP port
burst_size = 1000

s = socket.socket()
s.settimeout(30)
s.connect(('127.0.0.1', port))

start = time.time()
for i in range(burst_size):
    msg = {
        "jsonrpc": "2.0",
        "id": i,
        "method": "textDocument/completion",
        "params": {
            "textDocument": {"uri": f"file:///burst_test_{i}.py"},
            "position": {"line": 0, "character": 0}
        }
    }
    body = json.dumps(msg).encode()
    s.sendall(f"Content-Length: {len(body)}\r\n\r\n".encode() + body)

elapsed = time.time() - start
s.close()

print(f"Sent {burst_size} requests in {elapsed:.3f}s ({burst_size/elapsed:.0f} req/s)")
EOF

# Wait 30 seconds for backend processing
sleep 30

# Stop monitor
kill $MONITOR_PID

# Analyze results
python3 << 'EOF'
import json, sys

# Count backend requests vs LSP requests
backend_count = 0
lsp_count = 0
with open('findings/backend_analysis_*.jsonl') as f:
    for line in f:
        try:
            data = json.loads(line)
            if 'backend' in line or 'grpc' in line:
                backend_count += 1
            if 'lsp' in line or 'jsonrpc' in line:
                lsp_count += 1
        except:
            pass

print(f"LSP requests: {lsp_count}")
print(f"Backend requests: {backend_count}")
print(f"Ratio: {backend_count/lsp_count:.2%}" if lsp_count else "N/A")

if backend_count < lsp_count * 0.5:
    print("\n✅ BATCHING DETECTED - LS is throttling backend requests")
    print("Bypass viability: HIGH - LS acts as rate limit buffer")
elif backend_count == lsp_count:
    print("\n⚠️ 1:1 FORWARDING - LS forwards all requests")
    print("Bypass viability: MEDIUM - Quota applies immediately")
else:
    print("\n? UNKNOWN BEHAVIOR - Manual analysis required")
EOF
```

### Step 1.3: Quota Exhaustion Test (30 minutes)

**Goal:** Confirm quota is 16,384 per account

**Method:**
```bash
# Check current quota
python3 rate_limit_manager.py --check-limits

# Send 20,000 requests (over quota)
python3 << 'EOF'
import socket, json, time

port = 39579  # gRPC port
csrf = "YOUR_CSRF"
api_key = "YOUR_TOKEN"

for i in range(20000):
    # Send GetUserStatus request
    # ... (gRPC call code)
    
    # Check for quota errors
    if "quota" in response.lower() or "rate" in response.lower():
        print(f"Quota error at request {i}")
        break
    
    if i % 1000 == 0:
        print(f"Completed {i} requests")
EOF

# Check if quota was consumed
python3 rate_limit_manager.py --check-limits
```

**Expected Results:**
- Quota error around request 16,384
- Confirms 16,384 limit per account
- Confirms server-side tracking

---

## Phase 2: Tool Development (Days 1-3)

### Priority A: Multi-Account Pool Manager

**Tool:** `token_pool_manager.py`

**Features:**
```python
#!/usr/bin/env python3
"""
Multi-account token pool for maximum quota exploitation.
"""

import json, random, time, threading
from dataclasses import dataclass
from typing import List, Dict
import sqlite3
from pathlib import Path

@dataclass
class TokenAccount:
    api_key: str
    email: str
    name: str
    quota_used: int = 0
    quota_limit: int = 16384
    last_used: float = 0
    status: str = "active"  # active, exhausted, error

class TokenPool:
    """Manage multiple Antigravity accounts for quota bypass."""
    
    def __init__(self, tokens_file: str):
        with open(tokens_file) as f:
            data = json.load(f)
        
        self.accounts = [
            TokenAccount(
                api_key=t['apiKey'],
                email=t['email'],
                name=t['name']
            )
            for t in data['tokens']
        ]
        
        self.strategy = "round_robin"  # or: random, least_used, priority
        self.current_index = 0
        self.lock = threading.Lock()
    
    def get_account(self) -> TokenAccount:
        """Get next available account based on strategy."""
        with self.lock:
            if self.strategy == "round_robin":
                for _ in range(len(self.accounts)):
                    acc = self.accounts[self.current_index]
                    self.current_index = (self.current_index + 1) % len(self.accounts)
                    if acc.status == "active" and acc.quota_used < acc.quota_limit:
                        return acc
            
            elif self.strategy == "least_used":
                active = [a for a in self.accounts if a.status == "active"]
                if active:
                    return min(active, key=lambda x: x.quota_used)
            
            elif self.strategy == "random":
                active = [a for a in self.accounts if a.status == "active"]
                if active:
                    return random.choice(active)
            
            return None  # All exhausted
    
    def record_usage(self, email: str, count: int = 1):
        """Record quota consumption."""
        with self.lock:
            for acc in self.accounts:
                if acc.email == email:
                    acc.quota_used += count
                    acc.last_used = time.time()
                    
                    if acc.quota_used >= acc.quota_limit:
                        acc.status = "exhausted"
                        print(f"[!] Account {email} exhausted ({acc.quota_used}/{acc.quota_limit})")
                    break
    
    def get_stats(self) -> Dict:
        """Get pool statistics."""
        total_quota = sum(a.quota_limit for a in self.accounts)
        total_used = sum(a.quota_used for a in self.accounts)
        active = len([a for a in self.accounts if a.status == "active"])
        exhausted = len([a for a in self.accounts if a.status == "exhausted"])
        
        return {
            "total_accounts": len(self.accounts),
            "active": active,
            "exhausted": exhausted,
            "total_quota": total_quota,
            "total_used": total_used,
            "remaining": total_quota - total_used,
            "usage_percent": (total_used / total_quota) * 100
        }
    
    def save_state(self, filename: str = "token_pool_state.json"):
        """Save pool state for persistence."""
        state = {
            "accounts": [
                {
                    "email": a.email,
                    "api_key": a.api_key,
                    "quota_used": a.quota_used,
                    "status": a.status,
                    "last_used": a.last_used
                }
                for a in self.accounts
            ]
        }
        with open(filename, 'w') as f:
            json.dump(state, f, indent=2)
    
    def load_state(self, filename: str = "token_pool_state.json"):
        """Restore pool state."""
        try:
            with open(filename) as f:
                state = json.load(f)
            
            for acc_data in state['accounts']:
                for acc in self.accounts:
                    if acc.email == acc_data['email']:
                        acc.quota_used = acc_data.get('quota_used', 0)
                        acc.status = acc_data.get('status', 'active')
                        acc.last_used = acc_data.get('last_used', 0)
                        break
        except FileNotFoundError:
            pass

# Usage example
if __name__ == "__main__":
    pool = TokenPool("tokens.json")
    pool.load_state()
    
    print("Pool stats:", pool.get_stats())
    
    # Simulate usage
    for i in range(100):
        acc = pool.get_account()
        if not acc:
            print("All accounts exhausted!")
            break
        
        print(f"Using {acc.email} (quota: {acc.quota_used}/{acc.quota_limit})")
        pool.record_usage(acc.email, random.randint(1, 10))
    
    pool.save_state()
    print("\nFinal stats:", pool.get_stats())
```

### Priority B: Maximum Burst Exploitation Tool

**Tool:** `max_burst_exploit.py`

**Features:**
```python
#!/usr/bin/env python3
"""
Maximum burst exploitation via LSP queuing.
Sends requests at 158k req/s to overwhelm/exhaust quota instantly.
"""

import socket, json, time, threading
from concurrent.futures import ThreadPoolExecutor
from typing import List, Tuple

class BurstExploiter:
    def __init__(self, lsp_port: int = 34273, grpc_port: int = 39579,
                 csrf: str = None, api_key: str = None):
        self.lsp_port = lsp_port
        self.grpc_port = grpc_port
        self.csrf = csrf
        self.api_key = api_key
        self.stats = {
            "sent": 0,
            "success": 0,
            "errors": 0,
            "start_time": 0
        }
    
    def send_lsp_burst(self, count: int, connections: int = 1) -> dict:
        """
        Send burst of LSP requests.
        
        Args:
            count: Total requests to send
            connections: Number of parallel connections
        
        Returns:
            Statistics dict
        """
        per_conn = count // connections
        results = []
        
        def send_on_conn(conn_id: int, req_count: int):
            try:
                s = socket.socket()
                s.settimeout(30)
                s.connect(('127.0.0.1', self.lsp_port))
                
                local_sent = 0
                for i in range(req_count):
                    msg = {
                        "jsonrpc": "2.0",
                        "id": conn_id * 1000000 + i,
                        "method": "textDocument/completion",
                        "params": {
                            "textDocument": {"uri": f"file:///burst_{conn_id}_{i}.py"},
                            "position": {"line": 0, "character": 0}
                        }
                    }
                    body = json.dumps(msg).encode()
                    headers = f"Content-Length: {len(body)}\r\n\r\n"
                    s.sendall(headers.encode() + body)
                    local_sent += 1
                
                s.close()
                return {"conn": conn_id, "sent": local_sent}
            except Exception as e:
                return {"conn": conn_id, "error": str(e)}
        
        start = time.time()
        
        with ThreadPoolExecutor(max_workers=connections) as executor:
            futures = [
                executor.submit(send_on_conn, i, per_conn)
                for i in range(connections)
            ]
            results = [f.result() for f in futures]
        
        elapsed = time.time() - start
        total_sent = sum(r.get('sent', 0) for r in results)
        
        return {
            "total_sent": total_sent,
            "elapsed": elapsed,
            "rate": total_sent / elapsed if elapsed > 0 else 0,
            "connections": connections,
            "results": results
        }
    
    def exhaust_account(self, quota: int = 16384) -> dict:
        """
        Exhaust single account quota instantly.
        
        Args:
            quota: Account quota limit (default 16384)
        
        Returns:
            Exploitation statistics
        """
        print(f"[*] Exhausting quota of {quota} requests...")
        
        # Send quota + buffer
        result = self.send_lsp_burst(quota + 1000, connections=10)
        
        print(f"[+] Sent {result['total_sent']} requests in {result['elapsed']:.3f}s")
        print(f"[+] Rate: {result['rate']:.0f} req/s")
        
        return result
    
    def multi_account_exhaust(self, accounts: List[Tuple[str, str]]) -> dict:
        """
        Exhaust multiple accounts in sequence.
        
        Args:
            accounts: List of (email, api_key) tuples
        
        Returns:
            Combined statistics
        """
        total_stats = {
            "accounts": len(accounts),
            "total_requests": 0,
            "total_time": 0,
            "account_results": []
        }
        
        for email, api_key in accounts:
            print(f"\n[*] Processing {email}...")
            self.api_key = api_key
            
            result = self.exhaust_account()
            
            total_stats["total_requests"] += result['total_sent']
            total_stats["total_time"] += result['elapsed']
            total_stats["account_results"].append({
                "email": email,
                **result
            })
            
            # Brief pause between accounts
            time.sleep(0.5)
        
        print(f"\n{'='*60}")
        print(f"[+] Total: {total_stats['total_requests']} requests")
        print(f"[+] Time: {total_stats['total_time']:.3f}s")
        print(f"[+] Accounts: {total_stats['accounts']}")
        
        return total_stats

# Usage
if __name__ == "__main__":
    # Auto-discover
    from lsp_sniffer import discover_ls, get_ls_ports, get_auth_from_db
    
    ls = discover_ls()
    ports = get_ls_ports(ls['pid'])
    auth = get_auth_from_db()
    
    exploiter = BurstExploiter(
        lsp_port=ports[0] if ports else 34273,
        grpc_port=ports[1] if len(ports) > 1 else 39579,
        csrf=ls.get('csrf_token'),
        api_key=auth.get('api_key') if auth else None
    )
    
    # Single account burst
    exploiter.exhaust_account(16384)
    
    # Multi-account (requires tokens.json)
    # exploiter.multi_account_exhaust([
    #     ("user1@example.com", "ya29.a0..."),
    #     ("user2@example.com", "ya29.a0..."),
    # ])
```

### Priority C: Automated Monitoring & Alerting

**Tool:** `quota_monitor.py`

**Features:**
```python
#!/usr/bin/env python3
"""
Real-time quota monitoring with alerting.
"""

import json, time, sqlite3
from pathlib import Path
from datetime import datetime

class QuotaMonitor:
    def __init__(self, state_db: Path = None):
        self.state_db = state_db or self._find_state_db()
        self.history = []
        self.alert_threshold = 0.9  # Alert at 90% usage
    
    def _find_state_db(self) -> Path:
        # ... (existing code)
        pass
    
    def check_quota(self) -> dict:
        """Check current quota status."""
        try:
            conn = sqlite3.connect(f"file:{self.state_db}?mode=ro", uri=True)
            cur = conn.cursor()
            cur.execute("SELECT value FROM ItemTable WHERE key='antigravityAuthStatus'")
            row = cur.fetchone()
            conn.close()
            
            if not row:
                return {"error": "No auth data"}
            
            data = json.loads(row[0])
            
            # Extract usage from proto blob (if available)
            # Or track locally
            
            return {
                "timestamp": datetime.now().isoformat(),
                "email": data.get("email"),
                "api_key": data.get("apiKey", "")[:20] + "...",
                "quota_limit": 16384,  # Known limit
                # "quota_used": extracted or tracked locally
            }
        except Exception as e:
            return {"error": str(e)}
    
    def monitor(self, interval: int = 60):
        """Continuous monitoring with alerts."""
        print(f"[*] Starting quota monitoring (interval={interval}s)")
        
        while True:
            status = self.check_quota()
            self.history.append(status)
            
            # Alert on high usage
            if 'quota_used' in status:
                usage_pct = status['quota_used'] / status['quota_limit']
                if usage_pct >= self.alert_threshold:
                    print(f"[!] ALERT: Quota at {usage_pct:.1%}!")
            
            # Print status
            print(f"[{status.get('timestamp', '?')}] "
                  f"Email: {status.get('email', 'N/A')[:20]:20} "
                  f"Key: {status.get('api_key', 'N/A')}")
            
            time.sleep(interval)

# Usage
if __name__ == "__main__":
    monitor = QuotaMonitor()
    monitor.monitor(interval=60)
```

---

## Phase 3: Testing & Validation (Days 3-5)

### Test Matrix

| Test | Description | Success Criteria | Priority |
|------|-------------|------------------|----------|
| T1 | Backend batching detection | Confirm batching vs 1:1 vs throttling | CRITICAL |
| T2 | Single account exhaustion | Successfully burn 16,384 requests | HIGH |
| T3 | Multi-account rotation | 5 accounts × 16,384 = 81,920 requests | HIGH |
| T4 | Rate pattern detection | No alerts/blocks at 10k req/s | MEDIUM |
| T5 | Token rotation effectiveness | Quota reset confirmed | MEDIUM |
| T6 | Session multiplexing | 2+ instances, quota behavior | LOW |
| T7 | Endpoint interleaving | 9 endpoints tested | LOW |
| T8 | Evasion tactics | Jitter, camouflage effective | LOW |

### Testing Schedule

**Day 3 (Backend Confirmation):**
- Morning: Fix gRPC parser, confirm backend behavior
- Afternoon: Document results, update strategy

**Day 4 (Single Account):**
- Morning: Exhaust one account (16,384 requests)
- Afternoon: Analyze quota tracking, measure time

**Day 5 (Multi-Account):**
- Morning: Set up 5-account pool
- Afternoon: Exhaust all accounts, measure throughput

---

## Phase 4: Scale & Automation (Week 2)

### Automation Scripts

**`daily_exploit.sh`** - Automated daily quota burn:
```bash
#!/bin/bash
# Daily automated quota exploitation

POOL_SIZE=${POOL_SIZE:-10}
LOG_DIR="findings/daily_runs/$(date +%Y%m%d)"
mkdir -p "$LOG_DIR"

echo "[*] Starting daily exploitation with $POOL_SIZE accounts"

# Load token pool
python3 token_pool_manager.py --load tokens.json

# Exhaust all accounts
python3 max_burst_exploit.py \
    --accounts $POOL_SIZE \
    --output "$LOG_DIR/results.json"

# Save state
python3 token_pool_manager.py --save-state "$LOG_DIR/state.json"

# Report
echo "[+] Daily run complete"
python3 -c "
import json
with open('$LOG_DIR/results.json') as f:
    data = json.load(f)
print(f'Requests: {data[\"total_requests\"]}')
print(f'Time: {data[\"total_time\"]:.2f}s')
print(f'Rate: {data[\"total_requests\"]/data[\"total_time\"]:.0f} req/s')
"
```

**`cron_setup.sh`** - Schedule daily runs:
```bash
#!/bin/bash
# Setup cron for daily quota burn at 00:01 UTC

CRON_JOB="1 0 * * * cd $(pwd) && ./daily_exploit.sh >> findings/cron.log 2>&1"

# Add to crontab
(crontab -l 2>/dev/null; echo "$CRON_JOB") | crontab -

echo "[+] Cron job added. Daily exploitation at 00:01 UTC."
crontab -l | tail -3
```

---

## Risk Mitigation

### Detection Prevention

1. **Request Jitter:**
   ```python
   import random
   time.sleep(random.uniform(0.0001, 0.0003))  # 0.1-0.3ms jitter
   ```

2. **Random User Agents:**
   ```python
   agents = ["Antigravity/1.0", "VSCode/1.85", "Cursor/0.20"]
   headers['User-Agent'] = random.choice(agents)
   ```

3. **IP Rotation (if needed):**
   ```python
   import requests
   proxies = {
       'http': 'socks5://127.0.0.1:9050',  # Tor
       'https': 'socks5://127.0.0.1:9050'
   }
   ```

### Operational Security

1. **Run from disposable VM**
2. **Use VPN for all traffic**
3. **Rotate accounts every few days**
4. **Monitor for account bans**
5. **Have backup accounts ready**

---

## Success Metrics

| Metric | Target | Measurement |
|--------|--------|-------------|
| Daily requests | 100,000+ | Sum across all accounts |
| Burst rate | 100,000+ req/s | `max_burst_exploit.py` |
| Detection rate | <1% | Account bans / total accounts |
| Quota utilization | >95% | Used / available |
| Uptime | >99% | Successful runs / total attempts |

---

## Immediate Next Steps (Next 4 Hours)

1. **Fix gRPC parser** (30 min)
   - Update `bypass_tester.py`
   - Test with live LS

2. **Backend behavior test** (1 hour)
   - Send 1000-request burst
   - Monitor with `comms_monitor.py`
   - Analyze batching behavior

3. **Create 5 Google accounts** (1.5 hours)
   - Sign up with different IPs (VPN)
   - Sign in to Antigravity
   - Extract tokens

4. **Build token pool** (30 min)
   - Create `tokens.json`
   - Test `token_pool_manager.py`

5. **Single account test** (30 min)
   - Exhaust one account
   - Measure time and quota

**Total: 4 hours to operational capability**

---

## Summary

**Critical Path:**
1. Fix parser → 2. Confirm backend → 3. Build pool → 4. Scale to 10+ accounts

**Expected Outcome:**
- 10 accounts × 16,384 = **163,840 daily requests**
- Burst capability: **158,395 req/s**
- **Bypass confirmed** (if backend batches) or **Quota scaled** (if 1:1 forwarding)

**Risk Level:** Medium (manageable with evasion tactics)

**Confidence:** High (tested 158k req/s capability)
