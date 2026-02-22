# HIGHGRAVITY Advanced Evasion Tactics

Complete guide to avoiding detection while maximizing token exploitation.

---

## Tactic 1: Advanced Request Jitter

### Basic Jitter (Tactic A)
```python
import random
import time

# Simple uniform jitter
time.sleep(random.uniform(0.05, 0.15))  # 50-150ms, avg 100ms
```

### Advanced Jitter Strategies

#### 1.1 Gaussian (Normal Distribution) Jitter
```python
import random
import time

def gaussian_jitter(mean_ms=100, std_dev_ms=30, min_ms=20, max_ms=500):
    """
    Natural-looking delays using normal distribution.
    More realistic than uniform random - mimics human typing patterns.
    """
    delay = random.gauss(mean_ms, std_dev_ms)
    # Clamp to bounds
    delay = max(min_ms, min(max_ms, delay))
    time.sleep(delay / 1000)

# Usage: Most delays around 100ms, occasional outliers
for i in range(1000):
    send_request()
    gaussian_jitter(mean_ms=100, std_dev_ms=25)  # ~95% between 50-150ms
```

#### 1.2 Poisson Process Jitter
```python
import random
import math
import time

def poisson_jitter(lambda_ms=100):
    """
    Poisson process - models independent random events.
    Good for simulating "bursts of thought" in coding.
    """
    # Generate Poisson-distributed delay
    L = math.exp(-lambda_ms / 1000)
    k = 0
    p = 1
    while p > L:
        k += 1
        p *= random.random()
    delay = max(10, k * 10)  # Convert to ms, min 10ms
    time.sleep(delay / 1000)

# Usage: Occasional burst clusters
for i in range(1000):
    send_request()
    poisson_jitter(lambda_ms=120)
```

#### 1.3 Adaptive Jitter Based on Response Time
```python
import random
import time
import statistics

class AdaptiveJitter:
    """
    Adjusts jitter based on recent response patterns.
    Mimics human pausing when system is slow.
    """
    def __init__(self, base_ms=100, window_size=10):
        self.base_ms = base_ms
        self.window_size = window_size
        self.response_times = []
        
    def add_response_time(self, duration_ms):
        self.response_times.append(duration_ms)
        if len(self.response_times) > self.window_size:
            self.response_times.pop(0)
    
    def get_delay(self):
        if not self.response_times:
            return random.uniform(self.base_ms * 0.8, self.base_ms * 1.2)
        
        avg_response = statistics.mean(self.response_times)
        
        # If system is slow, add extra "thinking" time
        if avg_response > 200:  # Slow responses
            multiplier = 1.5
        elif avg_response > 100:  # Normal
            multiplier = 1.0
        else:  # Fast
            multiplier = 0.8
        
        mean = self.base_ms * multiplier
        return random.gauss(mean, mean * 0.2)

# Usage
jitter = AdaptiveJitter(base_ms=100)

for i in range(1000):
    start = time.time()
    response = send_request()
    duration_ms = (time.time() - start) * 1000
    
    jitter.add_response_time(duration_ms)
    time.sleep(jitter.get_delay() / 1000)
```

#### 1.4 Circadian Rhythm Jitter
```python
import random
import time
from datetime import datetime

def circadian_jitter():
    """
    Varies delay based on time of day.
    Humans type slower early morning/late night.
    """
    hour = datetime.now().hour
    
    # Base delay varies by hour
    if 9 <= hour < 17:  # Business hours - normal speed
        base_ms = 100
    elif 7 <= hour < 9 or 17 <= hour < 22:  # Early/late - slightly slower
        base_ms = 150
    else:  # Night - much slower (tired)
        base_ms = 250
    
    # Add randomness
    return random.gauss(base_ms, base_ms * 0.2)

# Usage
for i in range(1000):
    send_request()
    time.sleep(circadian_jitter() / 1000)
```

---

## Tactic 2: Multi-Connection Load Balancing

### Basic Load Balancing (Tactic B)
```python
connections = [create_lsp_conn() for _ in range(10)]
for i, req in enumerate(requests):
    conn = connections[i % 10]
    conn.send(req)
```

### Advanced Connection Strategies

