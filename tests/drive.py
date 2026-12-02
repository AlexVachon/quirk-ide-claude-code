# End-to-end test of the Claude Code extension: this script is both the IDE
# (JSON-RPC on the extension's stdin / stdout) and the claude CLI (a
# WebSocket client that finds the IDE through the lock file). HOME is a
# temporary folder: the real ~/.claude/ide is left alone.
#   python3 tests/drive.py        (from extensions/claude-code; quirk on PATH)
import base64, hashlib, json, os, select, socket, subprocess, sys, tempfile, glob

here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
home = tempfile.mkdtemp(prefix="claude-ext-")
env = dict(os.environ, HOME=home)
env.setdefault("QUIRK_HOME", os.path.expanduser("~/.quirk"))
proc = subprocess.Popen(["quirk", "run", "main.qk"], cwd=here, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
failures = []

def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond: failures.append(what)

# ----- the IDE side -----
ide_buf = b""
ide_next = [1]
answers = {}           # what the IDE answers the extension's requests: method -> fn(params) -> result
seen = []              # the extension's notifications / requests to the IDE: (method, params)

def ide_send(m):
    body = json.dumps(m).encode()
    proc.stdin.write(b"Content-Length: %d\r\n\r\n" % len(body) + body)
    proc.stdin.flush()

def ide_messages():
    global ide_buf
    out = []
    while True:
        end = ide_buf.find(b"\r\n\r\n")
        if end < 0: break
        size = int([l for l in ide_buf[:end].split(b"\r\n") if l.lower().startswith(b"content-length")][0].split(b":")[1])
        if len(ide_buf) < end + 4 + size: break
        out.append(json.loads(ide_buf[end + 4:end + 4 + size]))
        ide_buf = ide_buf[end + 4 + size:]
    return out

def ide_handle(m):
    if "method" in m:
        seen.append((m["method"], m.get("params")))
        if "id" in m:
            f = answers.get(m["method"])
            ide_send({"jsonrpc": "2.0", "id": m["id"], "result": f(m.get("params") or {}) if f else None})
        return None
    return m

# ----- the CLI side -----
ws = None
ws_buf = b""

def ws_send(obj, opcode=1, raw=None):
    data = raw if raw is not None else json.dumps(obj).encode()
    mask = os.urandom(4)
    n = len(data)
    head = bytes([0x80 | opcode])
    if n < 126: head += bytes([0x80 | n])
    elif n < 65536: head += bytes([0x80 | 126]) + n.to_bytes(2, "big")
    else: head += bytes([0x80 | 127]) + n.to_bytes(8, "big")
    ws.sendall(head + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))

def ws_frames():
    global ws_buf
    out = []
    while len(ws_buf) >= 2:
        n = ws_buf[1] & 127; pos = 2
        if n == 126: n = int.from_bytes(ws_buf[2:4], "big"); pos = 4
        elif n == 127: n = int.from_bytes(ws_buf[2:10], "big"); pos = 10
        if len(ws_buf) < pos + n: break
        out.append((ws_buf[0] & 15, ws_buf[pos:pos + n]))
        ws_buf = ws_buf[pos + n:]
    return out

cli_got = []           # what the CLI received: messages (dicts)

def pump(until, timeout=30.0):
    "Read both sides until until() or timeout."
    global ide_buf, ws_buf
    import time
    end = time.time() + timeout
    while not until() and time.time() < end:
        fds = [proc.stdout] + ([ws] if ws else [])
        r, _, _ = select.select(fds, [], [], 0.1)
        if proc.stdout in r:
            chunk = os.read(proc.stdout.fileno(), 65536)
            if not chunk: break
            ide_buf += chunk
            for m in ide_messages():
                x = ide_handle(m)
                if x is not None: answers_got.append(x)
        if ws and ws in r:
            chunk = ws.recv(1 << 20)
            if not chunk: break
            ws_buf += chunk
            for op, data in ws_frames():
                if op == 1: cli_got.append(json.loads(data))
                elif op == 10: cli_got.append({"pong": data.decode()})
                elif op == 8: cli_got.append({"closed": True})
    return until()

answers_got = []       # the extension's answers to the IDE's requests

def ide_request(method, params):
    i = ide_next[0]; ide_next[0] += 1
    ide_send({"jsonrpc": "2.0", "id": i, "method": method, "params": params})
    pump(lambda: any(a.get("id") == i for a in answers_got), 120)
    return next((a for a in answers_got if a.get("id") == i), None)

