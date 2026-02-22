/**
 * HIGHGRAVITY — Frida hook for Go crypto/tls in the Antigravity language server.
 *
 * Go uses its own TLS stack (not libssl), so SSLKEYLOGFILE doesn't work.
 * This script hooks crypto/tls.(*Conn).Read and crypto/tls.(*Conn).Write
 * to capture plaintext gRPC frames before/after TLS encryption.
 *
 * Usage:
 *   frida -p <lang_server_pid> -l frida_go_tls_hook.js
 *   python3 attach_frida.py  (auto-discovers PID)
 */

'use strict';

const MAX_DUMP_LEN = 4096;
const LOG_FILE = null; // Set to path string to log to file

// ANSI colors
const RED = '\x1b[31m';
const GREEN = '\x1b[32m';
const YELLOW = '\x1b[33m';
const CYAN = '\x1b[36m';
const RESET = '\x1b[0m';

let writeCount = 0;
let readCount = 0;
let startTime = Date.now();

function hexdump(buf, maxLen) {
    const len = Math.min(buf.byteLength, maxLen || MAX_DUMP_LEN);
    const arr = new Uint8Array(buf.slice(0, len));
    let hex = '';
    let ascii = '';
    let result = '';

    for (let i = 0; i < arr.length; i++) {
        if (i > 0 && i % 16 === 0) {
            result += hex + '  ' + ascii + '\n';
            hex = '';
            ascii = '';
        }
        hex += ('0' + arr[i].toString(16)).slice(-2) + ' ';
        ascii += (arr[i] >= 0x20 && arr[i] < 0x7f) ? String.fromCharCode(arr[i]) : '.';
    }
    if (hex.length > 0) {
        result += hex.padEnd(48) + '  ' + ascii + '\n';
    }
    return result;
}

function extractStrings(buf, minLen) {
    const arr = new Uint8Array(buf);
    let current = '';
    const strings = [];
    for (let i = 0; i < arr.length; i++) {
        if (arr[i] >= 0x20 && arr[i] < 0x7f) {
            current += String.fromCharCode(arr[i]);
        } else {
            if (current.length >= (minLen || 6)) {
                strings.push(current);
            }
            current = '';
        }
    }
    if (current.length >= (minLen || 6)) {
        strings.push(current);
    }
    return strings;
}

function detectGrpcFrame(buf) {
    if (buf.byteLength < 5) return null;
    const view = new DataView(buf);
    const compressed = view.getUint8(0);
    const length = view.getUint32(1, false); // big-endian
    if (compressed <= 1 && length > 0 && length < 16 * 1024 * 1024) {
        return { compressed: compressed === 1, length: length };
    }
    return null;
}

function detectHttp2(buf) {
    const arr = new Uint8Array(buf);
    // HTTP/2 connection preface
    const preface = 'PRI * HTTP/2.0\r\n\r\nSM\r\n\r\n';
    if (buf.byteLength >= preface.length) {
        let match = true;
        for (let i = 0; i < preface.length; i++) {
            if (arr[i] !== preface.charCodeAt(i)) { match = false; break; }
        }
        if (match) return 'HTTP/2 CONNECTION PREFACE';
    }
    // HTTP/2 frame header (9 bytes)
    if (buf.byteLength >= 9) {
        const view = new DataView(buf);
        const frameLen = (arr[0] << 16) | (arr[1] << 8) | arr[2];
        const frameType = arr[3];
        const types = ['DATA', 'HEADERS', 'PRIORITY', 'RST_STREAM', 'SETTINGS',
                       'PUSH_PROMISE', 'PING', 'GOAWAY', 'WINDOW_UPDATE', 'CONTINUATION'];
        if (frameType < types.length && frameLen < 1024 * 1024) {
            return `HTTP/2 ${types[frameType]} frame (len=${frameLen})`;
        }
    }
    return null;
}

function detectBearer(buf) {
    const str = extractStrings(buf, 4).join(' ');
    const match = str.match(/[Bb]earer\s+(ya29\.[A-Za-z0-9_-]+)/);
    if (match) return match[1];
    // Also check for authorization header
    const authMatch = str.match(/authorization[:\s]+(ya29\.[A-Za-z0-9_-]+)/i);
    if (authMatch) return authMatch[1];
    return null;
}

function detectRateLimit(buf) {
    const str = extractStrings(buf, 4).join(' ');
    const indicators = [];
    if (/429/i.test(str)) indicators.push('HTTP 429');
    if (/RESOURCE_EXHAUSTED/i.test(str)) indicators.push('gRPC RESOURCE_EXHAUSTED');
    if (/rate.?limit/i.test(str)) indicators.push('rate-limit header');
    if (/retry.?after/i.test(str)) indicators.push('Retry-After');
    if (/quota/i.test(str)) indicators.push('quota reference');
    return indicators;
}

function formatTimestamp() {
    const d = new Date();
    return d.toISOString().replace('T', ' ').replace('Z', '');
}