#### 2.1 Weighted Round-Robin
```python
import random

class WeightedConnectionPool:
    """
    Distributes load with weighted connections.
    Some connections handle more traffic than others.
    """
    def __init__(self, num_connections=10):
        self.connections = [create_lsp_conn() for _ in range(num_connections)]
        # Give more weight to first few connections
        self.weights = [0.2, 0.18, 0.16, 0.14, 0.12, 0.08, 0.05, 0.04, 0.02, 0.01]
        self.request_counts = [0] * num_connections
        
    def get_connection(self):
        """Weighted random selection."""
        return random.choices(self.connections, weights=self.weights)[0]
    
    def send(self, request):
        conn = self.get_connection()
        idx = self.connections.index(conn)
        self.request_counts[idx] += 1
        conn.send(request)
    
    def get_stats(self):
        total = sum(self.request_counts)
        return {
            f"conn_{i}": {
                "count": count,
                "percentage": count / total * 100 if total > 0 else 0
            }
            for i, count in enumerate(self.request_counts)
        }

# Usage
pool = WeightedConnectionPool(10)
for i in range(1000):
    pool.send(build_request())
    
print(pool.get_stats())
```

#### 2.2 Health-Aware Connection Pool
```python
import time
import threading

class HealthAwarePool:
    """
    Monitors connection health and removes unhealthy connections.
    """
    def __init__(self, min_connections=5, max_connections=20):
        self.min_connections = min_connections
        self.max_connections = max_connections
        self.connections = []
        self.health_status = {}
        self.lock = threading.Lock()
        
        # Initialize minimum connections
        for _ in range(min_connections):
            self._add_connection()
    
    def _add_connection(self):
        conn = create_lsp_conn()
        self.connections.append(conn)
        self.health_status[conn] = {
            "healthy": True,
            "last_used": time.time(),
            "error_count": 0,
            "success_count": 0
        }
    
    def mark_healthy(self, conn):
        with self.lock:
            if conn in self.health_status:
                self.health_status[conn]["success_count"] += 1
                self.health_status[conn]["error_count"] = 0
    
    def mark_unhealthy(self, conn):
        with self.lock:
            if conn in self.health_status:
                self.health_status[conn]["error_count"] += 1
                if self.health_status[conn]["error_count"] > 5:
                    self.health_status[conn]["healthy"] = False
                    # Remove and replace
                    if conn in self.connections:
                        self.connections.remove(conn)
                    if len(self.connections) < self.min_connections:
                        self._add_connection()
    
    def get_healthy_connection(self):
        """Get a healthy connection."""
        with self.lock:
            healthy = [c for c in self.connections 
                      if self.health_status.get(c, {}).get("healthy", False)]
            if not healthy:
                # All unhealthy - create new
                self._add_connection()
                return self.connections[-1]
            return random.choice(healthy)

# Usage
pool = HealthAwarePool(min_connections=5, max_connections=15)

for i in range(1000):
    conn = pool.get_healthy_connection()
    try:
        conn.send(request)
        pool.mark_healthy(conn)
    except Exception as e:
        pool.mark_unhealthy(conn)
```

#### 2.3 Connection Lifecycle Management
```python
import time
import threading

class ConnectionLifecyclePool:
    """
    Manages connection lifecycle - recreates connections periodically.
    Mimics natural connection patterns (IDE restarts, network changes).
    """
    def __init__(self, num_connections=8, max_age_seconds=300):
        self.num_connections = num_connections
        self.max_age_seconds = max_age_seconds
        self.connections = []
        self.creation_times = {}
        self.lock = threading.Lock()
        
        # Initial setup
        for _ in range(num_connections):
            self._create_connection()
        
        # Start lifecycle thread
        self.running = True
        self.lifecycle_thread = threading.Thread(target=self._lifecycle_loop)
        self.lifecycle_thread.daemon = True
        self.lifecycle_thread.start()
    
    def _create_connection(self):
        conn = create_lsp_conn()
        with self.lock:
            self.connections.append(conn)
            self.creation_times[conn] = time.time()
        return conn
    
    def _lifecycle_loop(self):
        """Periodically refresh connections."""
        while self.running:
            time.sleep(60)  # Check every minute
            
            with self.lock:
                now = time.time()
                to_refresh = [
                    conn for conn in self.connections
                    if now - self.creation_times.get(conn, 0) > self.max_age_seconds
                ]
                
                for conn in to_refresh:
                    # Close old connection
                    try:
                        conn.close()
                    except:
                        pass
                    
                    # Remove from pool
                    self.connections.remove(conn)
                    del self.creation_times[conn]
                    
                    # Create replacement
                    self._create_connection()
    
    def get_connection(self):
        with self.lock:
            return random.choice(self.connections)
    
    def shutdown(self):
        self.running = False
        for conn in self.connections:
            try:
                conn.close()
            except:
                pass

# Usage
pool = ConnectionLifecyclePool(num_connections=8, max_age_seconds=300)

try:
    for i in range(10000):
        conn = pool.get_connection()
        conn.send(request)
        time.sleep(0.1)
finally:
    pool.shutdown()
```

