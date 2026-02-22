#!/usr/bin/env python3
"""
HIGHGRAVITY — AI Text Generation Test

Tests end-to-end AI text generation through Antigravity's language server.
Uses proper LSP workflow to get actual AI completion text.

Usage:
    python3 ai_generation_test.py
"""

import socket
import json
import time
import subprocess
from pathlib import Path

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

def lsp_request(port, method, params, msg_id=None):
    """Send LSP request and return response."""
    s = socket.socket()
    s.settimeout(10)
    s.connect(("127.0.0.1", port))
    
    msg = {
        "jsonrpc": "2.0",
        "id": msg_id or int(time.time() * 1000),
        "method": method,
        "params": params
    }
    body = json.dumps(msg).encode()
    headers = f"Content-Length: {len(body)}\r\n\r\n"
    s.sendall(headers.encode() + body)
    
    # Read response
    resp_data = b""
    content_length = None
    header_end = None
    
    while True:
        chunk = s.recv(4096)
        if not chunk:
            break
        resp_data += chunk
        
        # Parse Content-Length header
        if content_length is None and b"Content-Length:" in resp_data:
            try:
                header_part = resp_data.split(b"\r\n\r\n")[0]
                for line in header_part.split(b"\r\n"):
                    if b"Content-Length:" in line:
                        content_length = int(line.split(b":", 1)[1].strip())
                        break
            except:
                pass
        
        # Check if we have full body
        if b"\r\n\r\n" in resp_data:
            header_end = resp_data.index(b"\r\n\r\n") + 4
            if content_length and len(resp_data) >= header_end + content_length:
                break
    
    s.close()
    
    # Parse response
    if header_end and content_length:
        body = resp_data[header_end:header_end + content_length]
        try:
            return json.loads(body)
        except:
            return {"raw": body.decode(errors='replace')}
    
    return {"error": "Failed to parse response", "raw": resp_data.decode(errors='replace')[:200]}

def main():
    print("="*60)
    print("HIGHGRAVITY — AI Text Generation Test")
    print("="*60)
    
    # Get LS info
    print("\n[*] Detecting language server...")
    ls = get_ls_info()
    if not ls:
        print("[!] No language server found")
        return
    
    print(f"  PID: {ls['pid']}")
    print(f"  CSRF: {ls.get('csrf', 'N/A')[:16]}...")
    print(f"  Ports: {ls['ports']}")
    
    if len(ls['ports']) < 1:
        print("[!] No LSP port found")
        return
    
    lsp_port = 43353
    print(f"  Using LSP port: {lsp_port}")
    
    # Step 1: Initialize
    print("\n[1] Sending initialize...")
    init_params = {
        "processId": 12345,
        "clientInfo": {"name": "HIGHGRAVITY-Test", "version": "1.0"},
        "rootUri": "file:///tmp/test_workspace",
        "capabilities": {
            "textDocument": {
                "completion": {
                    "dynamicRegistration": False,
                    "completionItem": {"snippetSupport": True}
                }
            }
        }
    }
    
    resp = lsp_request(lsp_port, "initialize", init_params, 1)
    print(f"  Response: {json.dumps(resp, indent=2)[:200]}...")
    
    if "error" in resp:
        print(f"  [!] Initialize failed: {resp['error']}")
        return
    
    # Step 2: Open document
    print("\n[2] Opening test document...")
    doc_params = {
        "textDocument": {
            "uri": "file:///tmp/ai_test.py",
            "languageId": "python",
            "version": 1,
            "text": "def calculate_fibonacci(n):\n    \"\"\"Calculate Fibonacci number\"\"\"\n    "
        }
    }
    
    resp = lsp_request(lsp_port, "textDocument/didOpen", doc_params)
    print(f"  Document opened")
    
    # Step 3: Request completion (AI generation)
    print("\n[3] Requesting AI completion...")
    completion_params = {
        "textDocument": {"uri": "file:///tmp/ai_test.py"},
        "position": {"line": 2, "character": 4},
        "context": {"triggerKind": 1}
    }
    
    resp = lsp_request(lsp_port, "textDocument/completion", completion_params, 3)
    
    print(f"\n  Response:")
    print(f"  {json.dumps(resp, indent=2)}")
    
    # Check for AI text
    if "result" in resp and resp["result"]:
        items = resp["result"].get("items", [])
        if items:
            print(f"\n[+] SUCCESS! Got {len(items)} AI completions:")
            for i, item in enumerate(items[:3], 1):
                label = item.get("label", "N/A")
                detail = item.get("detail", "")[:50]
                print(f"    {i}. {label} - {detail}")
        else:
            print("\n[!] No completion items returned")
            print("    LS may need warmup or document not properly indexed")
    elif "error" in resp:
        print(f"\n[!] Error: {resp['error']}")
    else:
        print("\n[?] Unexpected response format")
    
    # Step 4: Test chat/inline completion
    print("\n[4] Testing inline completion...")
    inline_params = {
        "textDocument": {"uri": "file:///tmp/ai_test.py"},
        "position": {"line": 2, "character": 4},
        "context": {
            "triggerKind": 1,
            "selectedCompletionInfo": {"text": "", "range": {"start": {"line": 2, "character": 4}, "end": {"line": 2, "character": 4}}}
        }
    }
    
    resp = lsp_request(lsp_port, "textDocument/inlineCompletion", inline_params, 4)
    print(f"  Inline response: {json.dumps(resp, indent=2)[:300]}")
    
    print("\n" + "="*60)
    print("Test complete!")
    print("="*60)

if __name__ == "__main__":
    main()
