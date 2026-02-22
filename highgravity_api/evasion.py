"""Evasion tactics implementation for rate limit bypass."""

import random
import statistics
import time
import threading
from typing import List, Dict, Optional, Any, Callable
from dataclasses import dataclass, field
from enum import Enum


class JitterType(Enum):
    """Types of jitter strategies."""
    GAUSSIAN = 'gaussian'
    POISSON = 'poisson'
    ADAPTIVE = 'adaptive'
    CIRCADIAN = 'circadian'


@dataclass
class RequestContext:
    """Context for a single request."""
    method: str
    params: Dict[str, Any]
    workspace_id: Optional[str] = None
    session_fingerprint: Optional[str] = None
    timestamp: float = field(default_factory=time.time)


class AdaptiveJitter:
    """Adaptive jitter based on response times."""
    
    def __init__(self, base_ms: int = 100, window_size: int = 10):
        self.base_ms = base_ms
        self.window_size = window_size
        self.response_times: List[float] = []
        self._lock = threading.Lock()
        
    def add_response_time(self, duration_ms: float) -> None:
        """Add a response time measurement."""
        with self._lock:
            self.response_times.append(duration_ms)
            if len(self.response_times) > self.window_size:
                self.response_times.pop(0)
    
    def get_delay(self) -> float:
        """Get next delay in milliseconds."""
        with self._lock:
            if not self.response_times:
                return random.uniform(self.base_ms * 0.8, self.base_ms * 1.2)
            
            avg_response = statistics.mean(self.response_times)
            
            # Adjust multiplier based on response time
            if avg_response > 200:
                multiplier = 1.5
            elif avg_response > 100:
                multiplier = 1.0
            else:
                multiplier = 0.8
            
            mean = self.base_ms * multiplier
            return random.gauss(mean, mean * 0.2)


class PoissonJitter:
    """Poisson process jitter for natural-looking patterns."""
    
    def __init__(self, lambda_param: float = 0.1):
        self.lambda_param = lambda_param
        
    def get_delay(self) -> float:
        """Get next delay using exponential distribution."""
        return random.expovariate(self.lambda_param) * 1000  # Convert to ms


class CircadianJitter:
    """Circadian rhythm-based jitter to mimic human patterns."""
    
    def __init__(self, base_ms: int = 100):
        self.base_ms = base_ms
        self.peak_hours = list(range(9, 18))  # 9 AM - 6 PM
        
    def get_delay(self) -> float:
        """Get delay based on time of day."""
        hour = time.localtime().tm_hour
        
        if hour in self.peak_hours:
            # Business hours - faster, more consistent
            return random.gauss(self.base_ms, self.base_ms * 0.15)
        else:
            # Off hours - slower, more variable
            return random.gauss(self.base_ms * 1.5, self.base_ms * 0.4)


class HealthAwarePool:
    """Connection pool with health monitoring."""
    
    def __init__(self, min_connections: int = 5, max_connections: int = 20):
        self.min_connections = min_connections
        self.max_connections = max_connections
        self.connections: List[Any] = []
        self.health_status: Dict[str, Dict] = {}
        self._lock = threading.Lock()
        self._round_robin = 0
        
        # Initialize minimum connections
        for _ in range(min_connections):
            self._add_connection()
    
    def _add_connection(self) -> Optional[Any]:
        """Add a new connection."""
        # Placeholder - actual implementation depends on connection type
        conn_id = f"conn_{len(self.connections)}"
        self.connections.append(conn_id)
        self.health_status[conn_id] = {
            'healthy': True,
            'last_used': time.time(),
            'error_count': 0,
            'success_count': 0
        }
        return conn_id
    
    def mark_healthy(self, conn_id: str) -> None:
        """Mark connection as healthy."""
        with self._lock:
            if conn_id in self.health_status:
                self.health_status[conn_id]['success_count'] += 1
                self.health_status[conn_id]['healthy'] = True
    
    def mark_unhealthy(self, conn_id: str, error: str = '') -> None:
        """Mark connection as unhealthy."""
        with self._lock:
            if conn_id in self.health_status:
                self.health_status[conn_id]['error_count'] += 1
                if self.health_status[conn_id]['error_count'] > 5:
                    self.health_status[conn_id]['healthy'] = False
    
    def get_connection(self, strategy: str = 'weighted_round_robin') -> Optional[Any]:
        """Get a connection using specified strategy."""
        with self._lock:
            healthy = [c for c in self.connections 
                      if self.health_status.get(c, {}).get('healthy', False)]
            
            if not healthy:
                return None
            
            if strategy == 'round_robin':
                idx = self._round_robin % len(healthy)
                self._round_robin = (self._round_robin + 1) % len(healthy)
                return healthy[idx]
            
            elif strategy == 'weighted_round_robin':
                # Weight by success rate
                weights = []
                for c in healthy:
                    status = self.health_status.get(c, {})
                    total = status.get('success_count', 0) + status.get('error_count', 0)
                    if total == 0:
                        weight = 1.0
                    else:
                        weight = status.get('success_count', 0) / total
                    weights.append(weight)
                
                return random.choices(healthy, weights=weights)[0]
            
            else:  # least_loaded
                return min(healthy, key=lambda c: self.health_status.get(c, {}).get('error_count', 0))


