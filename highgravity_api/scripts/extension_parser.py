#!/usr/bin/env python3
"""
HIGHGRAVITY — Extension.js Parser & Token Flow Tracer.

Parses the minified Antigravity extension.js to extract and trace:
  - OAuth token acquisition flow (Google OAuth → accessToken)
  - Token storage mechanism (accessToken → state.vscdb)
  - Token refresh/rotation triggers
  - CSRF token generation and usage
  - API key derivation chain

Usage:
    python3 extension_parser.py --extract-auth      # extract auth-related code
    python3 extension_parser.py --trace-oauth       # trace OAuth flow
    python3 extension_parser.py --trace-storage     # trace DB storage
    python3 extension_parser.py --trace-refresh     # trace token refresh
    python3 extension_parser.py --full-report       # complete analysis
"""

import argparse
import json
import re
import sys
from pathlib import Path
from collections import defaultdict

SCRIPT_DIR = Path(__file__).parent.resolve()
EXTENSION_JS = SCRIPT_DIR / "findings" / "extension_dump" / "extension.js"
OUTPUT_DIR = SCRIPT_DIR / "findings" / "token_flow_analysis"

# Key patterns to search for
AUTH_PATTERNS = {
    "oauth_token": [
        r'getOAuthToken(?:Info)?\s*\([^)]*\)',
        r'accessToken["\']?\s*[:=]\s*[^,;}\]]+',
        r'credential["\']?\s*[:=]\s*[^,;}\]]+',
        r'ya29\.[a-zA-Z0-9_-]+',
    ],
    "token_storage": [
        r'setOAuthTokenInfo\s*\([^)]*\)',
        r'antigravityAuthStatus',
        r'state\.vscdb',
        r'globalStorage',
        r'ItemTable',
        r'apiKey["\']?\s*[:=]\s*[^,;}\]]+',
    ],
    "token_refresh": [
        r'refreshToken',
        r'refresh[A-Z]\w*Token',
        r'AuthSessionChange',
        r'handleAuthSessionChange',
        r'createSession',
        r'getSessions',
    ],
    "csrf": [
        r'csrf[_-]?token',
        r'csrfToken',
        r'x-codeium-csrf-token',
        r'--csrf_token',
    ],
    "google_oauth": [
        r'accounts\.google\.com',
        r'googleapis\.com',
        r'gapi\.',
        r'google\.auth',
        r'oauth2/v\d+',
        r'client_id',
        r'client_secret',
        r'redirect_uri',
        r'authorization_code',
        r'grant_type',
    ],
}

# Function name patterns
FUNCTION_PATTERNS = {
    "auth_functions": [
        r'(?:async\s+)?function\s+(\w*[Aa]uth\w*)\s*\(',
        r'(\w*[Aa]uth\w*)\s*[:=]\s*(?:async\s+)?function\s*\(',
        r'(\w*[Tt]oken\w*)\s*[:=]\s*(?:async\s+)?function\s*\(',
        r'(\w*[Cc]redential\w*)\s*[:=]\s*(?:async\s+)?function\s*\(',
    ],
}