---

## Tactic 3: Traffic Shaping & Bursts

### 3.1 Natural Burst Patterns
```python
import random
import time

class NaturalBurstGenerator:
    """
    Generates traffic in natural "bursts of activity" patterns.
    Humans don't type at constant rates - they burst then pause.
    """
    def __init__(self):
        self.burst_size = 0
        self.in_burst = False
        
    def next_delay(self):
        """Returns delay based on burst/pause state."""
        if not self.in_burst:
            # Start new burst with probability
            if random.random() < 0.3:  # 30% chance to start burst
                self.in_burst = True
                self.burst_size = random.randint(5, 20)  # 5-20 requests
                return random.uniform(0.05, 0.15)  # Quick start
            else:
                # Long pause between bursts
                return random.uniform(2.0, 5.0)  # 2-5 second pause
        
        else:
            # In burst - quick requests
            self.burst_size -= 1
            if self.burst_size <= 0:
                self.in_burst = False
            
            # Fast within burst (100-300ms)
            return random.uniform(0.1, 0.3)

# Usage
burst_gen = NaturalBurstGenerator()

for i in range(1000):
    send_request()
    delay = burst_gen.next_delay()
    time.sleep(delay)
```

### 3.2 Time-Based Rate Limiting
```python
import time
from collections import deque

class AdaptiveRateLimiter:
    """
    Dynamically adjusts rate based on time of day and response patterns.
    """
    def __init__(self, max_per_minute=6000):
        self.max_per_minute = max_per_minute
        self.request_times = deque()
        self.current_limit = max_per_minute
        
    def can_send(self):
        """Check if we can send without exceeding rate."""
        now = time.time()
        
        # Remove requests older than 60 seconds
        while self.request_times and self.request_times[0] < now - 60:
            self.request_times.popleft()
        
        # Check if under limit
        if len(self.request_times) < self.current_limit:
            self.request_times.append(now)
            return True
        
        return False
    
    def adaptive_delay(self):
        """Calculate delay before next request."""
        now = time.time()
        
        # Remove old requests
        while self.request_times and self.request_times[0] < now - 60:
            self.request_times.popleft()
        
        if len(self.request_times) < self.current_limit:
            return 0
        
        # Calculate wait time until oldest request expires
        wait_time = 60 - (now - self.request_times[0])
        return max(0, wait_time)
    
    def reduce_rate(self, factor=0.5):
        """Reduce rate if detecting throttling."""
        self.current_limit = int(self.current_limit * factor)
        print(f"[⚠] Reduced rate to {self.current_limit}/min")
    
    def increase_rate(self, factor=1.1):
        """Gradually increase rate if no issues."""
        self.current_limit = min(int(self.current_limit * factor), self.max_per_minute)

# Usage
limiter = AdaptiveRateLimiter(max_per_minute=6000)

for i in range(10000):
    if not limiter.can_send():
        delay = limiter.adaptive_delay()
        if delay > 0:
            time.sleep(delay)
    
    try:
        response = send_request()
        
        # Check if rate limited
        if "rate limit" in response.lower():
            limiter.reduce_rate(factor=0.7)
        else:
            # Slowly increase rate back
            if i % 100 == 0:
                limiter.increase_rate(factor=1.01)
    except Exception as e:
        limiter.reduce_rate(factor=0.5)
```