class TrafficShaper:
    """Traffic shaping with burst patterns."""
    
    def __init__(self, burst_size: int = 10, burst_interval: float = 1.0,
                 base_rate_per_second: int = 100):
        self.burst_size = burst_size
        self.burst_interval = burst_interval
        self.base_rate = base_rate_per_second
        self._burst_count = 0
        self._last_burst = 0
        self._tokens = burst_size
        self._last_token_update = time.time()
        self._lock = threading.Lock()
        
    def can_send(self) -> bool:
        """Check if request can be sent under current shaping rules."""
        with self._lock:
            now = time.time()
            
            # Token bucket refill
            elapsed = now - self._last_token_update
            refill = int(elapsed * self.base_rate)
            self._tokens = min(self.burst_size, self._tokens + refill)
            self._last_token_update = now
            
            if self._tokens > 0:
                self._tokens -= 1
                return True
            
            return False
    
    def get_wait_time(self) -> float:
        """Get time to wait before next request can be sent."""
        with self._lock:
            if self._tokens > 0:
                return 0.0
            return 1.0 / self.base_rate
    
    def natural_burst_delay(self) -> float:
        """Generate natural burst pattern delay."""
        with self._lock:
            self._burst_count += 1
            
            if self._burst_count >= self.burst_size:
                # Long pause between bursts
                self._burst_count = 0
                return random.gauss(self.burst_interval, self.burst_interval * 0.2)
            else:
                # Short intra-burst delay
                return random.expovariate(self.base_rate)


class RequestCamouflage:
    """Camouflage requests to look like legitimate traffic."""
    
    LEGITIMATE_METHODS = [
        'textDocument/didOpen',
        'textDocument/didChange',
        'textDocument/didClose',
        'workspace/didChangeWatchedFiles',
        'window/logMessage',
    ]
    
    EXPLOIT_METHODS = [
        'textDocument/completion',
        'textDocument/inlineCompletion',
    ]
    
    def __init__(self, exploit_ratio: float = 0.7):
        self.exploit_ratio = exploit_ratio
        self._request_count = 0
        
    def should_send_legitimate(self) -> bool:
        """Determine if next request should be legitimate camouflage."""
        self._request_count += 1
        exploit_threshold = int(1 / (1 - self.exploit_ratio))
        return self._request_count % exploit_threshold == 0
    
    def get_legitimate_request(self) -> tuple:
        """Generate a legitimate-looking request."""
        method = random.choice(self.LEGITIMATE_METHODS)
        
        if method == 'textDocument/didOpen':
            params = {
                'textDocument': {
                    'uri': f'file:///workspace/src/{self._random_filename()}',
                    'languageId': random.choice(['python', 'javascript', 'typescript']),
                    'version': 1,
                    'text': self._random_code_snippet()
                }
            }
        else:
            params = {}
        
        return method, params
    
    def _random_filename(self) -> str:
        """Generate random filename."""
        names = ['main', 'index', 'utils', 'helpers', 'config', 'api', 'models']
        exts = ['py', 'js', 'ts', 'go', 'rs']
        return f"{random.choice(names)}.{random.choice(exts)}"
    
    def _random_code_snippet(self) -> str:
        """Generate random code snippet."""
        snippets = [
            'def main():\\n    pass',
            'import os\\nimport sys',
            'const x = 1;',
            'function helper() { return null; }',
            '# TODO: implement',
        ]
        return random.choice(snippets)
    
    def randomize_payload(self, method: str, params: Dict) -> Dict:
        """Randomize payload to avoid pattern detection."""
        randomized = params.copy()
        
        # Add random position variation for completion requests
        if 'position' in randomized:
            pos = randomized['position']
            if 'character' in pos:
                pos['character'] = max(0, pos['character'] + random.randint(-3, 3))
        
        # Add random delay metadata
        randomized['_meta'] = {
            'timestamp': time.time(),
            'nonce': random.randint(1000, 9999)
        }
        
        return randomized