def connect(token, protocol=True):
    s = socket.create_connection(("127.0.0.1", port))
    key = base64.b64encode(os.urandom(16)).decode()
    req = "GET / HTTP/1.1\r\nHost: 127.0.0.1:%d\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: %s\r\nSec-WebSocket-Version: 13\r\n" % (port, key)
    if protocol: req += "Sec-WebSocket-Protocol: mcp\r\n"
    if token is not None: req += "x-claude-code-ide-authorization: %s\r\n" % token
    s.sendall((req + "\r\n").encode())
    resp = b""
    while b"\r\n\r\n" not in resp:
        c = s.recv(4096)
        if not c: break
        resp += c
    return s, key, resp.decode(errors="replace")

def cli_wait(pred, timeout=20):
    return pump(lambda: any(pred(m) for m in cli_got), timeout)

def cli_find(pred):
    return next((m for m in cli_got if pred(m)), None)

# ----- the run -----
answers["editor/current"] = lambda p: {"path": "/work/a.qk", "line": 1, "col": 0, "start": [1, 0], "end": [2, 0], "text": "two\n", "dirty": False}
answers["editor/text"] = lambda p: "old text\n"
answers["problems/list"] = lambda p: [{"path": "/work/a.qk", "line": 3, "col": 4, "severity": "error", "message": "bad thing"}]
answers["diff/review"] = lambda p: {"accepted": True, "text": p["right"] + "(edited)"}
answers["diff/close"] = lambda p: True
answers["diff/close_all"] = lambda p: 2

init = ide_request("initialize", {"folder": "/work", "path": here, "ide_version": "0.1.0", "settings": {}})
check(init is not None and sorted(init["result"]["commands"]) == ["claude.mention", "claude.open"], "initialize: its commands")
locks = glob.glob(os.path.join(home, ".claude", "ide", "*.lock"))
check(len(locks) == 1, "a lock file in ~/.claude/ide")
lock = json.load(open(locks[0]))
port = int(os.path.basename(locks[0])[:-5])
check(lock["workspaceFolders"] == ["/work"] and lock["transport"] == "ws" and lock["ideName"] == "Quirk IDE" and len(lock["authToken"]) > 10, "the lock's fields")
check(oct(os.stat(locks[0]).st_mode & 0o777) == "0o600", "the lock file only the user can read")
check(10000 <= port <= 65535, "a port in 10000-65535")

# Refused without the token.
s, key, resp = connect("wrong")
check(resp.startswith("HTTP/1.1 401"), "a wrong token refused (401)")
s.close()

ws, key, resp = connect(lock["authToken"])
want = base64.b64encode(hashlib.sha1((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest()).decode()
check(resp.startswith("HTTP/1.1 101") and ("Sec-WebSocket-Accept: " + want) in resp, "the upgrade (101, the accept key)")
check("Sec-WebSocket-Protocol: mcp" in resp, "the subprotocol echoed")

ws_send({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "test", "version": "1"}}})
cli_wait(lambda m: m.get("id") == 1)
r = cli_find(lambda m: m.get("id") == 1)
check(r and r["result"]["protocolVersion"] == "2025-06-18" and "tools" in r["result"]["capabilities"], "MCP initialize")
ws_send({"jsonrpc": "2.0", "method": "notifications/initialized"})
cli_wait(lambda m: m.get("method") == "selection_changed")
sel = cli_find(lambda m: m.get("method") == "selection_changed")
check(sel and sel["params"]["filePath"] == "/work/a.qk" and sel["params"]["selection"]["start"] == {"line": 1, "character": 0}
      and sel["params"]["text"] == "two\n" and sel["params"]["selection"]["isEmpty"] is False, "the selection told once initialized")

ws_send({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
cli_wait(lambda m: m.get("id") == 2)
names = [t["name"] for t in cli_find(lambda m: m.get("id") == 2)["result"]["tools"]]
check(all(n in names for n in ["openDiff", "getDiagnostics", "close_tab", "closeAllDiffTabs"]), "tools/list: " + ", ".join(names))

ws_send({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "getDiagnostics", "arguments": {"uri": "file:///work/a.qk"}}})
cli_wait(lambda m: m.get("id") == 3)
d = json.loads(cli_find(lambda m: m.get("id") == 3)["result"]["content"][0]["text"])
check(d[0]["uri"] == "file:///work/a.qk" and d[0]["diagnostics"][0]["severity"] == "Error"
      and d[0]["diagnostics"][0]["range"]["start"] == {"line": 3, "character": 4}, "getDiagnostics")

# openDiff with a big file (a 16-bit and a 64-bit frame length, masked): accepted.
big = "x = 1\n" * 20000
ws_send({"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "openDiff", "arguments": {
    "old_file_path": "/work/a.qk", "new_file_path": "/work/a.qk", "new_file_contents": big, "tab_name": "✻ [Claude Code] a.qk ⧉"}}})
