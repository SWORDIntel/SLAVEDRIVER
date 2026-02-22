#!/usr/bin/env python3
"""
HIGHGRAVITY — Batching Behavior Test

Tests if LS batches LSP completion requests into fewer backend gRPC calls.

Usage:
    sudo python3 batching_test.py

Requires sudo for tcpdump packet capture.
"""

import subprocess
import time
import json
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).parent.resolve()
FINDINGS_DIR = SCRIPT_DIR / "findings"
PCAP_FILE = FINDINGS_DIR / "batching_analysis.pcap"

def get_ls_info():
    """Get current language server info."""
    import glob
    for path in glob.glob("/proc/*/cmdline"):
        try:
            pid = int(path.split("/")[2])
            raw = open(path, "rb").read()
            args = [a.decode(errors="replace") for a in raw.split(b"\x00")]
            if "language_server_linux_x64" in args[0]:
                info = {"pid": pid}
                for i, a in enumerate(args):
                    if a == "--csrf_token" and i+1 < len(args):
                        info["csrf"] = args[i+1]
                
                # Get ports
                r = subprocess.run(["ss", "-tlnp"], capture_output=True, text=True)
                ports = []
                for line in r.stdout.splitlines():
                    if f"pid={pid}" in line:
                        parts = line.split()
                        if len(parts) >= 4:
                            try:
                                port = int(parts[3].rsplit(":", 1)[1])
                                if port > 1024:
                                    ports.append(port)
                            except:
                                pass
                
                info["ports"] = sorted(ports)
                return info
        except:
            continue
    return None

def analyze_capture(pcap_file, lsp_port, grpc_port):
    """Analyze packet capture for batching ratio."""
    print("\n[+] Analyzing capture...")
    
    # Count LSP packets
    r = subprocess.run(
        ["tshark", "-r", str(pcap_file), "-Y", f"tcp.port=={lsp_port}"],
        capture_output=True, text=True
    )
    lsp_packets = len(r.stdout.strip().split("\n")) if r.stdout.strip() else 0
    
    # Count gRPC packets
    r = subprocess.run(
        ["tshark", "-r", str(pcap_file), "-Y", f"tcp.port=={grpc_port}"],
        capture_output=True, text=True
    )
    grpc_packets = len(r.stdout.strip().split("\n")) if r.stdout.strip() else 0
    
    print(f"\n{'='*60}")
    print(f"LSP packets (port {lsp_port}): {lsp_packets}")
    print(f"gRPC packets (port {grpc_port}): {grpc_packets}")
    
    if grpc_packets > 0:
        ratio = lsp_packets / grpc_packets
        print(f"Ratio: {ratio:.1f}:1 (LSP:gRPC)")
        
        print(f"\n{'='*60}")
        print("VERDICT:")
        if ratio > 10:
            print("  ⭐⭐⭐ BATCHING CONFIRMED")
            print("  LS is queuing LSP requests and sending fewer to backend")
            print("  BYPASS VIABLE: High")
        elif ratio > 3:
            print("  ⭐⭐ PARTIAL BATCHING")
            print("  Some consolidation happening")
            print("  BYPASS VIABLE: Medium")
        elif ratio > 1:
            print("  ⭐ LIMITED BATCHING")
            print("  Near 1:1 forwarding")
            print("  BYPASS VIABLE: Low")
        else:
            print("  ❌ 1:1 FORWARDING")
            print("  Each LSP request = 1 backend request")
            print("  BYPASS VIABLE: None (quota applies directly)")
    else:
        print("\nNo gRPC traffic captured (possible error)")
    
    return {
        "lsp_packets": lsp_packets,
        "grpc_packets": grpc_packets,
        "ratio": lsp_packets / max(grpc_packets, 1)
    }

def main():
    print("="*60)
    print("HIGHGRAVITY — Batching Behavior Test")
    print("="*60)
    
    # Check for sudo
    if subprocess.run(["id", "-u"], capture_output=True).stdout.strip() != b"0":
        print("\n[!] This script requires sudo for tcpdump")
        print("Run: sudo python3 batching_test.py")
        sys.exit(1)
    
    # Get LS info
    print("\n[*] Detecting language server...")
    ls_info = get_ls_info()
    if not ls_info:
        print("[!] No language server found")
        sys.exit(1)
    
    print(f"  PID: {ls_info['pid']}")
    print(f"  Ports: {ls_info['ports']}")
    
    if len(ls_info['ports']) < 2:
        print("[!] Need at least 2 ports (LSP and gRPC)")
        sys.exit(1)
    
    lsp_port = ls_info['ports'][0]
    grpc_port = ls_info['ports'][1]
    
    print(f"  LSP port: {lsp_port}")
    print(f"  gRPC port: {grpc_port}")
    
    # Start capture
    print(f"\n[*] Starting packet capture (10 seconds)...")
    print(f"    Capturing on ports {lsp_port} and {grpc_port}")
    
    FINDINGS_DIR.mkdir(parents=True, exist_ok=True)
    
    tcpdump_cmd = [
        "tcpdump", "-i", "lo", "-w", str(PCAP_FILE), "-s0",
        f"port {lsp_port} or port {grpc_port}"
    ]
    tcpdump_proc = subprocess.Popen(tcpdump_cmd, stderr=subprocess.DEVNULL)
    
    time.sleep(2)  # Let tcpdump start
    
    # Generate LSP traffic using lsp_sniffer
    print("\n[*] Generating LSP traffic...")
    result = subprocess.run(
        ["python3", str(SCRIPT_DIR / "lsp_sniffer.py"), "--agent-status"],
        capture_output=True, text=True, timeout=15
    )
    
    print(f"    Generated {len(result.stdout)} bytes of LSP traffic")
    
    # Wait for backend processing
    time.sleep(5)
    
    # Stop capture
    print("\n[*] Stopping capture...")
    tcpdump_proc.terminate()
    tcpdump_proc.wait()
    
    # Analyze
    result = analyze_capture(PCAP_FILE, lsp_port, grpc_port)
    
    # Save results
    results_file = FINDINGS_DIR / f"batching_result_{int(time.time())}.json"
    with open(results_file, "w") as f:
        json.dump({
            "timestamp": time.time(),
            "ls_info": ls_info,
            "capture_file": str(PCAP_FILE),
            **result
        }, f, indent=2)
    
    print(f"\n[+] Results saved to: {results_file}")
    print(f"[+] Capture saved to: {PCAP_FILE}")
    
    print("\n" + "="*60)
    print("NEXT STEPS:")
    print("="*60)
    print("1. If batching confirmed (ratio > 10:1):")
    print("   → You have a rate limit bypass!")
    print("   → LS queues requests, sends to backend slowly")
    print()
    print("2. If 1:1 forwarding (ratio ~1:1):")
    print("   → No bypass, but multi-account pooling works")
    print("   → Scale with 10+ accounts for 160k+ daily capacity")
    print()
    print("3. Test with larger burst:")
    print("   → Send 1000+ LSP requests rapidly")
    print("   → See if ratio increases (more batching under load)")

if __name__ == "__main__":
    main()