class SessionRotator:
    """Rotate sessions and contexts to avoid detection."""
    
    def __init__(self, num_workspaces: int = 5, rotation_interval: int = 300):
        self.num_workspaces = num_workspaces
        self.rotation_interval = rotation_interval
        self.workspaces = [f"workspace_{i}_{random.randint(1000, 9999)}" 
                          for i in range(num_workspaces)]
        self.current_workspace = 0
        self._last_rotation = time.time()
        self._lock = threading.Lock()
        
    def get_workspace(self) -> str:
        """Get current workspace ID."""
        with self._lock:
            now = time.time()
            if now - self._last_rotation > self.rotation_interval:
                self.current_workspace = (self.current_workspace + 1) % self.num_workspaces
                self._last_rotation = now
            return self.workspaces[self.current_workspace]
    
    def rotate_now(self) -> str:
        """Force immediate rotation."""
        with self._lock:
            self.current_workspace = (self.current_workspace + 1) % self.num_workspaces
            self._last_rotation = time.time()
            return self.workspaces[self.current_workspace]
    
    def get_session_fingerprint(self) -> str:
        """Generate random session fingerprint."""
        import uuid
        return str(uuid.uuid4())[:16]


class ThrottleAdaptiveController:
    """Adapt rate based on throttle detection."""
    
    def __init__(self, base_rate: int = 100, min_rate: int = 10, max_rate: int = 500):
        self.current_rate = base_rate
        self.min_rate = min_rate
        self.max_rate = max_rate
        self._throttle_count = 0
        self._lock = threading.Lock()
        
    def report_throttle(self) -> None:
        """Report that a throttle was detected."""
        with self._lock:
            self._throttle_count += 1
            # Exponential backoff
            self.current_rate = max(self.min_rate, self.current_rate * 0.8)
    
    def report_success(self) -> None:
        """Report successful request."""
        with self._lock:
            if self._throttle_count > 0:
                self._throttle_count -= 1
            # Gradual recovery
            self.current_rate = min(self.max_rate, self.current_rate * 1.05)
    
    def get_current_rate(self) -> int:
        """Get current recommended rate."""
        with self._lock:
            return int(self.current_rate)
    
    def get_wait_time(self) -> float:
        """Get recommended wait time between requests."""
        with self._lock:
            if self.current_rate == 0:
                return 1.0
            return 1.0 / self.current_rate