cli_wait(lambda m: m.get("id") == 4, 60)
r = cli_find(lambda m: m.get("id") == 4)
review = next((p for (meth, p) in seen if meth == "diff/review"), None)
check(review and review["left"] == "old text\n" and review["right"] == big and review["title"] == "✻ [Claude Code] a.qk ⧉", "openDiff: a review asked of the IDE (120 KB, unicode title)")
check(r and r["result"]["content"][0]["text"] == "FILE_SAVED" and r["result"]["content"][1]["text"] == big + "(edited)", "openDiff accepted: FILE_SAVED and the text")

answers["diff/review"] = lambda p: {"accepted": False, "text": ""}
ws_send({"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "openDiff", "arguments": {
    "old_file_path": "/work/b.qk", "new_file_path": "/work/b.qk", "new_file_contents": "b\n", "tab_name": "b.qk"}}})
cli_wait(lambda m: m.get("id") == 5)
r = cli_find(lambda m: m.get("id") == 5)
check(r["result"]["content"][0]["text"] == "DIFF_REJECTED" and r["result"]["content"][1]["text"] == "b.qk", "openDiff rejected: DIFF_REJECTED")

ws_send({"jsonrpc": "2.0", "id": 6, "method": "tools/call", "params": {"name": "closeAllDiffTabs", "arguments": {}}})
cli_wait(lambda m: m.get("id") == 6)
check(cli_find(lambda m: m.get("id") == 6)["result"]["content"][0]["text"] == "CLOSED_2_DIFF_TABS", "closeAllDiffTabs")

ws_send({"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {"name": "nope", "arguments": {}}})
cli_wait(lambda m: m.get("id") == 7)
check(cli_find(lambda m: m.get("id") == 7)["result"].get("isError") is True, "an unknown tool: isError")

ws_send({"jsonrpc": "2.0", "id": 8, "method": "resources/list"})
cli_wait(lambda m: m.get("id") == 8)
check(cli_find(lambda m: m.get("id") == 8)["error"]["code"] == -32601, "an unknown method: -32601")

# A ping frame: its pong.
ws_send(None, opcode=9, raw=b"hi")
cli_wait(lambda m: "pong" in m)
check(cli_find(lambda m: "pong" in m) == {"pong": "hi"}, "a ping answered with a pong")

# The IDE's selection moved: told.
ide_send({"jsonrpc": "2.0", "method": "editor/selection", "params": {"path": "/work/c.qk", "start": [4, 2], "end": [4, 2], "text": ""}})
cli_wait(lambda m: m.get("method") == "selection_changed" and m["params"]["filePath"] == "/work/c.qk")
s2 = cli_find(lambda m: m.get("method") == "selection_changed" and m["params"]["filePath"] == "/work/c.qk")
check(s2 and s2["params"]["selection"]["isEmpty"] is True and s2["params"]["selection"]["end"] == {"line": 4, "character": 2}, "editor/selection → selection_changed")

# Insert At-Mention: the lines selected (2..3 ending at col 0 of line 2: line 1 only).
mention = ide_request("command/run", {"id": "claude.mention", "args": None})
cli_wait(lambda m: m.get("method") == "at_mentioned")
at = cli_find(lambda m: m.get("method") == "at_mentioned")
check(at and at["params"] == {"filePath": "/work/a.qk", "lineStart": 1, "lineEnd": 1}, "Insert At-Mention → at_mentioned")

# Open: claude in a terminal, told the port.
answers["terminal/open"] = lambda p: 1
ide_request("command/run", {"id": "claude.open", "args": None})
term = next((p for (meth, p) in seen if meth == "terminal/open"), None)
check(term and term["command"] == ["claude"] and term["env"]["CLAUDE_CODE_SSE_PORT"] == str(port), "Open: claude in a terminal tab with CLAUDE_CODE_SSE_PORT")

# A newer client replaces this one.
ws2, _, resp2 = connect(lock["authToken"])
check(resp2.startswith("HTTP/1.1 101"), "a second client connects")
cli_wait(lambda m: m.get("closed"), 10)
check(cli_find(lambda m: m.get("closed")) is not None, "the first one is closed")
ws.close(); ws = ws2; ws_buf = b""

# Exit: the lock file gone, the process ended.
ide_request("shutdown", None)
ide_send({"jsonrpc": "2.0", "method": "exit"})
try:
    code = proc.wait(timeout=10)
except subprocess.TimeoutExpired:
    proc.kill(); code = None
check(code == 0, "exit: the process ended (%s)" % code)
check(not os.path.exists(locks[0]), "exit: the lock file removed")

print("\n%d failed" % len(failures) if failures else "\nall passed")
sys.exit(1 if failures else 0)