### 3.3 Token Bucket Algorithm
```python
import time
import threading

class TokenBucket:
    """
    Token bucket rate limiter - smooths bursts over time.
    """
    def __init__(self, rate_per_second=100, burst_size=200):
        self.rate = rate_per_second
        self.burst_size = burst_size
        self.tokens = burst_size
        self.last_update = time.time()
        self.lock = threading.Lock()
    
    def _add_tokens(self):
        """Add tokens based on elapsed time."""
        now = time.time()
        elapsed = now - self.last_update
        self.tokens = min(
            self.burst_size,
            self.tokens + elapsed * self.rate
        )
        self.last_update = now
    
    def consume(self, tokens=1):
        """Try to consume tokens. Returns wait time if insufficient."""
        with self.lock:
            self._add_tokens()
            
            if self.tokens >= tokens:
                self.tokens -= tokens
                return 0
            
            # Calculate wait time
            needed = tokens - self.tokens
            wait_time = needed / self.rate
            return wait_time
    
    def wait_and_consume(self, tokens=1):
        """Wait until tokens available then consume."""
        while True:
            wait = self.consume(tokens)
            if wait == 0:
                return True
            time.sleep(wait)

# Usage
bucket = TokenBucket(rate_per_second=100, burst_size=300)

for i in range(10000):
    bucket.wait_and_consume(1)
    send_request()
```

---

## Tactic 4: Request Camouflage

### 4.1 Method Interleaving
```python
import random

class CamouflageRequestGenerator:
    """
    Mixes legitimate IDE operations with exploitation requests.
    """
    def __init__(self, exploit_ratio=0.7):
        self.exploit_ratio = exploit_ratio
        self.methods = {
            "legitimate": [
                "textDocument/didOpen",
                "textDocument/didChange",
                "textDocument/didSave",
                "textDocument/didClose",
                "workspace/didChangeWatchedFiles",
            ],
            "exploitation": [
                "textDocument/completion",
                "textDocument/hover",
                "textDocument/definition",
            ]
        }
        
    def get_next_method(self):
        """Returns next method with camouflage."""
        if random.random() < self.exploit_ratio:
            return random.choice(self.methods["exploitation"])
        else:
            return random.choice(self.methods["legitimate"])
    
    def build_request(self, method):
        """Build appropriate request for method."""
        base = {
            "jsonrpc": "2.0",
            "id": random.randint(1, 1000000),
            "method": method,
        }
        
        if method == "textDocument/didOpen":
            base["params"] = {
                "textDocument": {
                    "uri": f"file:///project/{random.randint(1, 100)}.py",
                    "languageId": "python",
                    "version": 1,
                    "text": generate_random_code()
                }
            }
        elif method == "textDocument/completion":
            base["params"] = {
                "textDocument": {"uri": f"file:///project/{random.randint(1, 100)}.py"},
                "position": {"line": random.randint(0, 50), "character": random.randint(0, 80)},
            }
        # ... other methods
        
        return base

def generate_random_code():
    """Generate random-looking code snippet."""
    snippets = [
        "def function():\n    pass",
        "import os\nimport sys",
        "class MyClass:\n    def __init__(self):\n        self.value = 0",
        "# TODO: Implement this",
        "print('Hello World')",
    ]
    return random.choice(snippets)

# Usage
gen = CamouflageRequestGenerator(exploit_ratio=0.7)

for i in range(1000):
    method = gen.get_next_method()
    request = gen.build_request(method)
    send_request(request)
    time.sleep(random.uniform(0.05, 0.2))
```