class EvasionEngine:
    """Main evasion engine combining all tactics."""
    
    def __init__(self, config: Optional[Dict] = None):
        config = config or {}
        
        # Initialize jitter
        jitter_type = config.get('jitter_type', 'adaptive')
        jitter_base = config.get('jitter_base_ms', 100)
        
        if jitter_type == 'gaussian':
            self.jitter = AdaptiveJitter(base_ms=jitter_base, window_size=10)
        elif jitter_type == 'poisson':
            self.jitter = PoissonJitter(lambda_param=0.1)
        elif jitter_type == 'circadian':
            self.jitter = CircadianJitter(base_ms=jitter_base)
        else:  # adaptive
            self.jitter = AdaptiveJitter(base_ms=jitter_base, window_size=10)
        
        # Initialize connection pool
        self.connection_pool = HealthAwarePool(
            min_connections=config.get('connection_pool_min', 5),
            max_connections=config.get('connection_pool_max', 20)
        )
        
        # Initialize traffic shaper
        self.traffic_shaper = TrafficShaper(
            burst_size=config.get('burst_size', 10),
            burst_interval=config.get('burst_interval', 1.0),
            base_rate_per_second=config.get('base_rate_per_second', 100)
        )
        
        # Initialize camouflage
        self.camouflage = RequestCamouflage(
            exploit_ratio=config.get('legitimate_ratio', 0.7)
        )
        
        # Initialize session rotator
        self.session_rotator = SessionRotator(
            num_workspaces=config.get('workspace_count', 5),
            rotation_interval=config.get('rotation_interval_seconds', 300)
        )
        
        # Initialize throttle controller
        self.throttle_controller = ThrottleAdaptiveController(
            base_rate=config.get('base_rate_per_second', 100)
        )
        
        self._enabled = {
            'jitter': config.get('jitter_enabled', True),
            'load_balance': config.get('load_balance_enabled', True),
            'traffic_shaping': config.get('traffic_shaping_enabled', True),
            'camouflage': config.get('camouflage_enabled', True),
            'session_rotation': config.get('session_rotation_enabled', True),
        }
    
    def prepare_request(self, method: str, params: Dict) -> tuple:
        """Prepare a request with all evasion tactics applied."""
        context = RequestContext(method=method, params=params)
        
        # Apply session rotation
        if self._enabled['session_rotation']:
            context.workspace_id = self.session_rotator.get_workspace()
            context.session_fingerprint = self.session_rotator.get_session_fingerprint()
            params['_workspace'] = context.workspace_id
            params['_session'] = context.session_fingerprint
        
        # Apply camouflage
        if self._enabled['camouflage']:
            if self.camouflage.should_send_legitimate():
                method, params = self.camouflage.get_legitimate_request()
            else:
                params = self.camouflage.randomize_payload(method, params)
        
        # Wait for traffic shaping
        if self._enabled['traffic_shaping']:
            if not self.traffic_shaper.can_send():
                wait_time = self.traffic_shaper.get_wait_time()
                time.sleep(wait_time)
        
        # Add jitter delay
        if self._enabled['jitter']:
            delay_ms = self.jitter.get_delay()
            time.sleep(delay_ms / 1000.0)
        
        # Get connection from pool
        if self._enabled['load_balance']:
            conn = self.connection_pool.get_connection()
            # Return connection info that caller can use
            params['_connection_id'] = conn
        
        return method, params, context
    
    def report_response(self, context: RequestContext, response_time_ms: float,
                       throttled: bool = False) -> None:
        """Report response for adaptive tuning."""
        # Update jitter with response time
        if isinstance(self.jitter, AdaptiveJitter):
            self.jitter.add_response_time(response_time_ms)
        
        # Update throttle controller
        if throttled:
            self.throttle_controller.report_throttle()
        else:
            self.throttle_controller.report_success()
    
    def enable_all(self) -> None:
        """Enable all evasion tactics."""
        for key in self._enabled:
            self._enabled[key] = True
    
    def disable_all(self) -> None:
        """Disable all evasion tactics."""
        for key in self._enabled:
            self._enabled[key] = False
    
    def get_status(self) -> Dict[str, Any]:
        """Get current evasion engine status."""
        return {
            'tactics_enabled': self._enabled.copy(),
            'current_rate': self.throttle_controller.get_current_rate(),
            'current_workspace': self.session_rotator.get_workspace(),
            'connection_pool_size': len(self.connection_pool.connections),
            'healthy_connections': sum(
                1 for c in self.connection_pool.connections
                if self.connection_pool.health_status.get(c, {}).get('healthy', False)
            ),
        }