class ExtensionParser:
    def __init__(self, js_path):
        self.js_path = Path(js_path)
        if not self.js_path.exists():
            raise FileNotFoundError(f"Extension JS not found: {js_path}")
        
        with open(self.js_path, 'r', encoding='utf-8', errors='replace') as f:
            self.content = f.read()
        
        self.matches = defaultdict(list)
        self.functions = {}
        self.code_chunks = []
        
    def split_into_chunks(self, chunk_size=500):
        """Split minified JS into overlapping chunks for context."""
        self.code_chunks = []
        for i in range(0, len(self.content), chunk_size):
            chunk = self.content[i:i+chunk_size+200]  # 200 char overlap
            self.code_chunks.append({
                'start': i,
                'end': i + len(chunk),
                'content': chunk,
            })
        return len(self.code_chunks)
    
    def search_patterns(self):
        """Search for all auth-related patterns."""
        for category, patterns in AUTH_PATTERNS.items():
            for pattern in patterns:
                for match in re.finditer(pattern, self.content, re.IGNORECASE):
                    self.matches[category].append({
                        'pattern': pattern,
                        'match': match.group(0),
                        'start': match.start(),
                        'end': match.end(),
                        'context': self.content[max(0, match.start()-200):match.end()+200],
                    })
        return self.matches
    
    def extract_functions(self):
        """Extract function definitions related to auth."""
        for category, patterns in FUNCTION_PATTERNS.items():
            for pattern in patterns:
                for match in re.finditer(pattern, self.content):
                    func_name = match.group(1)
                    func_start = match.start()
                    # Try to find function body (naive brace matching)
                    func_body = self._extract_function_body(func_start)
                    self.functions[func_name] = {
                        'category': category,
                        'start': func_start,
                        'body': func_body,
                        'calls': self._find_function_calls(func_body),
                    }
        return self.functions
    
    def _extract_function_body(self, start_pos, max_len=5000):
        """Extract function body using brace matching."""
        content = self.content[start_pos:start_pos+max_len]
        brace_start = content.find('{')
        if brace_start == -1:
            return content[:500]
        
        depth = 0
        for i, char in enumerate(content[brace_start:], brace_start):
            if char == '{':
                depth += 1
            elif char == '}':
                depth -= 1
                if depth == 0:
                    return content[:i+1]
        return content
    
    def _find_function_calls(self, code):
        """Find function calls within code."""
        calls = []
        for match in re.finditer(r'(\w+)\s*\(', code):
            calls.append(match.group(1))
        return list(set(calls))
    
    def trace_oauth_flow(self):
        """Trace the OAuth token acquisition flow."""
        flow = {
            'entry_points': [],
            'token_retrieval': [],
            'token_validation': [],
            'storage_calls': [],
        }
        
        # Find OAuth entry points
        for match in self.matches.get('google_oauth', []):
            flow['entry_points'].append({
                'match': match['match'],
                'context': match['context'][:300],
            })
        
        # Find token retrieval
        for match in self.matches.get('oauth_token', []):
            if 'getOAuthToken' in match['match']:
                flow['token_retrieval'].append({
                    'match': match['match'],
                    'context': match['context'][:300],
                })
        
        # Find storage calls
        for match in self.matches.get('token_storage', []):
            if 'setOAuthToken' in match['match'] or 'apiKey' in match['match']:
                flow['storage_calls'].append({
                    'match': match['match'],
                    'context': match['context'][:300],
                })
        
        return flow
    
    def trace_storage_mechanism(self):
        """Trace how tokens are stored in state.vscdb."""
        storage = {
            'db_writes': [],
            'db_reads': [],
            'key_names': set(),
        }
        
        for match in self.matches.get('token_storage', []):
            ctx = match['context']
            if 'antigravityAuthStatus' in ctx:
                storage['key_names'].add('antigravityAuthStatus')
            if 'ItemTable' in ctx or 'vscdb' in ctx:
                if any(w in ctx for w in ['set', 'update', 'write', 'put']):
                    storage['db_writes'].append(match)
                elif any(w in ctx for w in ['get', 'read', 'fetch', 'query']):
                    storage['db_reads'].append(match)
        
        storage['key_names'] = list(storage['key_names'])
        return storage
    
    def trace_refresh_mechanism(self):
        """Trace token refresh and rotation."""
        refresh = {
            'refresh_triggers': [],
            'session_changes': [],
            'refresh_calls': [],
        }
        
        for match in self.matches.get('token_refresh', []):
            ctx = match['match']
            if 'AuthSessionChange' in ctx:
                refresh['session_changes'].append(match)
            elif 'refresh' in ctx.lower():
                refresh['refresh_calls'].append(match)
            else:
                refresh['refresh_triggers'].append(match)
        
        return refresh
    
    def extract_auth_code_blocks(self):
        """Extract complete code blocks around auth operations."""
        blocks = []
        
        # Get all auth-related match positions
        all_positions = []
        for category, matches in self.matches.items():
            for match in matches:
                all_positions.append((match['start'], match['end'], category))
        
        all_positions.sort()
        
        # Merge nearby positions into blocks
        if not all_positions:
            return blocks
        
        current_block = {
            'start': all_positions[0][0] - 500,
            'end': all_positions[0][1] + 500,
            'categories': {all_positions[0][2]},
        }
        
        for start, end, category in all_positions[1:]:
            if start - current_block['end'] < 1000:  # merge if within 1000 chars
                current_block['end'] = max(current_block['end'], end + 500)
                current_block['categories'].add(category)
            else:
                current_block['content'] = self.content[max(0, current_block['start']):current_block['end']]
                blocks.append(current_block)
                current_block = {
                    'start': start - 500,
                    'end': end + 500,
                    'categories': {category},
                }
        
        current_block['content'] = self.content[max(0, current_block['start']):current_block['end']]
        blocks.append(current_block)
        
        return blocks
    
    def generate_report(self):
        """Generate comprehensive token flow report."""
        report = {
            'summary': {
                'total_size': len(self.content),
                'total_matches': sum(len(m) for m in self.matches.values()),
                'categories': {k: len(v) for k, v in self.matches.items()},
                'functions_found': len(self.functions),
            },
            'oauth_flow': self.trace_oauth_flow(),
            'storage': self.trace_storage_mechanism(),
            'refresh': self.trace_refresh_mechanism(),
            'functions': {k: {
                'category': v['category'],
                'calls': v['calls'][:20],  # limit
            } for k, v in list(self.functions.items())[:50]},  # limit
            'code_blocks': [{
                'categories': list(b['categories']),
                'size': len(b['content']),
                'preview': b['content'][:500],
            } for b in self.extract_auth_code_blocks()[:20]],  # limit
        }
        
        return report