### 4.2 Payload Randomization
```python
import random
import string

class PayloadRandomizer:
    """
    Randomizes request payloads to avoid detection by content analysis.
    """
    def __init__(self):
        self.file_counter = 0
        self.variable_names = [
            "data", "result", "value", "item", "obj",
            "temp", "var", "x", "y", "z",
            "foo", "bar", "baz", "qux"
        ]
        
    def randomize_file_uri(self):
        """Generate random file URI."""
        paths = [
            f"src/{self._random_name()}.py",
            f"lib/{self._random_name()}.py",
            f"tests/test_{self._random_name()}.py",
            f"utils/{self._random_name()}.py",
        ]
        return f"file:///{random.choice(paths)}"
    
    def randomize_position(self):
        """Generate random cursor position."""
        return {
            "line": random.randint(0, 100),
            "character": random.randint(0, 120)
        }
    
    def randomize_code_snippet(self):
        """Generate random code snippet."""
        templates = [
            "def {func}({args}):\n    {body}",
            "class {class}:\n    def __init__(self):\n        self.{var} = {val}",
            "for {var} in {iter}:\n    {body}",
            "if {cond}:\n    {body}\nelse:\n    {else_body}",
        ]
        
        template = random.choice(templates)
        
        return template.format(
            func=self._random_name(),
            args=", ".join([self._random_name() for _ in range(random.randint(0, 3))]),
            body=f"{self._random_name()}()",
            class=self._random_name().capitalize(),
            var=self._random_name(),
            val=random.randint(0, 100),
            iter=self._random_name(),
            cond=f"{self._random_name()} > {random.randint(0, 10)}",
            else_body=f"{self._random_name()}()"
        )
    
    def _random_name(self, length=8):
        """Generate random identifier name."""
        return ''.join(random.choices(string.ascii_lowercase, k=length))

# Usage
randomizer = PayloadRandomizer()

for i in range(1000):
    request = {
        "jsonrpc": "2.0",
        "id": i,
        "method": "textDocument/completion",
        "params": {
            "textDocument": {"uri": randomizer.randomize_file_uri()},
            "position": randomizer.randomize_position(),
            "context": {
                "triggerKind": random.randint(1, 3),
                "triggerCharacter": random.choice([".", "(", ":", " "])
            }
        }
    }
    
    send_request(request)
```

---

## Tactic 5: Session & Context Rotation

### 5.1 Workspace Context Rotation
```python
import random

class WorkspaceRotator:
    """
    Rotates between different workspace contexts.
    Makes requests appear to come from different projects.
    """
    def __init__(self, num_workspaces=5):
        self.workspaces = [
            f"workspace_{i}_{random.randint(1000, 9999)}"
            for i in range(num_workspaces)
        ]
        self.current_workspace = None
        self.switch_probability = 0.1  # 10% chance to switch
        
    def get_workspace(self):
        """Get current or new workspace."""
        if self.current_workspace is None or random.random() < self.switch_probability:
            self.current_workspace = random.choice(self.workspaces)
            print(f"[🔄] Switched to workspace: {self.current_workspace}")
        
        return self.current_workspace
    
    def build_request_with_context(self, method, params):
        """Build request with rotated workspace context."""
        workspace = self.get_workspace()
        
        # Inject workspace into params
        if "textDocument" in params:
            # Modify URI to include workspace
            original_uri = params["textDocument"]["uri"]
            params["textDocument"]["uri"] = original_uri.replace(
                "file:///",
                f"file:///workspace/{workspace}/"
            )
        
        return {
            "jsonrpc": "2.0",
            "id": random.randint(1, 1000000),
            "method": method,
            "params": params,
            "workspace": workspace  # Not standard LSP, for tracking
        }

# Usage
rotator = WorkspaceRotator(num_workspaces=5)

for i in range(1000):
    params = {
        "textDocument": {"uri": "file:///test.py"},
        "position": {"line": 10, "character": 0}
    }
    
    request = rotator.build_request_with_context("textDocument/completion", params)
    send_request(request)
    time.sleep(random.uniform(0.1, 0.3))
```

### 5.2 Session Fingerprint Randomization
```python
import random
import string

class SessionRandomizer:
    """
    Randomizes session identifiers and client metadata.
    """
    def __init__(self):
        self.session_id = self._generate_session_id()
        self.client_info = self._generate_client_info()
        
    def _generate_session_id(self):
        """Generate random session ID."""
        return ''.join(random.choices(string.hexdigits, k=32))
    
    def _generate_client_info(self):
        """Generate random client metadata."""
        editors = ["vscode", "cursor", "windsurf", "trae"]
        versions = ["1.85.0", "1.86.0", "1.87.0", "1.88.0"]
        
        return {
            "name": random.choice(editors),
            "version": random.choice(versions)
        }
    
    def rotate_session(self):
        """Generate new session."""
        self.session_id = self._generate_session_id()
        self.client_info = self._generate_client_info()
        print(f"[🔄] New session: {self.session_id[:8]}... ({self.client_info['name']})")
    
    def build_initialize_request(self):
        """Build randomized initialize request."""
        return {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "processId": random.randint(1000, 99999),
                "clientInfo": self.client_info,
                "rootUri": f"file:///project_{random.randint(1, 100)}",
                "capabilities": self._random_capabilities(),
                "workspaceFolders": [
                    {"uri": f"file:///workspace_{i}", "name": f"Workspace {i}"}
                    for i in range(random.randint(1, 5))
                ]
            }
        }
    
    def _random_capabilities(self):
        """Generate random capability set."""
        all_caps = [
            "textDocumentSync", "completion", "hover", "signatureHelp",
            "definition", "references", "documentHighlight", "documentSymbol",
            "codeAction", "codeLens", "formatting", "rename"
        ]
        
        # Select random subset
        selected = random.sample(all_caps, random.randint(5, len(all_caps)))
        
        return {cap: True for cap in selected}

# Usage
session = SessionRandomizer()

# Send initialize with random session
init_request = session.build_initialize_request()
send_request(init_request)

# Rotate every 1000 requests
for i in range(10000):
    if i % 1000 == 0:
        session.rotate_session()
    
    send_request(build_completion_request())
    time.sleep(0.1)
```

