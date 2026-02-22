"""Rate limit monitoring and quota tracking."""

import json
import time
import threading
from typing import Dict, List, Optional, Any, Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from collections import deque


@dataclass
class LimitStatus:
    """Current rate limit status."""
    remaining: int = -1
    total: int = 16384  # Default daily limit
    used: int = 0
    reset_at: Optional[float] = None
    tier: str = 'unknown'
    quota_type: str = 'daily'
    
    @property
    def percent_used(self) -> float:
        if self.total <= 0:
            return 0.0
        return (self.used / self.total) * 100
    
    @property
    def percent_remaining(self) -> float:
        return 100 - self.percent_used
    
    @property
    def is_exhausted(self) -> bool:
        return self.remaining == 0
    
    @property
    def time_until_reset(self) -> float:
        if self.reset_at is None:
            return 0.0
        return max(0, self.reset_at - time.time())
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'remaining': self.remaining,
            'total': self.total,
            'used': self.used,
            'percent_used': self.percent_used,
            'percent_remaining': self.percent_remaining,
            'reset_at': datetime.fromtimestamp(self.reset_at).isoformat() if self.reset_at else None,
            'time_until_reset_seconds': self.time_until_reset,
            'is_exhausted': self.is_exhausted,
            'tier': self.tier,
            'quota_type': self.quota_type,
        }