def main():
    parser = argparse.ArgumentParser(description="HIGHGRAVITY Extension Parser")
    parser.add_argument("--extract-auth", action="store_true", help="Extract auth code blocks")
    parser.add_argument("--trace-oauth", action="store_true", help="Trace OAuth flow")
    parser.add_argument("--trace-storage", action="store_true", help="Trace storage mechanism")
    parser.add_argument("--trace-refresh", action="store_true", help="Trace token refresh")
    parser.add_argument("--full-report", action="store_true", help="Generate full report")
    parser.add_argument("--extension-js", default=str(EXTENSION_JS), help="Path to extension.js")
    args = parser.parse_args()
    
    if not any([args.extract_auth, args.trace_oauth, args.trace_storage, 
                args.trace_refresh, args.full_report]):
        args.full_report = True
    
    print(f"[*] Parsing {args.extension_js}")
    ep = ExtensionParser(args.extension_js)
    
    print(f"[*] Searching for auth patterns...")
    ep.search_patterns()
    
    print(f"[*] Extracting functions...")
    ep.extract_functions()
    
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    
    if args.extract_auth or args.full_report:
        print(f"\n[*] Extracting auth code blocks...")
        blocks = ep.extract_auth_code_blocks()
        with open(OUTPUT_DIR / "auth_code_blocks.json", "w") as f:
            json.dump([{
                'categories': list(b['categories']),
                'start': b['start'],
                'end': b['end'],
                'content': b['content'],
            } for b in blocks], f, indent=2)
        print(f"    Extracted {len(blocks)} code blocks → auth_code_blocks.json")
    
    if args.trace_oauth or args.full_report:
        print(f"\n[*] Tracing OAuth flow...")
        flow = ep.trace_oauth_flow()
        with open(OUTPUT_DIR / "oauth_flow.json", "w") as f:
            json.dump(flow, f, indent=2)
        print(f"    Entry points: {len(flow['entry_points'])}")
        print(f"    Token retrieval: {len(flow['token_retrieval'])}")
        print(f"    Storage calls: {len(flow['storage_calls'])}")
    
    if args.trace_storage or args.full_report:
        print(f"\n[*] Tracing storage mechanism...")
        storage = ep.trace_storage_mechanism()
        with open(OUTPUT_DIR / "storage_mechanism.json", "w") as f:
            json.dump({
                'db_writes': [{
                    'match': m['match'],
                    'context': m['context'],
                } for m in storage['db_writes']],
                'db_reads': [{
                    'match': m['match'],
                    'context': m['context'],
                } for m in storage['db_reads']],
                'key_names': storage['key_names'],
            }, f, indent=2)
        print(f"    DB writes: {len(storage['db_writes'])}")
        print(f"    DB reads: {len(storage['db_reads'])}")
        print(f"    Key names: {storage['key_names']}")
    
    if args.trace_refresh or args.full_report:
        print(f"\n[*] Tracing refresh mechanism...")
        refresh = ep.trace_refresh_mechanism()
        with open(OUTPUT_DIR / "refresh_mechanism.json", "w") as f:
            json.dump({
                'refresh_triggers': [{
                    'match': m['match'],
                    'context': m['context'][:300],
                } for m in refresh['refresh_triggers']],
                'session_changes': [{
                    'match': m['match'],
                    'context': m['context'][:300],
                } for m in refresh['session_changes']],
                'refresh_calls': [{
                    'match': m['match'],
                    'context': m['context'][:300],
                } for m in refresh['refresh_calls']],
            }, f, indent=2)
        print(f"    Refresh triggers: {len(refresh['refresh_triggers'])}")
        print(f"    Session changes: {len(refresh['session_changes'])}")
        print(f"    Refresh calls: {len(refresh['refresh_calls'])}")
    
    if args.full_report:
        print(f"\n[*] Generating full report...")
        report = ep.generate_report()
        with open(OUTPUT_DIR / "full_report.json", "w") as f:
            json.dump(report, f, indent=2)
        
        # Generate human-readable summary
        with open(OUTPUT_DIR / "SUMMARY.md", "w") as f:
            f.write("# Antigravity Token Flow Analysis\n\n")
            f.write(f"**Extension size:** {report['summary']['total_size']:,} bytes\n")
            f.write(f"**Total matches:** {report['summary']['total_matches']}\n")
            f.write(f"**Functions found:** {report['summary']['functions_found']}\n\n")
            
            f.write("## Pattern Matches by Category\n\n")
            for cat, count in sorted(report['summary']['categories'].items(), key=lambda x: -x[1]):
                f.write(f"- **{cat}**: {count} matches\n")
            
            f.write("\n## OAuth Flow\n\n")
            f.write(f"- Entry points: {len(report['oauth_flow']['entry_points'])}\n")
            f.write(f"- Token retrieval calls: {len(report['oauth_flow']['token_retrieval'])}\n")
            f.write(f"- Storage calls: {len(report['oauth_flow']['storage_calls'])}\n")
            
            f.write("\n## Storage Mechanism\n\n")
            f.write(f"- DB writes: {len(report['storage']['db_writes'])}\n")
            f.write(f"- DB reads: {len(report['storage']['db_reads'])}\n")
            f.write(f"- Key names: `{', '.join(report['storage']['key_names'])}`\n")
            
            f.write("\n## Token Refresh\n\n")
            f.write(f"- Refresh triggers: {len(report['refresh']['refresh_triggers'])}\n")
            f.write(f"- Session changes: {len(report['refresh']['session_changes'])}\n")
            f.write(f"- Refresh calls: {len(report['refresh']['refresh_calls'])}\n")
            
            f.write("\n## Key Functions\n\n")
            for fname, fdata in list(report['functions'].items())[:20]:
                f.write(f"### `{fname}`\n")
                f.write(f"- Category: {fdata['category']}\n")
                f.write(f"- Calls: {', '.join(fdata['calls'][:10])}\n\n")
            
            f.write("\n## Code Blocks\n\n")
            for i, block in enumerate(report['code_blocks'][:10], 1):
                f.write(f"### Block {i} ({', '.join(block['categories'])})\n")
                f.write(f"Size: {block['size']} bytes\n\n")
                f.write("```javascript\n")
                f.write(block['preview'])
                f.write("\n```\n\n")
        
        print(f"\n[+] Full report generated:")
        print(f"    {OUTPUT_DIR / 'full_report.json'}")
        print(f"    {OUTPUT_DIR / 'SUMMARY.md'}")
        print(f"    {OUTPUT_DIR / 'oauth_flow.json'}")
        print(f"    {OUTPUT_DIR / 'storage_mechanism.json'}")
        print(f"    {OUTPUT_DIR / 'refresh_mechanism.json'}")
        print(f"    {OUTPUT_DIR / 'auth_code_blocks.json'}")


if __name__ == "__main__":
    main()
