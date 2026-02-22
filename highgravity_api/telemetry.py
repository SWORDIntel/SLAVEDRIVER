"""Telemetry capture and analysis for all traffic."""

import json
import time
import struct
import socket
import threading
from typing import Dict, List, Optional, Any, Callable, Iterator
from dataclasses import dataclass, field
from datetime import datetime
from queue import Queue
from enum import Enum
import csv
import io


class EventType(Enum):
    """Types of telemetry events."""
    REQUEST_SENT = 'request_sent'
    RESPONSE_RECEIVED = 'response_received'
    LSP_HOP = 'lsp_hop'
    GRPC_HOP = 'grpc_hop'
    BACKEND_HOP = 'backend_hop'
    THROTTLE_DETECTED = 'throttle_detected'
    ERROR = 'error'
    CONNECTION_CREATED = 'connection_created'
    CONNECTION_CLOSED = 'connection_closed'
    EVASION_APPLIED = 'evasion_applied'


@dataclass
class TelemetryEvent:
    """Single telemetry event."""
    event_id: str
    timestamp: float
    event_type: EventType
    method: Optional[str] = None
    params: Optional[Dict] = None
    response: Optional[Dict] = None
    latency_ms: float = 0.0
    connection_id: Optional[str] = None
    workspace_id: Optional[str] = None
    session_fingerprint: Optional[str] = None
    evasion_tactics: List[str] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'event_id': self.event_id,
            'timestamp': self.timestamp,
            'datetime': datetime.fromtimestamp(self.timestamp).isoformat(),
            'event_type': self.event_type.value,
            'method': self.method,
            'params': self.params,
            'response': self.response,
            'latency_ms': self.latency_ms,
            'connection_id': self.connection_id,
            'workspace_id': self.workspace_id,
            'session_fingerprint': self.session_fingerprint,
            'evasion_tactics': self.evasion_tactics,
            'metadata': self.metadata,
        }
    
    def to_json(self) -> str:
        return json.dumps(self.to_dict())


@dataclass
class TrafficStats:
    """Aggregated traffic statistics."""
    request_count: int = 0
    response_count: int = 0
    error_count: int = 0
    throttle_count: int = 0
    total_latency_ms: float = 0.0
    avg_latency_ms: float = 0.0
    min_latency_ms: float = float('inf')
    max_latency_ms: float = 0.0
    lsp_to_grpc_ratio: float = 0.0
    requests_per_minute: float = 0.0
    start_time: float = field(default_factory=time.time)
    
    def update(self, latency_ms: float, is_error: bool = False, 
               is_throttle: bool = False) -> None:
        self.request_count += 1
        if not is_error:
            self.response_count += 1
            self.total_latency_ms += latency_ms
            self.avg_latency_ms = self.total_latency_ms / self.response_count
            self.min_latency_ms = min(self.min_latency_ms, latency_ms)
            self.max_latency_ms = max(self.max_latency_ms, latency_ms)
        else:
            self.error_count += 1
        
        if is_throttle:
            self.throttle_count += 1
        
        # Update rate
        elapsed_minutes = (time.time() - self.start_time) / 60.0
        if elapsed_minutes > 0:
            self.requests_per_minute = self.request_count / elapsed_minutes