class LimitMonitor:
    """Monitor rate limits and predict exhaustion."""
    
    def __init__(self, config: Optional[Dict] = None):
        config = config or {}
        self.enabled = config.get('enabled', True)
        self.check_interval_seconds = config.get('check_interval_seconds', 5)
        self.warning_threshold_percent = config.get('warning_threshold_percent', 80.0)
        self.predict_exhaustion = config.get('predict_exhaustion', True)
        
        self._status = LimitStatus()
        self._history: deque = deque(maxlen=1000)
        self._usage_rate_history: deque = deque(maxlen=100)
        self._callbacks: Dict[str, List[Callable]] = {
            'warning': [],
            'exhausted': [],
            'reset': [],
        }
        self._lock = threading.Lock()
        self._running = False
        self._monitor_thread: Optional[threading.Thread] = None
        self._last_check = 0
        
        # Prediction data
        self._prediction: Optional[Dict] = None
    
    def start(self, check_func: Callable[[], LimitStatus]) -> None:
        """Start limit monitoring."""
        self._running = True
        self._monitor_thread = threading.Thread(
            target=self._monitor_loop,
            args=(check_func,),
            daemon=True
        )
        self._monitor_thread.start()
    
    def stop(self) -> None:
        """Stop limit monitoring."""
        self._running = False
        if self._monitor_thread:
            self._monitor_thread.join(timeout=5.0)
    
    def _monitor_loop(self, check_func: Callable[[], LimitStatus]) -> None:
        """Background monitoring loop."""
        while self._running:
            try:
                status = check_func()
                self._update_status(status)
                
                # Check thresholds
                if status.percent_used >= self.warning_threshold_percent:
                    self._trigger_callbacks('warning', status)
                
                if status.is_exhausted:
                    self._trigger_callbacks('exhausted', status)
                
                # Update prediction
                if self.predict_exhaustion:
                    self._update_prediction()
                
            except Exception:
                pass
            
            time.sleep(self.check_interval_seconds)
    
    def _update_status(self, status: LimitStatus) -> None:
        """Update current status and history."""
        with self._lock:
            old_status = self._status
            self._status = status
            
            # Add to history
            self._history.append({
                'timestamp': time.time(),
                'status': status.to_dict(),
            })
            
            # Calculate usage rate
            if old_status.used > 0:
                usage_delta = status.used - old_status.used
                if usage_delta > 0:
                    self._usage_rate_history.append({
                        'timestamp': time.time(),
                        'rate_per_minute': usage_delta,
                    })
    
    def _update_prediction(self) -> None:
        """Update exhaustion prediction."""
        with self._lock:
            if len(self._usage_rate_history) < 5:
                return
            
            # Calculate average usage rate
            rates = [r['rate_per_minute'] for r in self._usage_rate_history]
            avg_rate = sum(rates) / len(rates)
            
            if avg_rate <= 0:
                return
            
            remaining = self._status.remaining
            if remaining <= 0:
                return
            
            # Predict time until exhaustion
            minutes_until_exhaustion = remaining / avg_rate
            
            self._prediction = {
                'avg_rate_per_minute': avg_rate,
                'minutes_until_exhaustion': minutes_until_exhaustion,
                'exhaustion_timestamp': time.time() + (minutes_until_exhaustion * 60),
                'exhaustion_datetime': datetime.fromtimestamp(
                    time.time() + (minutes_until_exhaustion * 60)
                ).isoformat(),
                'confidence': min(1.0, len(rates) / 60),  # Higher confidence with more data
            }
    
    def _trigger_callbacks(self, event_type: str, status: LimitStatus) -> None:
        """Trigger registered callbacks."""
        for callback in self._callbacks.get(event_type, []):
            try:
                callback(status)
            except Exception:
                pass
    
    def on_limit_warning(self, callback: Callable[[LimitStatus], None]) -> None:
        """Register callback for limit warning."""
        self._callbacks['warning'].append(callback)
    
    def on_limit_exhausted(self, callback: Callable[[LimitStatus], None]) -> None:
        """Register callback for limit exhausted."""
        self._callbacks['exhausted'].append(callback)
    
    def on_limit_reset(self, callback: Callable[[LimitStatus], None]) -> None:
        """Register callback for limit reset."""
        self._callbacks['reset'].append(callback)
    
    def check(self) -> LimitStatus:
        """Get current limit status."""
        with self._lock:
            return LimitStatus(
                remaining=self._status.remaining,
                total=self._status.total,
                used=self._status.used,
                reset_at=self._status.reset_at,
                tier=self._status.tier,
                quota_type=self._status.quota_type,
            )
    
    def get_usage_history(self, hours: int = 24) -> List[Dict]:
        """Get usage history for specified period."""
        cutoff = time.time() - (hours * 3600)
        with self._lock:
            return [h for h in self._history if h['timestamp'] > cutoff]
    
    def predict_exhaustion_time(self) -> Optional[Dict]:
        """Get exhaustion prediction."""
        with self._lock:
            return self._prediction
    
    def get_stats(self) -> Dict[str, Any]:
        """Get monitoring statistics."""
        with self._lock:
            status = self._status.to_dict()
            
            # Calculate trends
            if len(self._history) >= 2:
                recent = list(self._history)[-10:]
                if len(recent) >= 2:
                    usage_trend = (recent[-1]['status']['used'] - recent[0]['status']['used']) / len(recent)
                else:
                    usage_trend = 0
            else:
                usage_trend = 0
            
            return {
                'current_status': status,
                'prediction': self._prediction,
                'usage_trend_per_check': usage_trend,
                'history_points': len(self._history),
                'monitoring_enabled': self.enabled,
                'warning_threshold': self.warning_threshold_percent,
            }
    
    def get_summary(self) -> str:
        """Get human-readable summary."""
        status = self.check()
        
        lines = [
            "=== Rate Limit Status ===",
            f"Tier: {status.tier}",
            f"Quota: {status.used:,} / {status.total:,} ({status.percent_used:.1f}% used)",
            f"Remaining: {status.remaining:,}",
        ]
        
        if status.reset_at:
            hours, remainder = divmod(int(status.time_until_reset), 3600)
            minutes, seconds = divmod(remainder, 60)
            lines.append(f"Resets in: {hours}h {minutes}m {seconds}s")
        
        if self._prediction:
            pred = self._prediction
            lines.extend([
                "",
                "=== Prediction ===",
                f"Usage rate: {pred['avg_rate_per_minute']:.1f} req/min",
                f"Exhaustion in: {pred['minutes_until_exhaustion']:.1f} minutes",
                f"Confidence: {pred['confidence']*100:.0f}%",
            ])
        
        return '\n'.join(lines)
    
    def export_json(self, filepath: str, hours: int = 24) -> None:
        """Export monitoring data to JSON."""
        data = {
            'export_time': datetime.now().isoformat(),
            'hours_covered': hours,
            'current_status': self.check().to_dict(),
            'prediction': self._prediction,
            'history': self.get_usage_history(hours),
        }
        
        with open(filepath, 'w') as f:
            json.dump(data, f, indent=2)