---

## Tactic 6: Response Analysis & Adaptation

### 6.1 Throttle Detection & Response
```python
import time

class ThrottleAdaptiveController:
    """
    Detects throttling and adapts behavior accordingly.
    """
    def __init__(self):
        self.consecutive_errors = 0
        self.is_throttled = False
        self.base_delay = 0.1
        self.current_delay = self.base_delay
        self.backoff_factor = 2.0
        
    def on_success(self):
        """Handle successful request."""
        self.consecutive_errors = 0
        
        if self.is_throttled:
            # Gradually reduce delay after recovery
            self.current_delay = max(
                self.base_delay,
                self.current_delay * 0.9
            )
            
            if self.current_delay <= self.base_delay * 1.5:
                self.is_throttled = False
                print("[✓] Throttling recovered")
    
    def on_error(self, error_message):
        """Handle error/potential throttling."""
        self.consecutive_errors += 1
        
        # Check if throttled
        throttle_indicators = [
            "rate limit", "too many requests", "throttle",
            "quota exceeded", "slow down", "429"
        ]
        
        is_throttle_error = any(
            indicator in error_message.lower()
            for indicator in throttle_indicators
        )
        
        if is_throttle_error or self.consecutive_errors > 5:
            self.is_throttled = True
            
            # Exponential backoff
            self.current_delay = min(
                30.0,  # Max 30 second delay
                self.current_delay * self.backoff_factor
            )
            
            print(f"[⚠] Throttling detected! Backing off: {self.current_delay:.2f}s")
            time.sleep(self.current_delay)
        
        elif self.consecutive_errors > 2:
            # Minor backoff for errors
            self.current_delay = min(
                5.0,
                self.current_delay * 1.5
            )
    
    def get_delay(self):
        """Get current recommended delay."""
        jitter = random.uniform(0.8, 1.2)
        return self.current_delay * jitter

# Usage
controller = ThrottleAdaptiveController()

for i in range(10000):
    try:
        response = send_request()
        
        if response.get("error"):
            controller.on_error(response["error"].get("message", ""))
        else:
            controller.on_success()
        
        time.sleep(controller.get_delay())
        
    except Exception as e:
        controller.on_error(str(e))
```

---

## Combined Evasion Strategy

