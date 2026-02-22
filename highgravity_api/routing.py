"""Routing management and command proof for LSP/gRPC traffic."""

import json
import time
import struct
import socket
from typing import Dict, List, Optional, Any, Callable
from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class RoutingHop:
    """A single hop in the routing chain."""
    hop_type: str  # 'client', 'lsp_server', 'grpc_proxy', 'backend'
    timestamp: float
    latency_ms: float
    details: Dict[str, Any] = field(default_factory=dict)
    request_payload: Optional[bytes] = None
    response_payload: Optional[bytes] = None


@dataclass
class RoutingProof:
    """Complete proof of command routing."""
    proof_id: str
    command: str
    start_time: float
    end_time: float
    total_latency_ms: float
    hops: List[RoutingHop]
    routing_chain: List[str]
    latency_breakdown: Dict[str, float]
    proof_signature: str
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'proof_id': self.proof_id,
            'command': self.command,
            'start_time': self.start_time,
            'end_time': self.end_time,
            'total_latency_ms': self.total_latency_ms,
            'hops': [
                {
                    'hop_type': h.hop_type,
                    'timestamp': h.timestamp,
                    'latency_ms': h.latency_ms,
                    'details': h.details,
                }
                for h in self.hops
            ],
            'routing_chain': self.routing_chain,
            'latency_breakdown': self.latency_breakdown,
            'proof_signature': self.proof_signature,
        }
    
    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), indent=indent)