function logEvent(direction, buf, connInfo) {
    const ts = formatTimestamp();
    const color = direction === 'WRITE' ? GREEN : CYAN;
    const arrow = direction === 'WRITE' ? '>>>' : '<<<';
    const count = direction === 'WRITE' ? ++writeCount : ++readCount;

    let header = `${color}[${ts}] ${arrow} TLS ${direction} #${count} (${buf.byteLength} bytes)${RESET}`;
    if (connInfo) header += ` ${connInfo}`;
    console.log(header);

    // Detect protocol
    const grpc = detectGrpcFrame(buf);
    if (grpc) {
        console.log(`  ${YELLOW}[gRPC] compressed=${grpc.compressed} payload_len=${grpc.length}${RESET}`);
    }
    const h2 = detectHttp2(buf);
    if (h2) {
        console.log(`  ${YELLOW}[HTTP/2] ${h2}${RESET}`);
    }

    // Detect OAuth tokens
    const bearer = detectBearer(buf);
    if (bearer) {
        const prefix = bearer.substring(0, 20);
        const suffix = bearer.substring(bearer.length - 8);
        console.log(`  ${RED}[OAUTH] Bearer token: ${prefix}...${suffix} (${bearer.length} chars)${RESET}`);
    }

    // Detect rate limiting
    const rl = detectRateLimit(buf);
    if (rl.length > 0) {
        console.log(`  ${RED}[RATE-LIMIT] ${rl.join(', ')}${RESET}`);
    }

    // Extract interesting strings
    const strings = extractStrings(buf, 8);
    const interesting = strings.filter(s =>
        /CloudCode|GenerateChat|CompleteCode|GenerateCode|QuotaInfo|ModelConfig|rateLimit|quota|googleapis|Bearer|authorization/i.test(s)
    );
    if (interesting.length > 0) {
        console.log(`  ${YELLOW}[STRINGS]${RESET}`);
        interesting.slice(0, 10).forEach(s => {
            console.log(`    ${s.substring(0, 120)}`);
        });
    }

    // Hexdump first 256 bytes
    if (buf.byteLength > 0) {
        console.log(hexdump(buf, 256));
    }

    // Send to host for logging
    send({
        type: direction.toLowerCase(),
        timestamp: ts,
        size: buf.byteLength,
        has_bearer: bearer !== null,
        rate_limit: rl,
        grpc: grpc,
        strings: interesting.slice(0, 5)
    });
}

// --- Go runtime helpers ---

function findGoSymbol(name) {
    // Try to find Go symbol by name in the binary
    const syms = Module.enumerateExports(Process.enumerateModules()[0].name);
    for (const sym of syms) {
        if (sym.name.indexOf(name) !== -1) {
            return sym.address;
        }
    }
    // Fallback: search all modules
    for (const mod of Process.enumerateModules()) {
        try {
            const addr = Module.findExportByName(mod.name, name);
            if (addr) return addr;
        } catch (e) {}
    }
    return null;
}

function findGoSymbolByPattern(pattern) {
    // Search through all modules for symbols matching pattern
    const results = [];
    for (const mod of Process.enumerateModules()) {
        try {
            const exports = mod.enumerateExports();
            for (const exp of exports) {
                if (exp.name.match(pattern)) {
                    results.push({ name: exp.name, address: exp.address, module: mod.name });
                }
            }
        } catch (e) {}
    }
    return results;
}

// --- Main hooking logic ---