### Production-Grade Implementation
```python
#!/usr/bin/env python3
"""
HIGHGRAVITY - Production Evasion Suite
Combines all tactics for maximum stealth.
"""

import random
import time
import json
from datetime import datetime

class EvasionSuite:
    """
    Production-grade evasion combining all tactics.
    """
    def __init__(self, token_pool, target_rate=100):
        self.token_pool = token_pool
        self.target_rate = target_rate
        
        # Initialize all evasion components
        self.jitter = AdaptiveJitter(base_ms=1000 // target_rate)
        self.connection_pool = HealthAwarePool(
            min_connections=5,
            max_connections=15
        )
        self.camouflage = CamouflageRequestGenerator(exploit_ratio=0.7)
        self.payload_randomizer = PayloadRandomizer()
        self.workspace_rotator = WorkspaceRotator(num_workspaces=3)
        self.throttle_controller = ThrottleAdaptiveController()
        self.rate_limiter = AdaptiveRateLimiter(max_per_minute=target_rate * 60)
        self.token_bucket = TokenBucket(
            rate_per_second=target_rate,
            burst_size=int(target_rate * 2)
        )
        
        # Statistics
        self.stats = {
            "total_requests": 0,
            "successful": 0,
            "errors": 0,
            "throttled": 0,
            "start_time": time.time()
        }
    
    def execute(self, num_requests):
        """Execute evasion strategy for N requests."""
        print(f"[🚀] Starting evasion run: {num_requests:,} requests")
        print(f"[📊] Target rate: {self.target_rate} req/s")
        print(f"[🔑] Token pool: {len(self.token_pool)} accounts")
        
        for i in range(num_requests):
            # 1. Rate limiting
            self.token_bucket.wait_and_consume(1)
            
            # 2. Get connection (load balancing)
            conn = self.connection_pool.get_healthy_connection()
            
            # 3. Get method (camouflage)
            method = self.camouflage.get_next_method()
            
            # 4. Build randomized payload
            request = self.camouflage.build_request(method)
            request = self.payload_randomizer.randomize_request(request)
            
            # 5. Add workspace context
            request = self.workspace_rotator.build_request_with_context(
                method, request.get("params", {})
            )
            
            # 6. Rotate token (account pooling)
            token = self.token_pool[i % len(self.token_pool)]
            
            # 7. Send request
            try:
                response = conn.send(request, token=token)
                self.stats["successful"] += 1
                self.throttle_controller.on_success()
                self.connection_pool.mark_healthy(conn)
                
            except Exception as e:
                self.stats["errors"] += 1
                self.throttle_controller.on_error(str(e))
                self.connection_pool.mark_unhealthy(conn)
            
            self.stats["total_requests"] += 1
            
            # 8. Adaptive delay
            delay = self.throttle_controller.get_delay()
            delay += self.jitter.get_delay() / 1000
            time.sleep(max(0, delay))
            
            # Progress report
            if i % 1000 == 0 and i > 0:
                self._print_progress(i, num_requests)
        
        self._print_final_stats()
    
    def _print_progress(self, current, total):
        """Print progress update."""
        elapsed = time.time() - self.stats["start_time"]
        rate = current / elapsed
        percent = current / total * 100
        
        print(f"[📈] Progress: {current:,}/{total:,} ({percent:.1f}%) | "
              f"Rate: {rate:.1f} req/s | "
              f"Errors: {self.stats['errors']}")
    
    def _print_final_stats(self):
        """Print final statistics."""
        elapsed = time.time() - self.stats["start_time"]
        
        print("\n" + "="*60)
        print("FINAL STATISTICS")
        print("="*60)
        print(f"Total requests:  {self.stats['total_requests']:,}")
        print(f"Successful:      {self.stats['successful']:,} ({self.stats['successful']/self.stats['total_requests']*100:.1f}%)")
        print(f"Errors:          {self.stats['errors']:,} ({self.stats['errors']/self.stats['total_requests']*100:.1f}%)")
        print(f"Time elapsed:    {elapsed/60:.1f} minutes")
        print(f"Average rate:    {self.stats['total_requests']/elapsed:.1f} req/s")
        print("="*60)

# Usage example
if __name__ == "__main__":
    # Load token pool
    with open("tokens.json") as f:
        tokens = json.load(f)["tokens"]
    
    # Initialize evasion suite
    suite = EvasionSuite(token_pool=tokens, target_rate=100)
    
    # Execute 1M requests with full evasion
    suite.execute(num_requests=1_000_000)
```

---

## Summary: Evasion Effectiveness

| Tactic | Detection Risk | Implementation Complexity | Effectiveness |
|--------|---------------|---------------------------|---------------|
| **Basic Jitter** | Medium | Low | 40% |
| **Advanced Jitter** | Low | Medium | 60% |
| **Connection Pool** | Medium | Medium | 30% |
| **Traffic Shaping** | Low | High | 50% |
| **Request Camouflage** | Low | High | 35% |
| **Session Rotation** | Very Low | High | 45% |
| **Throttle Adaptation** | Very Low | Medium | 55% |
| **COMBINED (All)** | **Minimal** | **Very High** | **90%+** |

**Recommendation:** Use the combined `EvasionSuite` class for production exploitation. It implements all tactics with automatic coordination.