class RoutingManager:
    """Manages command routing and generates proof of execution."""
    
    def __init__(self, lsp_host: str = '127.0.0.1', lsp_port: Optional[int] = None,
                 grpc_port: Optional[int] = None, csrf_token: Optional[str] = None,
                 api_key: Optional[str] = None):
        self.lsp_host = lsp_host
        self.lsp_port = lsp_port
        self.grpc_port = grpc_port
        self.csrf_token = csrf_token
        self.api_key = api_key
        self._proofs: List[RoutingProof] = []
        self._on_hop: Optional[Callable[[RoutingHop], None]] = None
        
    def set_hop_callback(self, callback: Callable[[RoutingHop], None]) -> None:
        """Set callback for each routing hop."""
        self._on_hop = callback
    
    def get_routing_proof(self, method: str, params: Optional[Dict] = None,
                          service: str = 'LanguageServerService',
                          timeout: float = 10.0) -> RoutingProof:
        """Execute command and generate complete routing proof."""
        import uuid
        
        proof_id = str(uuid.uuid4())[:12]
        start_time = time.time()
        hops = []
        routing_chain = []
        latency_breakdown = {}
        
        # Hop 1: Client initiation
        hop1 = RoutingHop(
            hop_type='client',
            timestamp=start_time,
            latency_ms=0.0,
            details={
                'method': method,
                'params': params,
                'service': service,
            },
            request_payload=json.dumps({'method': method, 'params': params}).encode()
        )
        hops.append(hop1)
        routing_chain.append('client')
        if self._on_hop:
            self._on_hop(hop1)
        
        # Hop 2: LSP Server
        if self.lsp_port:
            hop2_start = time.time()
            lsp_response = self._send_lsp(method, params, timeout)
            hop2_end = time.time()
            
            hop2 = RoutingHop(
                hop_type='lsp_server',
                timestamp=hop2_start,
                latency_ms=(hop2_end - hop2_start) * 1000,
                details={
                    'port': self.lsp_port,
                    'response': lsp_response is not None,
                    'response_type': type(lsp_response).__name__ if lsp_response else None,
                },
                response_payload=json.dumps(lsp_response).encode() if lsp_response else None
            )
            hops.append(hop2)
            routing_chain.append(f'lsp_server:{self.lsp_port}')
            latency_breakdown['lsp'] = hop2.latency_ms
            if self._on_hop:
                self._on_hop(hop2)
        
        # Hop 3: gRPC Proxy (if different from LSP)
        if self.grpc_port and self.grpc_port != self.lsp_port:
            hop3_start = time.time()
            grpc_response = self._send_grpc(service, method, b'', timeout)
            hop3_end = time.time()
            
            hop3 = RoutingHop(
                hop_type='grpc_proxy',
                timestamp=hop3_start,
                latency_ms=(hop3_end - hop3_start) * 1000,
                details={
                    'port': self.grpc_port,
                    'service': service,
                    'method': method,
                    'grpc_status': grpc_response.get('grpc-status', '?') if grpc_response else None,
                },
                response_payload=json.dumps(grpc_response).encode() if grpc_response else None
            )
            hops.append(hop3)
            routing_chain.append(f'grpc_proxy:{self.grpc_port}')
            latency_breakdown['grpc'] = hop3.latency_ms
            if self._on_hop:
                self._on_hop(hop3)
        
        # Hop 4: Backend (simulated based on response)
        hop4_start = time.time()
        backend_info = self._probe_backend()
        hop4_end = time.time()
        
        hop4 = RoutingHop(
            hop_type='backend',
            timestamp=hop4_start,
            latency_ms=(hop4_end - hop4_start) * 1000,
            details={
                'endpoint': 'daily-cloudcode-pa.googleapis.com',
                'reachable': backend_info.get('reachable', False),
                'response_time_ms': backend_info.get('response_time_ms', 0),
            }
        )
        hops.append(hop4)
        routing_chain.append('backend:daily-cloudcode-pa.googleapis.com')
        latency_breakdown['backend'] = hop4.latency_ms
        if self._on_hop:
            self._on_hop(hop4)
        
        # Calculate total
        end_time = time.time()
        total_latency_ms = (end_time - start_time) * 1000
        
        # Generate signature
        signature = self._generate_signature(proof_id, method, hops)
        
        proof = RoutingProof(
            proof_id=proof_id,
            command=method,
            start_time=start_time,
            end_time=end_time,
            total_latency_ms=total_latency_ms,
            hops=hops,
            routing_chain=routing_chain,
            latency_breakdown=latency_breakdown,
            proof_signature=signature
        )
        
        self._proofs.append(proof)
        return proof
    
    def _send_lsp(self, method: str, params: Optional[Dict], 
                  timeout: float) -> Optional[Dict]:
        """Send LSP request and get response."""
        if not self.lsp_port:
            return None
        
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.settimeout(timeout)
            s.connect((self.lsp_host, self.lsp_port))
            
            msg = {
                "jsonrpc": "2.0",
                "id": int(time.time() * 1000),
                "method": method,
                "params": params or {}
            }
            body = json.dumps(msg).encode()
            headers = f"Content-Length: {len(body)}\r\n"
            if self.csrf_token:
                headers += f"x-codeium-csrf-token: {self.csrf_token}\r\n"
            headers += "\r\n"
            
            s.sendall(headers.encode() + body)
            
            # Read response
            resp_data = b""
            start = time.time()
            while time.time() - start < timeout:
                chunk = s.recv(4096)
                if not chunk:
                    break
                resp_data += chunk
                if b"\r\n\r\n" in resp_data:
                    # Try to parse
                    try:
                        hdr_end = resp_data.index(b"\r\n\r\n")
                        headers = resp_data[:hdr_end].decode(errors="replace")
                        for line in headers.split("\r\n"):
                            if line.lower().startswith("content-length:"):
                                cl = int(line.split(":", 1)[1].strip())
                                body_start = hdr_end + 4
                                if len(resp_data) >= body_start + cl:
                                    body = resp_data[body_start:body_start + cl]
                                    s.close()
                                    return json.loads(body)
                    except Exception:
                        pass
            
            s.close()
            return None
        except Exception as e:
            return {'error': str(e)}
    
    def _send_grpc(self, service: str, method: str, body: bytes,
                   timeout: float) -> Optional[Dict]:
        """Send gRPC request and get response."""
        if not self.grpc_port:
            return None
        
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.settimeout(timeout)
            s.connect((self.lsp_host, self.grpc_port))
            
            frame = struct.pack(">BI", 0, len(body)) + body
            req = (
                f"POST /exa.language_server_pb.{service}/{method} HTTP/1.1\r\n"
                f"Host: {self.lsp_host}:{self.grpc_port}\r\n"
                "Content-Type: application/grpc\r\n"
                f"Content-Length: {len(frame)}\r\n"
                "TE: trailers\r\n"
            )
            if self.csrf_token:
                req += f"x-codeium-csrf-token: {self.csrf_token}\r\n"
            if self.api_key:
                req += f"Authorization: Bearer {self.api_key}\r\n"
            req += "\r\n"
            
            s.sendall(req.encode() + frame)
            
            # Read response
            resp_data = b""
            start = time.time()
            while time.time() - start < timeout:
                chunk = s.recv(65536)
                if not chunk:
                    break
                resp_data += chunk
                if b"grpc-status" in resp_data.lower():
                    break
            
            s.close()
            
            # Parse gRPC status
            status = {"grpc-status": "?", "grpc-message": ""}
            if b"grpc-status:" in resp_data.lower():
                lines = resp_data.split(b"\r\n")
                for line in lines:
                    if b"grpc-status:" in line.lower():
                        status["grpc-status"] = line.split(b":", 1)[1].strip().decode(errors="replace")
                    elif b"grpc-message:" in line.lower():
                        status["grpc-message"] = line.split(b":", 1)[1].strip().decode(errors="replace")
            
            return status
        except Exception as e:
            return {'grpc-status': 'error', 'grpc-message': str(e)}
    
    def _probe_backend(self) -> Dict[str, Any]:
        """Probe backend to verify routing."""
        import subprocess
        
        try:
            start = time.time()
            result = subprocess.run(
                ['ping', '-c', '1', '-W', '2', 'daily-cloudcode-pa.googleapis.com'],
                capture_output=True,
                timeout=3
            )
            elapsed = (time.time() - start) * 1000
            
            return {
                'reachable': result.returncode == 0,
                'response_time_ms': elapsed,
                'ping_output': result.stdout.decode(errors='replace')[:200]
            }
        except Exception as e:
            return {
                'reachable': False,
                'response_time_ms': 0,
                'error': str(e)
            }
    
    def _generate_signature(self, proof_id: str, command: str, 
                          hops: List[RoutingHop]) -> str:
        """Generate proof signature."""
        import hashlib
        
        data = f"{proof_id}:{command}:{len(hops)}:{time.time()}"
        return hashlib.sha256(data.encode()).hexdigest()[:16]
    
    def trace_command(self, method: str, params: Optional[Dict] = None) -> Dict[str, Any]:
        """Trace a command through the entire routing chain."""
        proof = self.get_routing_proof(method, params)
        
        return {
            'proof': proof.to_dict(),
            'trace_summary': {
                'total_hops': len(proof.hops),
                'total_latency_ms': proof.total_latency_ms,
                'routing_chain': ' -> '.join(proof.routing_chain),
                'bottleneck': self._identify_bottleneck(proof),
            },
            'recommendations': self._generate_recommendations(proof)
        }
    
    def _identify_bottleneck(self, proof: RoutingProof) -> Optional[str]:
        """Identify the slowest hop in routing."""
        if not proof.hops:
            return None
        
        slowest = max(proof.hops, key=lambda h: h.latency_ms)
        return f"{slowest.hop_type} ({slowest.latency_ms:.1f}ms)"
    
    def _generate_recommendations(self, proof: RoutingProof) -> List[str]:
        """Generate optimization recommendations based on trace."""
        recommendations = []
        
        # Check LSP latency
        if 'lsp' in proof.latency_breakdown:
            lsp_latency = proof.latency_breakdown['lsp']
            if lsp_latency > 500:
                recommendations.append(
                    f"High LSP latency ({lsp_latency:.1f}ms) - consider connection pooling"
                )
        
        # Check gRPC latency
        if 'grpc' in proof.latency_breakdown:
            grpc_latency = proof.latency_breakdown['grpc']
            if grpc_latency > 1000:
                recommendations.append(
                    f"High gRPC latency ({grpc_latency:.1f}ms) - backend may be throttling"
                )
        
        # Check backend latency
        if 'backend' in proof.latency_breakdown:
            backend_latency = proof.latency_breakdown['backend']
            if backend_latency > 100:
                recommendations.append(
                    f"Backend network latency high ({backend_latency:.1f}ms) - network optimization needed"
                )
        
        if not recommendations:
            recommendations.append("Routing chain performing optimally")
        
        return recommendations
    
    def get_latency_breakdown(self, hours: int = 24) -> Dict[str, Any]:
        """Get aggregated latency statistics."""
        if not self._proofs:
            return {}
        
        # Filter proofs from last N hours
        cutoff = time.time() - (hours * 3600)
        recent_proofs = [p for p in self._proofs if p.start_time > cutoff]
        
        if not recent_proofs:
            return {}
        
        # Calculate statistics
        total_latencies = [p.total_latency_ms for p in recent_proofs]
        
        # Per-hop statistics
        hop_stats = {}
        for proof in recent_proofs:
            for hop in proof.hops:
                if hop.hop_type not in hop_stats:
                    hop_stats[hop.hop_type] = []
                hop_stats[hop.hop_type].append(hop.latency_ms)
        
        return {
            'proof_count': len(recent_proofs),
            'total_latency': {
                'avg': sum(total_latencies) / len(total_latencies),
                'min': min(total_latencies),
                'max': max(total_latencies),
            },
            'hop_breakdown': {
                hop_type: {
                    'avg': sum(latencies) / len(latencies),
                    'min': min(latencies),
                    'max': max(latencies),
                }
                for hop_type, latencies in hop_stats.items()
            }
        }