class TelemetrySystem:
    """Comprehensive telemetry capture and analysis."""
    
    def __init__(self, config: Optional[Dict] = None):
        config = config or {}
        self.enabled = config.get('enabled', True)
        self.capture_payloads = config.get('capture_payloads', True)
        self.capture_headers = config.get('capture_headers', False)
        self.max_events_in_memory = config.get('max_events_in_memory', 10000)
        self.flush_interval_seconds = config.get('flush_interval_seconds', 60)
        self.capture_file = config.get('capture_file')
        
        self._events: List[TelemetryEvent] = []
        self._stats = TrafficStats()
        self._lock = threading.Lock()
        self._event_queue: Queue = Queue()
        self._callbacks: List[Callable[[TelemetryEvent], None]] = []
        self._running = False
        self._flush_thread: Optional[threading.Thread] = None
        self._event_counter = 0
        
        # Method-specific stats
        self._method_stats: Dict[str, Dict] = {}
        
        # Time-series data
        self._time_series: List[Dict] = []
        self._last_time_series_update = time.time()
    
    def start(self) -> None:
        """Start telemetry capture."""
        self._running = True
        self._flush_thread = threading.Thread(target=self._flush_loop, daemon=True)
        self._flush_thread.start()
    
    def stop(self) -> None:
        """Stop telemetry capture and flush remaining events."""
        self._running = False
        if self._flush_thread:
            self._flush_thread.join(timeout=5.0)
        self._flush_events()
    
    def _flush_loop(self) -> None:
        """Background loop to periodically flush events."""
        while self._running:
            time.sleep(self.flush_interval_seconds)
            self._flush_events()
            self._update_time_series()
    
    def _flush_events(self) -> None:
        """Flush events to file if configured."""
        if not self.capture_file:
            return
        
        with self._lock:
            events_to_flush = self._events.copy()
            self._events = []
        
        if events_to_flush:
            try:
                with open(self.capture_file, 'a') as f:
                    for event in events_to_flush:
                        f.write(event.to_json() + '\n')
            except Exception:
                pass
    
    def _update_time_series(self) -> None:
        """Update time-series statistics."""
        now = time.time()
        if now - self._last_time_series_update >= 60:  # Every minute
            with self._lock:
                self._time_series.append({
                    'timestamp': now,
                    'requests_per_minute': self._stats.requests_per_minute,
                    'avg_latency_ms': self._stats.avg_latency_ms,
                    'error_rate': self._stats.error_count / max(1, self._stats.request_count),
                    'throttle_rate': self._stats.throttle_count / max(1, self._stats.request_count),
                })
                # Keep last 24 hours
                cutoff = now - (24 * 3600)
                self._time_series = [ts for ts in self._time_series if ts['timestamp'] > cutoff]
            self._last_time_series_update = now
    
    def _generate_event_id(self) -> str:
        """Generate unique event ID."""
        self._event_counter += 1
        return f"evt_{int(time.time())}_{self._event_counter}"
    
    def capture_event(self, event_type: EventType, method: Optional[str] = None,
                      params: Optional[Dict] = None, response: Optional[Dict] = None,
                      latency_ms: float = 0.0, connection_id: Optional[str] = None,
                      workspace_id: Optional[str] = None,
                      session_fingerprint: Optional[str] = None,
                      evasion_tactics: Optional[List[str]] = None,
                      metadata: Optional[Dict] = None) -> TelemetryEvent:
        """Capture a telemetry event."""
        if not self.enabled:
            return None
        
        event = TelemetryEvent(
            event_id=self._generate_event_id(),
            timestamp=time.time(),
            event_type=event_type,
            method=method,
            params=params if self.capture_payloads else None,
            response=response if self.capture_payloads else None,
            latency_ms=latency_ms,
            connection_id=connection_id,
            workspace_id=workspace_id,
            session_fingerprint=session_fingerprint,
            evasion_tactics=evasion_tactics or [],
            metadata=metadata or {}
        )
        
        with self._lock:
            self._events.append(event)
            # Trim if too many
            if len(self._events) > self.max_events_in_memory:
                self._events = self._events[-self.max_events_in_memory:]
            
            # Update stats
            is_error = event_type == EventType.ERROR
            is_throttle = event_type == EventType.THROTTLE_DETECTED
            self._stats.update(latency_ms, is_error, is_throttle)
            
            # Update method stats
            if method:
                if method not in self._method_stats:
                    self._method_stats[method] = {
                        'count': 0, 'total_latency': 0, 'errors': 0
                    }
                self._method_stats[method]['count'] += 1
                self._method_stats[method]['total_latency'] += latency_ms
                if is_error:
                    self._method_stats[method]['errors'] += 1
        
        # Notify callbacks
        for callback in self._callbacks:
            try:
                callback(event)
            except Exception:
                pass
        
        return event
    
    def capture_request(self, method: str, params: Dict,
                        connection_id: Optional[str] = None,
                        evasion_tactics: Optional[List[str]] = None) -> TelemetryEvent:
        """Capture request sent event."""
        return self.capture_event(
            event_type=EventType.REQUEST_SENT,
            method=method,
            params=params,
            connection_id=connection_id,
            evasion_tactics=evasion_tactics
        )
    
    def capture_response(self, method: str, response: Dict,
                         latency_ms: float,
                         connection_id: Optional[str] = None) -> TelemetryEvent:
        """Capture response received event."""
        return self.capture_event(
            event_type=EventType.RESPONSE_RECEIVED,
            method=method,
            response=response,
            latency_ms=latency_ms,
            connection_id=connection_id
        )
    
    def capture_error(self, method: str, error: str,
                      connection_id: Optional[str] = None) -> TelemetryEvent:
        """Capture error event."""
        return self.capture_event(
            event_type=EventType.ERROR,
            method=method,
            metadata={'error': error},
            connection_id=connection_id
        )
    
    def capture_throttle(self, method: str,
                         connection_id: Optional[str] = None) -> TelemetryEvent:
        """Capture throttle detected event."""
        return self.capture_event(
            event_type=EventType.THROTTLE_DETECTED,
            method=method,
            connection_id=connection_id
        )
    
    def add_callback(self, callback: Callable[[TelemetryEvent], None]) -> None:
        """Add callback for real-time event notification."""
        self._callbacks.append(callback)
    
    def remove_callback(self, callback: Callable[[TelemetryEvent], None]) -> None:
        """Remove callback."""
        if callback in self._callbacks:
            self._callbacks.remove(callback)
    
    def stream_events(self, filter_types: Optional[List[EventType]] = None) -> Iterator[TelemetryEvent]:
        """Stream events in real-time."""
        event_queue: Queue = Queue()
        
        def callback(event):
            if filter_types is None or event.event_type in filter_types:
                event_queue.put(event)
        
        self.add_callback(callback)
        
        try:
            while self._running:
                try:
                    event = event_queue.get(timeout=1.0)
                    yield event
                except Exception:
                    continue
        finally:
            self.remove_callback(callback)
    
    def get_stats(self) -> Dict[str, Any]:
        """Get current traffic statistics."""
        with self._lock:
            stats = {
                'requests': self._stats.request_count,
                'responses': self._stats.response_count,
                'errors': self._stats.error_count,
                'throttles': self._stats.throttle_count,
                'error_rate': self._stats.error_count / max(1, self._stats.request_count),
                'throttle_rate': self._stats.throttle_count / max(1, self._stats.request_count),
                'avg_latency_ms': self._stats.avg_latency_ms,
                'min_latency_ms': self._stats.min_latency_ms if self._stats.min_latency_ms != float('inf') else 0,
                'max_latency_ms': self._stats.max_latency_ms,
                'requests_per_minute': self._stats.requests_per_minute,
                'lsp_to_grpc_ratio': self._stats.lsp_to_grpc_ratio,
                'uptime_seconds': time.time() - self._stats.start_time,
            }
            
            # Method breakdown
            method_stats = {}
            for method, data in self._method_stats.items():
                method_stats[method] = {
                    'count': data['count'],
                    'avg_latency_ms': data['total_latency'] / max(1, data['count']),
                    'error_rate': data['errors'] / max(1, data['count']),
                }
            stats['method_breakdown'] = method_stats
            
            return stats
    
    def get_time_series(self, hours: int = 24) -> List[Dict]:
        """Get time-series data."""
        cutoff = time.time() - (hours * 3600)
        with self._lock:
            return [ts for ts in self._time_series if ts['timestamp'] > cutoff]
    
    def get_events(self, event_type: Optional[EventType] = None,
                   method: Optional[str] = None,
                   limit: int = 1000) -> List[TelemetryEvent]:
        """Get filtered events."""
        with self._lock:
            events = self._events.copy()
        
        if event_type:
            events = [e for e in events if e.event_type == event_type]
        if method:
            events = [e for e in events if e.method == method]
        
        return events[-limit:]
    
    def export_json(self, filepath: str, hours: int = 24) -> None:
        """Export events to JSON file."""
        cutoff = time.time() - (hours * 3600)
        with self._lock:
            events = [e.to_dict() for e in self._events if e.timestamp > cutoff]
        
        with open(filepath, 'w') as f:
            json.dump({
                'export_time': datetime.now().isoformat(),
                'hours_covered': hours,
                'stats': self.get_stats(),
                'events': events,
            }, f, indent=2)
    
    def export_csv(self, filepath: str, hours: int = 24) -> None:
        """Export events to CSV file."""
        cutoff = time.time() - (hours * 3600)
        with self._lock:
            events = [e for e in self._events if e.timestamp > cutoff]
        
        with open(filepath, 'w', newline='') as f:
            writer = csv.writer(f)
            writer.writerow([
                'timestamp', 'event_type', 'method', 'latency_ms',
                'connection_id', 'workspace_id'
            ])
            for e in events:
                writer.writerow([
                    datetime.fromtimestamp(e.timestamp).isoformat(),
                    e.event_type.value,
                    e.method,
                    e.latency_ms,
                    e.connection_id,
                    e.workspace_id
                ])
    
    def get_summary(self) -> str:
        """Get human-readable summary."""
        stats = self.get_stats()
        
        lines = [
            "=== Telemetry Summary ===",
            f"Requests: {stats['requests']}",
            f"Responses: {stats['responses']}",
            f"Errors: {stats['errors']} ({stats['error_rate']*100:.1f}%)",
            f"Throttles: {stats['throttles']} ({stats['throttle_rate']*100:.1f}%)",
            f"Avg Latency: {stats['avg_latency_ms']:.1f}ms",
            f"Rate: {stats['requests_per_minute']:.1f} req/min",
            f"Uptime: {stats['uptime_seconds']:.0f}s",
        ]
        
        return '\n'.join(lines)