function hookGoTls() {
    console.log(`${GREEN}[*] HIGHGRAVITY Frida Go TLS Hook${RESET}`);
    console.log(`[*] Process: ${Process.id} (${Process.arch})`);
    console.log(`[*] Modules: ${Process.enumerateModules().length}`);

    const mainMod = Process.enumerateModules()[0];
    console.log(`[*] Main module: ${mainMod.name} @ ${mainMod.base} (${mainMod.size} bytes)`);

    // Go binaries are statically linked for crypto — symbols are in the main binary
    // Look for crypto/tls symbols
    const tlsSymbols = findGoSymbolByPattern(/crypto.*tls/i);
    console.log(`[*] Found ${tlsSymbols.length} crypto/tls symbols`);
    tlsSymbols.slice(0, 10).forEach(s => {
        console.log(`    ${s.name} @ ${s.address}`);
    });

    // Strategy 1: Hook exported Go TLS symbols (if available)
    let hooked = false;

    // crypto/tls.(*Conn).Write
    const tlsWrite = findGoSymbol('crypto/tls.(*Conn).Write');
    if (tlsWrite) {
        console.log(`[+] Hooking crypto/tls.(*Conn).Write @ ${tlsWrite}`);
        Interceptor.attach(tlsWrite, {
            onEnter: function(args) {
                // Go calling convention: args[0]=receiver, args[1]=slice ptr, args[2]=slice len, args[3]=slice cap
                this.buf = args[1];
                this.len = args[2].toInt32();
            },
            onLeave: function(retval) {
                if (this.len > 0) {
                    try {
                        const data = this.buf.readByteArray(this.len);
                        logEvent('WRITE', data, null);
                    } catch (e) {
                        console.log(`[!] Write read error: ${e}`);
                    }
                }
            }
        });
        hooked = true;
    }

    // crypto/tls.(*Conn).Read
    const tlsRead = findGoSymbol('crypto/tls.(*Conn).Read');
    if (tlsRead) {
        console.log(`[+] Hooking crypto/tls.(*Conn).Read @ ${tlsRead}`);
        Interceptor.attach(tlsRead, {
            onEnter: function(args) {
                this.buf = args[1];
                this.cap = args[3].toInt32();
            },
            onLeave: function(retval) {
                // Return value in Go: (n int, err error) — n is in retval for register ABI
                const n = retval.toInt32();
                if (n > 0) {
                    try {
                        const data = this.buf.readByteArray(n);
                        logEvent('READ', data, null);
                    } catch (e) {
                        console.log(`[!] Read error: ${e}`);
                    }
                }
            }
        });
        hooked = true;
    }

    // Strategy 2: If no exported symbols, scan for the functions by signature
    if (!hooked) {
        console.log(`${YELLOW}[*] No exported TLS symbols found. Trying signature scan...${RESET}`);

        // Go 1.21+ uses register-based ABI. The functions have known prologues.
        // Fallback: hook the lower-level net.(*conn).Write / Read
        const netWrite = findGoSymbol('net.(*conn).Write');
        const netRead = findGoSymbol('net.(*conn).Read');

        if (netWrite) {
            console.log(`[+] Hooking net.(*conn).Write @ ${netWrite}`);
            Interceptor.attach(netWrite, {
                onEnter: function(args) {
                    this.buf = args[1];
                    this.len = args[2].toInt32();
                },
                onLeave: function(retval) {
                    if (this.len > 0 && this.len < 65536) {
                        try {
                            const data = this.buf.readByteArray(this.len);
                            // This is encrypted TLS data — log it anyway for pattern analysis
                            logEvent('WRITE(net)', data, '[encrypted]');
                        } catch (e) {}
                    }
                }
            });
            hooked = true;
        }

        if (netRead) {
            console.log(`[+] Hooking net.(*conn).Read @ ${netRead}`);
            Interceptor.attach(netRead, {
                onEnter: function(args) {
                    this.buf = args[1];
                    this.cap = args[3].toInt32();
                },
                onLeave: function(retval) {
                    const n = retval.toInt32();
                    if (n > 0 && n < 65536) {
                        try {
                            const data = this.buf.readByteArray(n);
                            logEvent('READ(net)', data, '[encrypted]');
                        } catch (e) {}
                    }
                }
            });
            hooked = true;
        }
    }

    // Strategy 3: Hook syscall.write/read as absolute fallback
    if (!hooked) {
        console.log(`${YELLOW}[*] Falling back to syscall-level hooks${RESET}`);

        const writeSym = findGoSymbol('syscall.write');
        const readSym = findGoSymbol('syscall.read');

        if (writeSym) {
            console.log(`[+] Hooking syscall.write @ ${writeSym}`);
            Interceptor.attach(writeSym, {
                onEnter: function(args) {
                    this.fd = args[0].toInt32();
                    this.buf = args[1];
                    this.len = args[2].toInt32();
                },
                onLeave: function(retval) {
                    // Only log network FDs (> 2, skip stdin/stdout/stderr)
                    if (this.fd > 2 && this.len > 0 && this.len < 65536) {
                        try {
                            const data = this.buf.readByteArray(this.len);
                            logEvent('WRITE(sys)', data, `fd=${this.fd}`);
                        } catch (e) {}
                    }
                }
            });
        }

        if (readSym) {
            console.log(`[+] Hooking syscall.read @ ${readSym}`);
            Interceptor.attach(readSym, {
                onEnter: function(args) {
                    this.fd = args[0].toInt32();
                    this.buf = args[1];
                    this.cap = args[2].toInt32();
                },
                onLeave: function(retval) {
                    const n = retval.toInt32();
                    if (this.fd > 2 && n > 0 && n < 65536) {
                        try {
                            const data = this.buf.readByteArray(n);
                            logEvent('READ(sys)', data, `fd=${this.fd}`);
                        } catch (e) {}
                    }
                }
            });
        }
    }

    console.log(`${GREEN}[*] Hook setup complete. Monitoring TLS traffic...${RESET}`);
    console.log(`[*] Stats will be printed every 30 seconds.`);

    // Periodic stats
    setInterval(function() {
        const elapsed = ((Date.now() - startTime) / 1000).toFixed(0);
        console.log(`${YELLOW}[STATS] ${elapsed}s elapsed | Writes: ${writeCount} | Reads: ${readCount}${RESET}`);
    }, 30000);
}

// Entry point
hookGoTls();
