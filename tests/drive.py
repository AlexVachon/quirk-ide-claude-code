# End-to-end test of the Claude Code extension: this script is both the IDE
# (JSON-RPC on the extension's stdin / stdout) and the claude CLI (a
# WebSocket client that finds the IDE through the lock file). HOME is a
# temporary folder: the real ~/.claude/ide is left alone.
#   python3 tests/drive.py        (from this folder; quirk on PATH)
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

NO_METHOD = object()

def ide_handle(m):
    if "method" in m:
        seen.append((m["method"], m.get("params")))
        if "id" in m:
            f = answers.get(m["method"])
            got = f(m.get("params") or {}) if f else None
            if got is NO_METHOD:                # (an older IDE: it hasn't this request)
                ide_send({"jsonrpc": "2.0", "id": m["id"], "error": {"code": -32601, "message": "no such method " + m["method"]}})
            else:
                ide_send({"jsonrpc": "2.0", "id": m["id"], "result": got})
        return None
    return m

# ----- the CLI side -----
ws = None
ws_buf = b""

def ws_send(obj, opcode=1, raw=None, sock=None):
    data = raw if raw is not None else json.dumps(obj).encode()
    mask = os.urandom(4)
    n = len(data)
    head = bytes([0x80 | opcode])
    if n < 126: head += bytes([0x80 | n])
    elif n < 65536: head += bytes([0x80 | 126]) + n.to_bytes(2, "big")
    else: head += bytes([0x80 | 127]) + n.to_bytes(8, "big")
    (sock or ws).sendall(head + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))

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

fake = os.path.join(here, "tests", "fake_claude.py")
init = ide_request("initialize", {"folder": "/work", "path": here, "ide_version": "0.1.0", "settings": {"command": "python3 " + fake},
                                  "environment": {"path": ["/venv-a/bin"], "vars": {"VIRTUAL_ENV": "/venv-a"}}})
check(init is not None and sorted(init["result"]["commands"]) == ["claude.fix", "claude.mention", "claude.new_tab", "claude.open"], "initialize: its commands")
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

# A second CLI (another chat's, a terminal's) connected too: each answered on its own connection, the first kept.
def ws2_read(sock, want_id, timeout=10):
    import time
    buf = b""; end = time.time() + timeout
    sock.settimeout(0.2)
    while time.time() < end:
        try:
            chunk = sock.recv(1 << 16)
        except socket.timeout:
            pump(lambda: False, 0.1)                               # (the extension's side handled meanwhile)
            continue
        if not chunk: return None
        buf += chunk
        while len(buf) >= 2:
            n = buf[1] & 127; pos = 2
            if n == 126: n = int.from_bytes(buf[2:4], "big"); pos = 4
            if len(buf) < pos + n: break
            data = buf[pos:pos + n]; buf = buf[pos + n:]
            try:
                m = json.loads(data)
            except Exception:
                continue
            if m.get("id") == want_id: return m
    return None
ws2, key2, resp2 = connect(lock["authToken"])
check(resp2.startswith("HTTP/1.1 101"), "a second CLI connected")
ws_send({"jsonrpc": "2.0", "id": 77, "method": "ping"}, sock=ws2)
check(ws2_read(ws2, 77) is not None, "... answered on its own connection")
del cli_got[:]
ws_send({"jsonrpc": "2.0", "id": 78, "method": "ping"})
check(cli_wait(lambda m: m.get("id") == 78) and not any(m.get("id") == 77 for m in cli_got) and not any(m.get("closed") for m in cli_got),
      "... the first still connected, answered on its own (not given the second's)")
ws2.close()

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

# ----- the chat (Open): a view beside the file, claude -p in stream-json -----
work = tempfile.mkdtemp(prefix="claude-chat-")
open(os.path.join(work, "a.txt"), "w").write("one\ntwo\n")
ide_send({"jsonrpc": "2.0", "method": "folder/changed", "params": {"folder": work}})
view = {"root": None}

def find(n, key):
    if not isinstance(n, dict): return None
    if n.get("key") == key: return n
    for c in n.get("children", []) + ([n["child"]] if "child" in n else []) + ([n["toolbar"]] if "toolbar" in n else []) + ([n["header"]] if "header" in n else []):
        f = find(c, key)
        if f: return f
    return None

others = {}            # the other chats' views (Open in New Tab): id -> root

def apply_views():
    "The view/set and view/patch seen so far applied (as the IDE does)."
    for meth, p in seen:
        vid = (p or {}).get("id", "claude.chat") if isinstance(p, dict) else "claude.chat"
        if meth == "view/set" and vid != "claude.chat": others[vid] = p["root"]
        elif meth == "view/set": view["root"] = p["root"]
        elif meth == "view/patch" and (others.get(vid) if vid != "claude.chat" else view["root"]):
            n = find(others[vid] if vid != "claude.chat" else view["root"], p["key"])
            if n is None: continue
            n.update(p.get("props", {}))
            if "children" in p: n["children"] = p["children"]
            if "append" in p: n.setdefault("children", []).extend(p["append"])
    del seen[:]

def all_keys(n):
    out = [n.get("key", "")]
    for c in n.get("children", []) + ([n["child"]] if "child" in n else []):
        out += all_keys(c)
    return out

def texts(n):
    "Every text in the tree under n (spans joined)."
    if not isinstance(n, dict): return []
    out = []
    if "text" in n: out.append(str(n["text"]))
    if "spans" in n: out.append("".join(s["text"] for s in n["spans"]))
    for c in n.get("children", []) + ([n["child"]] if "child" in n else []) + ([n["toolbar"]] if "toolbar" in n else []) + ([n["header"]] if "header" in n else []):
        out += texts(c)
    return out

def view_event(key, event, value="", vid="claude.chat"):
    ide_send({"jsonrpc": "2.0", "method": "view/event", "params": {"id": vid, "key": key, "event": event, "value": value}})

def wait_view(pred, timeout=30):
    def ok():
        apply_views()
        return view["root"] is not None and pred(view["root"])
    return pump(ok, timeout)

def wait_until(cond, timeout=30):
    "cond() true (the extension's messages handled meanwhile)."
    def ok():
        apply_views()
        return cond()
    return pump(ok, timeout)

answers["view/open"] = lambda p: True
ide_request("command/run", {"id": "claude.open", "args": None})
opened = next((p for (meth, p) in seen if meth == "view/open"), None)
check(opened and opened["id"] == "claude.chat" and opened["beside"] is True, "Open: the chat view, beside the file")
check(wait_view(lambda r: find(r, "prompt") is not None and find(r, "history") is not None and find(r, "new") is not None),
      "the chat: a prompt, history and new-chat buttons")
check(find(view["root"], "changes") is None, "no +/- before anything changed")
check(wait_view(lambda r: len(find(r, "prompt").get("completions", [])) == 3), "the slash commands (initialize) for the prompt's completion")
check(find(view["root"], "prompt")["completions"][0][0] == "compact" and find(view["root"], "prompt")["completions"][2][0] == "rv", "their names, descriptions and aliases")

view_event("prompt", "submit", "hello")
check(wait_view(lambda r: any("Allow Claude to use Edit?" in t for t in texts(r))), "a message sent: streamed back, then a permission card")
check(any(t == "You said: **hello**" for t in texts(view["root"])), "the streamed text, whole")
check(any(t == "hello" for t in texts(view["root"])), "the user's message in the transcript")
content = json.load(open(os.path.join(work, "content.json")))
check(len(content) == 2 and content[0]["text"].startswith("<ide_selection>The user selected the lines 2 to 2 from /work/a.qk:\ntwo\n")
      and content[1]["text"] == "hello", "the message tells Claude the file and the lines selected")
check(any(t == "◉ a.qk:2" for t in texts(view["root"])), "the context chip: a.qk:2")
argv = json.load(open(os.path.join(work, "argv.json")))
check("--input-format" in argv and "stream-json" in argv and "--permission-prompt-tool" in argv and "--resume" not in argv, "claude -p in stream-json, permissions asked of the IDE")
cenv = json.load(open(os.path.join(work, "env.json")))
check(cenv["VIRTUAL_ENV"] == "/venv-a" and cenv["PATH"].startswith("/venv-a/bin:") and cenv["CLAUDE_CODE_SSE_PORT"] == str(port),
      "claude runs in the folder's environment (its bin first on PATH, after the login shell's start-up)")
card = next(n for n in find(view["root"], "messages")["children"] if any("Allow Claude to use Edit?" in t for t in texts(n)))
allow = find(card, next(k for k in all_keys(card) if k.startswith("allow:")))
view_event(allow["key"], "click")
check(wait_view(lambda r: find(r, "changes") is not None), "allowed: the edit counted (+/- in the header)")
spans = "".join(s["text"] for s in find(view["root"], "changes")["spans"])
check(spans == "+2 -1", "the header's +/-: " + spans)
check(open(os.path.join(work, "a.txt")).read() == "uno\ndos\ntwo\n", "allowed: the file changed")
check(any(t.startswith("Allowed Edit") for t in texts(view["root"])), "the card says it was allowed")
check(wait_view(lambda r: find(r, "send") is not None), "done: Send again (not Stop)")

# Denied: nothing changes.
ide_send({"jsonrpc": "2.0", "method": "editor/selection", "params": {"path": "/work/b.qk", "start": [0, 0], "end": [0, 0], "text": ""}})
check(wait_view(lambda r: any(t == "◉ b.qk" for t in texts(r))), "another file: the chip follows it")
view_event("context", "click")
check(wait_view(lambda r: any(t == "○ b.qk" for t in texts(r))), "the chip clicked: not sent")
view_event("prompt", "submit", "again")
check(wait_view(lambda r: len([t for t in texts(r) if "Allow Claude to use Edit?" in t]) == 1), "a second card")
card = next(n for n in find(view["root"], "messages")["children"] if any("Allow Claude to use Edit?" in t for t in texts(n)))
deny = next(k for k in all_keys(card) if k.startswith("deny:"))
view_event(deny, "click")
check(wait_view(lambda r: any(t.startswith("Denied Edit") for t in texts(r))), "denied: the card says so")
content = json.load(open(os.path.join(work, "content.json")))
check(len(content) == 1 and content[0]["text"] == "again", "the chip off: no file told")
view_event("context", "click")
ide_send({"jsonrpc": "2.0", "method": "editor/selection", "params": {"path": "/work/b.qk", "start": [0, 0], "end": [0, 0], "text": ""}})
check(open(os.path.join(work, "a.txt")).read() == "uno\ndos\ntwo\n", "denied: the file left alone")

# The mode: Shift+Tab in the prompt (and its button) — Claude Code told.
check(any(t == "● Ask before edits" for t in texts(view["root"])), "the mode: Ask before edits")
view_event("prompt", "key", "shift+tab")
check(wait_view(lambda r: any(t == "● Edit automatically" for t in texts(r))), "Shift+Tab: Edit automatically")
check(wait_until(lambda: os.path.exists(os.path.join(work, "mode.json"))) and json.load(open(os.path.join(work, "mode.json")))["mode"] == "acceptEdits",
      "Claude Code told: set_permission_mode acceptEdits")
view_event("mode", "click")
check(wait_view(lambda r: any(t == "● Plan mode" for t in texts(r))), "the mode's button: Plan mode")
view_event("mode", "click")
check(wait_view(lambda r: any(t == "● Auto mode" for t in texts(r))), "the mode's button: Auto mode")
check(wait_until(lambda: json.load(open(os.path.join(work, "mode.json")))["mode"] == "auto"), "Claude Code told: set_permission_mode auto")
view_event("mode", "click")
check(wait_view(lambda r: any(t == "● Ask before edits" for t in texts(r))), "the mode's button: round to Ask before edits")
# Auto mode refused (turned off for the account): the mode before it is back, the reason shown.
open(os.path.join(work, "no_auto"), "w").write("")
for _ in range(3): view_event("mode", "click")
check(wait_view(lambda r: any(t == "Claude Code didn't switch modes: Auto mode is not available" for t in texts(r))), "auto refused: the reason shown")
check(wait_view(lambda r: any(t == "● Plan mode" for t in texts(r))), "auto refused: back to Plan mode")
os.remove(os.path.join(work, "no_auto"))
view_event("mode", "click")
view_event("mode", "click")
check(wait_view(lambda r: any(t == "● Ask before edits" for t in texts(r))), "then round to Ask before edits")

# The model and its effort: one chip in the prompt's toolbar; clicked, VS Code's popover over the prompt — the models
# (what each is for, ✓ the one in force), the effort as a slider, Ultracode as a switch; each switched at once.
def chip(r):
    n = find(r, "models")
    return "".join(s["text"] for s in n["spans"]) if n else None
def popped(r, key):
    return find(r, key)
check(wait_view(lambda r: chip(r) == "Opus 5.5 Medium"), "the model's chip in the prompt's toolbar: Opus 5.5 Medium (get_settings)")
pops = []
answers["view/popover"] = lambda p: pops.append(p) or True
answers["view/popover_close"] = lambda p: pops.append("closed") or True
view_event("models", "click")
check(pump(lambda: len(pops) > 0, 10), "the chip clicked: a popover")
pop = pops[-1]
check(pop["view"] == "claude.chat" and pop["key"] == "prompt" and pop["id"] == "models_popover", "... over the prompt")
t = texts(pop["root"])
check(t[0] == "Select a model" and "Sonnet 5.5" in t and "Most efficient" in t, "... \"Select a model\", the models and what each is for")
check(texts(find(pop["root"], "model:opus"))[-1] == "✓" and texts(find(pop["root"], "model:sonnet"))[-1] == "", "... ✓ the one in force")
sl = find(pop["root"], "effort_level")
check(sl and sl["kind"] == "slider" and sl["steps"] == 3 and sl["value"] == 1, "... the effort a slider of the model's levels, at Medium")
check(any(x == "Effort (Medium)" for x in texts(pop["root"])), "... \"Effort (Medium)\"")
tg = find(pop["root"], "ultracode")
check(tg and tg["kind"] == "toggle" and tg["value"] is False, "... Ultracode a switch, off")
# The slider moved to High: apply_flag_settings, the chip and the popover say so.
del pops[:]
view_event("effort_level", "change", "2")
check(wait_until(lambda: os.path.exists(os.path.join(work, "flag_settings.json"))
      and json.load(open(os.path.join(work, "flag_settings.json")))["settings"] == {"effortLevel": "high"}), "the slider moved: apply_flag_settings high")
check(wait_view(lambda r: chip(r) == "Opus 5.5 High"), "... the chip: Opus 5.5 High")
check(pump(lambda: any(isinstance(p, dict) and any(x == "Effort (High)" for x in texts(p["root"])) for p in pops), 10), "... the popover again: Effort (High)")
# Ultracode on.
del pops[:]
view_event("ultracode", "change", "true")
check(wait_until(lambda: json.load(open(os.path.join(work, "flag_settings.json")))["settings"] == {"ultracode": True}), "Ultracode on: apply_flag_settings ultracode")
check(pump(lambda: any(isinstance(p, dict) and find(p["root"], "ultracode")["value"] is True for p in pops), 10), "... the switch on")
view_event("ultracode", "change", "false")
check(wait_until(lambda: json.load(open(os.path.join(work, "flag_settings.json")))["settings"] == {"ultracode": False}), "... and off again")
# A model picked: set_model, the popover closed, the chip says it.
del pops[:]
view_event("model:sonnet", "click")
check(wait_until(lambda: os.path.exists(os.path.join(work, "set_model.json")) and json.load(open(os.path.join(work, "set_model.json")))["model"] == "sonnet"),
      "a model picked in the popover: set_model sonnet")
check(pump(lambda: "closed" in pops, 10), "... the popover closed")
check(wait_view(lambda r: chip(r) == "Sonnet 5.5 High"), "... the chip: Sonnet 5.5 High")
view_event("models_popover", "closed")
# A model without effort: the chip has none, nor the popover a slider.
view_event("model:claude-haiku-4-5-20251001", "click")
check(wait_view(lambda r: chip(r) == "Haiku 4.5"), "Haiku 4.5: no effort on the chip")
del pops[:]
view_event("models", "click")
def last_pop():
    got = [p for p in pops if isinstance(p, dict)]
    return got[-1] if got else None
check(pump(lambda: last_pop() is not None, 10) and find(last_pop()["root"], "effort_level") is None, "... nor a slider in the popover")
view_event("model:sonnet", "click")
check(wait_view(lambda r: chip(r) == "Sonnet 5.5 High" or chip(r) == "Sonnet 5.5 Medium"), "back to Sonnet 5.5")
# An IDE without popovers: the menu of models under the chip.
answers["view/popover"] = lambda p: NO_METHOD
picks = []
answers["input/menu"] = lambda p: (picks.append(p), 3)[1]
view_event("models", "click")
check(pump(lambda: len(picks) > 0, 10) and wait_view(lambda r: chip(r) == "Haiku 4.5"), "no popovers in the IDE: the menu instead — Haiku 4.5 picked")
check(picks and picks[0]["key"] == "pick_model" and [(i["text"], i["checked"]) for i in picks[0]["items"]][2] == ("Sonnet 5.5", True), "... ✓ the one in force")
answers["input/menu"] = lambda p: 2
view_event("models", "click")
check(wait_view(lambda r: chip(r) is not None and chip(r).startswith("Sonnet 5.5")), "... back to Sonnet 5.5")
answers["view/popover"] = lambda p: pops.append(p) or True

# A command: the card has Claude Code's suggestion; "don't ask again" sends it back.
view_event("prompt", "submit", "bash: run it")
check(wait_view(lambda r: any("Allow Claude to use Bash?" in t for t in texts(r))), "a command's card")
card = next(n for n in find(view["root"], "messages")["children"] if any("Allow Claude to use Bash?" in t for t in texts(n)))
check(any(t == "2  Yes, and don't ask again for `npm test` commands in this folder" for t in texts(card)), "its suggestion as a choice")
always = next(k for k in all_keys(card) if k.startswith("always:0:"))
view_event(always, "click")
check(wait_until(lambda: os.path.exists(os.path.join(work, "answer.json"))), "answered")
ans = json.load(open(os.path.join(work, "answer.json")))["response"]["response"]
check(ans["behavior"] == "allow" and ans["updatedPermissions"][0]["rules"][0]["ruleContent"] == "npm test:*", "the suggestion sent back (updatedPermissions)")
check(wait_view(lambda r: any(t.startswith("Always allowed Bash") for t in texts(r))), "the card: always allowed")
check(wait_view(lambda r: any(t == "⎿  line one" for t in texts(r))), "the command's row: its first line of output")
check(wait_view(lambda r: any(t.endswith("50% context") for t in texts(r))), "the toolbar: the model and the context used")
row = [k for k in all_keys(find(view["root"], "messages")) if k.startswith("open:")][-1]
view_event(row, "click")
check(wait_view(lambda r: any("$ npm test" in t for t in texts(r)) and any("line two" in t for t in texts(r))), "a row clicked: the command and its output")
os.remove(os.path.join(work, "answer.json"))

# A question: its options picked.
view_event("prompt", "submit", "ask: which")
check(wait_view(lambda r: any(t == "Which colour?" for t in texts(r))), "a question's card")
pick = next(k for k in all_keys(find(view["root"], "messages")) if k.startswith("pick:0:1:"))
view_event(pick, "click")
check(wait_until(lambda: os.path.exists(os.path.join(work, "answer.json"))), "answered")
ans = json.load(open(os.path.join(work, "answer.json")))["response"]["response"]
check(ans["behavior"] == "allow" and ans["updatedInput"]["answers"] == {"Which colour?": "Blue"}, "the answer sent: " + json.dumps(ans.get("updatedInput", {}).get("answers")))
check(wait_view(lambda r: any(t == "Colour: Blue" for t in texts(r))), "the card: what was answered")
os.remove(os.path.join(work, "answer.json"))

# A plan: thinking, the todos, then typed feedback keeps planning.
view_event("prompt", "submit", "plan: it")
check(wait_view(lambda r: any(t == "Claude's plan" for t in texts(r))), "a plan's card")
check(any(t.startswith("Thinking") for t in texts(view["root"])), "its thinking: a row")
check(any(t == "◉  Planning it" for t in texts(view["root"])) and any(t == "✓  Read it" for t in texts(view["root"])), "the todos: a checklist")
think = next(k for k in all_keys(find(view["root"], "messages")) if k.startswith("think:"))
view_event(think, "click")
check(wait_view(lambda r: any(t == "Let me think." for t in texts(r))), "Thinking clicked: its text")
view_event("prompt", "submit", "smaller steps")
check(wait_until(lambda: os.path.exists(os.path.join(work, "answer.json"))), "answered")
ans = json.load(open(os.path.join(work, "answer.json")))["response"]["response"]
check(ans["behavior"] == "deny" and "smaller steps" in ans["message"] and ans["interrupt"] is False, "typed while it waits: keep planning, with what was said")
check(wait_view(lambda r: any(t == "Kept planning" for t in texts(r))), "the card: kept planning")
os.remove(os.path.join(work, "answer.json"))
view_event("prompt", "submit", "plan: again")
check(wait_view(lambda r: len([t for t in texts(r) if t == "Claude's plan"]) == 1), "another plan")
go = next(k for k in all_keys(find(view["root"], "messages")) if k.startswith("plan:auto:"))
view_event(go, "click")
check(wait_until(lambda: os.path.exists(os.path.join(work, "answer.json"))), "answered")
ans = json.load(open(os.path.join(work, "answer.json")))["response"]["response"]
check(ans["behavior"] == "allow" and ans["updatedPermissions"][0]["mode"] == "acceptEdits", "approved: edits accepted (setMode)")
check(wait_view(lambda r: any(t == "● Edit automatically" for t in texts(r))), "the mode: Edit automatically")
for _ in range(3): view_event("mode", "click")
check(wait_view(lambda r: any(t == "● Ask before edits" for t in texts(r))), "the mode: back to Ask before edits")

# @-mentions: each file told (a range: its lines); Insert At-Mention into the chat's prompt.
os.makedirs(os.path.join(work, "sub"), exist_ok=True)
open(os.path.join(work, "sub", "b.txt"), "w").write("x\ny\nz\n")
view_event("prompt", "submit", "no edit: compare @a.txt and @sub/b.txt#L2-3, not @nope.txt")
check(wait_view(lambda r: any(t == "You said: **no edit: compare @a.txt and @sub/b.txt#L2-3, not @nope.txt**" for t in texts(r))), "a message with @-mentions answered")
content = json.load(open(os.path.join(work, "content.json")))
notes = [c["text"] for c in content if c["text"].startswith("<ide_mention>")]
check(len(notes) == 2 and ("the file " + os.path.join(work, "a.txt")) in notes[0], "@a.txt: the file told")
check("the lines 2 to 3 of " + os.path.join(work, "sub", "b.txt") + ":\ny\nz</ide_mention>" in notes[1], "@sub/b.txt#L2-3: its lines told")
check(content[-1]["text"].startswith("no edit: compare"), "the message itself last")

# Another environment chosen: claude started again with it, the conversation resumed.
ide_send({"jsonrpc": "2.0", "method": "environment/changed", "params": {"path": ["/q/bin"], "vars": {"QUIRK_HOME": "/q"}}})
pump(lambda: False, 1.0)
view_event("prompt", "submit", "no edit: which quirk?")
check(wait_view(lambda r: any(t == "You said: **no edit: which quirk?**" for t in texts(r))), "after the change: answered")
argv = json.load(open(os.path.join(work, "argv.json")))
cenv = json.load(open(os.path.join(work, "env.json")))
check("--resume" in argv and argv[argv.index("--resume") + 1] == "fake-session", "started again, the same conversation resumed")
check(cenv["QUIRK_HOME"] == "/q" and cenv["VIRTUAL_ENV"] is None and cenv["PATH"].startswith("/q/bin:"), "with the new environment")
mention = ide_request("command/run", {"id": "claude.mention", "args": None})
check(pump(lambda: any(m == "view/patch" and p["key"] == "prompt" and p.get("props", {}).get("insert") == "@/work/a.qk#L2 " for m, p in seen), 10),
      "Insert At-Mention with the chat open: @file#L2 into its prompt")
check(find(view["root"], "prompt").get("mentions") is True, "the prompt takes @-mentions")

# History: the past conversations in a popover under the clock, searched, one deleted; one clicked: shown, continued with --resume.
proj = os.path.join(home, ".claude", "projects", "".join(c if c.isalnum() else "-" for c in work))
os.makedirs(proj, exist_ok=True)
with open(os.path.join(proj, "old-one.jsonl"), "w") as f:
    f.write(json.dumps({"type": "user", "message": {"role": "user", "content": "what is two?"}}) + "\n")
    f.write(json.dumps({"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": "Two is 2."}]}}) + "\n")
with open(os.path.join(home, ".claude", "history.jsonl"), "w") as f:
    f.write(json.dumps({"display": "typed in the terminal", "project": work, "timestamp": 1}) + "\n")
    f.write(json.dumps({"display": "elsewhere", "project": "/other", "timestamp": 2}) + "\n")
with open(os.path.join(proj, "gone-one.jsonl"), "w") as f:
    f.write(json.dumps({"type": "user", "message": {"role": "user", "content": "delete me later"}}) + "\n")
pops.clear()
def hist_pop(pred):
    "The last history popover sent matches pred."
    def ok():
        got = [p for p in pops if isinstance(p, dict) and p.get("id") == "history_popover"]
        return bool(got) and pred(got[-1]["root"])
    return pump(ok, 10)
view_event("history", "click")
check(hist_pop(lambda r: find(r, "session:old-one") is not None and find(r, "session:gone-one") is not None),
      "history: the conversations in a popover")
hp = [p for p in pops if isinstance(p, dict) and p.get("id") == "history_popover"][-1]
check(hp["key"] == "history" and hp["view"] == "claude.chat" and hp.get("height", 0) > 0 and find(hp["root"], "history_search") is not None,
      "... under the clock, a search box over its list")
check(find(view["root"], "messages") is not None, "history: the transcript still there under it")
check("what is two?" in texts(find(hp["root"], "session:old-one")), "history: a row's title, its first prompt")
view_event("history_search", "change", "TWO what")
check(hist_pop(lambda r: find(r, "session:old-one") is not None and find(r, "session:gone-one") is None), "history: searched (every word, any case)")
view_event("history_search", "change", "nothing like it")
check(hist_pop(lambda r: find(r, "no_sessions") is not None), "history: nothing found, said")
view_event("history_search", "change", "")
answers["input/pick"] = lambda p: 0 if [i[0] for i in p["items"]] == ["Delete", "Cancel"] and "delete me later" in p["placeholder"] else -1
view_event("forget:gone-one", "click")
check(hist_pop(lambda r: find(r, "session:gone-one") is None and find(r, "session:old-one") is not None), "history: one deleted (asked first)")
check(not os.path.exists(os.path.join(proj, "gone-one.jsonl")), "history: its file gone")
view_event("session:old-one", "click")
check(wait_view(lambda r: any(t == "Two is 2." for t in texts(r))), "history: a past conversation shown")
check(pump(lambda: "closed" in pops, 10), "history: the popover closed")
hist = find(view["root"], "prompt").get("history", [])
check("no edit: which quirk?" in hist and "typed in the terminal" in hist and "elsewhere" not in hist,
      "the prompt's Up / Down: what was sent from the chat and typed in claude here (%s)" % hist[-3:])
check(os.path.exists(os.path.join(home, ".quirk-ide", "claude-code", "prompts.jsonl")), "what's sent: remembered")
check(find(view["root"], "changes") is None, "history: the counts cleared")
view_event("prompt", "submit", "no edit")
check(wait_view(lambda r: any(t == "You said: **no edit**" for t in texts(r))), "history: an answer")
view_event("prompt", "submit", "/compact")
check(wait_view(lambda r: any(t == "You said: **/compact**" for t in texts(r))), "a slash command sent")
content = json.load(open(os.path.join(work, "content.json")))
check(len(content) == 1 and content[0]["text"] == "/compact", "a slash command: sent alone, no file note")
check(wait_view(lambda r: any(t == "You said: **no edit**" for t in texts(r))), "history: continued")
argv = json.load(open(os.path.join(work, "argv.json")))
check(argv[argv.index("--resume") + 1] == "old-one", "history: claude --resume old-one")

# A long past conversation (its file read in pieces): titled from its start, its last messages shown.
with open(os.path.join(proj, "big-one.jsonl"), "w") as f:
    f.write(json.dumps({"type": "user", "message": {"role": "user", "content": "a long one"}}) + "\n")
    pad = "x" * 3000
    for i in range(5000):
        f.write(json.dumps({"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": "answer %d %s" % (i, pad)}]}}) + "\n")
# (an IDE without popovers: the list in the chat instead of the transcript)
answers["view/popover"] = lambda p: NO_METHOD
view_event("history", "click")
check(wait_view(lambda r: find(r, "session:big-one") is not None and find(r, "messages") is None), "history: a long one listed (no popovers: in the chat)")
answers["view/popover"] = lambda p: pops.append(p) or True
view_event("session:big-one", "click")
check(wait_view(lambda r: any(t.startswith("answer 4999 ") for t in texts(r))), "a long one: its last message shown")
shown = [t for t in texts(view["root"]) if t.startswith("answer ")]
check(len(shown) == 300 and shown[0].startswith("answer 4700 "), "a long one: its last 300 messages (%d)" % len(shown))
check(find(view["root"], "sessions") is None, "history: the list hidden again")
check(any(t.startswith("Earlier messages aren't shown") for t in texts(view["root"])), "a long one: the earlier ones noted")

# A subagent: its steps on the Agent's row — folded, what it's doing now and how many tools; opened, each step.
def agent_row(r):
    return next((n for n in find(r, "messages")["children"] if any(t.startswith("Agent  Look around") for t in texts(n))), None)
view_event("prompt", "submit", "agent: wait")
check(wait_view(lambda r: agent_row(r) is not None and "⎿  Running ls… · 1 tool use" in texts(agent_row(r))), "a subagent running: what it's doing, its tool uses")
check(not any("IGNORED" in t for t in texts(view["root"])), "a subagent's streamed text: not in the transcript")
view_event("prompt", "submit", "go on")
check(wait_view(lambda r: "⎿  There are two files. · 2 tool uses" in texts(agent_row(r))), "a subagent done: its result, its tool uses")
row = agent_row(view["root"])
check(not any(t.startswith("● Bash") for t in texts(row)), "folded: its steps not shown")
view_event(next(k for k in all_keys(row) if k.startswith("open:")), "click")
check(wait_view(lambda r: "● Bash  ls" in texts(agent_row(r))), "opened: each step (Bash ls)")
row = agent_row(view["root"])
check("● Read  /x/nope.txt" in texts(row) and any(t.endswith("File does not exist.") for t in texts(row)), "opened: a failed step and its error")
check("There are **two** files." in texts(row), "opened: what the subagent said last")
view_event("prompt", "submit", "agentbg:")
check(wait_view(lambda r: sum(1 for t in texts(r) if t == "⎿  Done (it ran in the background) · 2 tool uses") == 1),
      "a background subagent: done when its task says so, not when the Agent tool returned")

# New conversation: the transcript emptied.
view_event("new", "click")
check(wait_view(lambda r: not any("Two is 2." in t for t in texts(r)) and find(r, "empty") is not None), "new chat: the transcript emptied")
check(wait_until(lambda: "--model" in json.load(open(os.path.join(work, "argv.json")))), "new chat: claude started again")
argv = json.load(open(os.path.join(work, "argv.json")))
check(argv[argv.index("--model") + 1] == "sonnet" and "--effort" not in argv, "... with the model picked (--model sonnet; Haiku's no effort dropped it)")

# Open in New Tab: another chat, its own claude and view; what's sent there answered there, the first chat left as it is.
first_texts = list(texts(view["root"]))
ide_request("command/run", {"id": "claude.new_tab", "args": None})
check(wait_until(lambda: "claude.chat.2" in others and find(others["claude.chat.2"], "prompt") is not None), "Open in New Tab: a second chat's view")
view_event("prompt", "submit", "no edit: in the new tab", vid="claude.chat.2")
check(wait_until(lambda: any(t == "You said: **no edit: in the new tab**" for t in texts(others["claude.chat.2"]))), "... answered in it (its own claude)")
check(not any("in the new tab" in t for t in texts(view["root"])), "... the first chat untouched")
# Insert At-Mention: the chat used last (the new tab's).
del seen[:]
ide_request("command/run", {"id": "claude.mention", "args": None})
ok_m = pump(lambda: any(m == "view/patch" and isinstance(p, dict) and p.get("id") == "claude.chat.2" and p.get("key") == "prompt" for m, p in seen), 10)
check(ok_m, "Insert At-Mention: into the chat used last")
# Its tab closed: that chat ended; Open: the first again.
view_event("", "closed", vid="claude.chat.2")
del seen[:]
ide_request("command/run", {"id": "claude.open", "args": None})
ok_o = pump(lambda: any(m == "view/open" and isinstance(p, dict) and p.get("id") == "claude.chat" for m, p in seen), 10)
check(ok_o, "the new tab closed: Open shows the first chat")
ide_request("shutdown", None)
ide_send({"jsonrpc": "2.0", "method": "exit"})
try:
    code = proc.wait(timeout=10)
except subprocess.TimeoutExpired:
    proc.kill(); code = None
check(code == 0, "exit: the process ended (%s)" % code)
check(not os.path.exists(locks[0]), "exit: the lock file removed")

# The useTerminal setting: Open runs claude in a terminal tab, told the port.
proc = subprocess.Popen(["quirk", "run", "main.qk"], cwd=here, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
ide_buf = b""; seen[:] = []; answers_got[:] = []
ws.close(); ws = None                  # (the first one's socket: closed with it)
answers["terminal/open"] = lambda p: 1
ide_request("initialize", {"folder": "/work", "path": here, "ide_version": "0.1.0", "settings": {"useTerminal": True}})
ide_request("command/run", {"id": "claude.open", "args": None})
term = next((p for (meth, p) in seen if meth == "terminal/open"), None)
check(term and term["command"] == ["claude"] and "CLAUDE_CODE_SSE_PORT" in term["env"], "useTerminal: claude in a terminal tab with CLAUDE_CODE_SSE_PORT")
ide_request("shutdown", None)
ide_send({"jsonrpc": "2.0", "method": "exit"})
proc.wait(timeout=10)

# The initialPermissionMode setting: a new chat starts in it (any case), and claude with it.
proc = subprocess.Popen(["quirk", "run", "main.qk"], cwd=here, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
ide_buf = b""; seen[:] = []; answers_got[:] = []
ide_request("initialize", {"folder": "/work", "path": here, "ide_version": "0.1.0",
                           "settings": {"command": "python3 " + fake, "initialPermissionMode": "Auto"}})
work = tempfile.mkdtemp(prefix="claude-chat-")
ide_send({"jsonrpc": "2.0", "method": "folder/changed", "params": {"folder": work}})
view["root"] = None
ide_request("command/run", {"id": "claude.open", "args": None})
check(wait_view(lambda r: any(t == "● Auto mode" for t in texts(r))), "initialPermissionMode auto: the chat starts in Auto mode")
check(wait_until(lambda: os.path.exists(os.path.join(work, "argv.json")))
      and json.load(open(os.path.join(work, "argv.json")))[-2:] == ["--permission-mode", "auto"], "... and claude with --permission-mode auto")
ide_request("shutdown", None)
ide_send({"jsonrpc": "2.0", "method": "exit"})
proc.wait(timeout=10)

# Fix with Claude (a problem's lightbulb or right-click): the chat opened even with useTerminal, asked to fix it,
# the lines around it @-mentioned (and so sent with it).
proc = subprocess.Popen(["quirk", "run", "main.qk"], cwd=here, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
ide_buf = b""; seen[:] = []; answers_got[:] = []
terms = []
answers["terminal/open"] = lambda p: terms.append(p) or 1
work = tempfile.mkdtemp(prefix="claude-fix-")
with open(os.path.join(work, "a.qk"), "w") as f:
    f.write("".join("line %d\n" % i for i in range(1, 11)))
ide_request("initialize", {"folder": work, "path": here, "ide_version": "0.1.0",
                           "settings": {"command": "python3 " + fake, "useTerminal": True}})
view["root"] = None
ide_request("command/run", {"id": "claude.fix", "args": {"path": os.path.join(work, "a.qk"), "line": 4, "col": 2,
                                                         "message": "bad name 'x'\nmore", "severity": "error"}})
want = "Fix this error in @a.qk#L3-7 (line 5, col 3): bad name 'x'"
check(wait_view(lambda r: any(t == "You said: **" + want + "**" for t in texts(r))), "Fix with Claude: the chat asked to fix it")
check(terms == [], "... in the chat, not a terminal (useTerminal)")
content = json.load(open(os.path.join(work, "content.json")))
check(any("line 3" in c["text"] and "line 7" in c["text"] and "line 8" not in c["text"] for c in content[:-1]),
      "... lines 3-7 sent with it")
ide_request("command/run", {"id": "claude.fix", "args": None})
check(pump(lambda: any(m == "ide/message" and "no problem" in p["text"] for m, p in seen), 10), "no problem given: said so")

# Pictures: 📎 offers the folder's (not node_modules'), the one picked a chip (✕ drops it); sent as image blocks
# with an @-mentioned one, shown small in the message; one too big: said so, not sent.
import base64, shutil
icon = os.path.join(here, "icon.png")
shutil.copy(icon, os.path.join(work, "a.png"))
os.makedirs(os.path.join(work, "sub")); os.makedirs(os.path.join(work, "node_modules"))
with open(os.path.join(work, "sub", "b.jpg"), "wb") as f: f.write(b"\xff\xd8\xff\xe0 not really a jpeg")
shutil.copy(icon, os.path.join(work, "node_modules", "c.png"))
with open(os.path.join(work, "big.png"), "wb") as f: f.write(b"\0" * 3800000)
picks = []
answers["input/pick"] = lambda p: picks.append([r[0] for r in p["items"]]) or 2
view_event("attach", "click")
check(wait_view(lambda r: find(r, "unattach:0") is not None), "📎: a picture picked, its chip over the prompt")
check(find(find(view["root"], "prompt")["header"], "preview:0") is not None and find(find(view["root"], "prompt")["toolbar"], "preview:0") is None,
      "... in the prompt's header (wrapping: not the toolbar's buttons pushed)")
check(find(view["root"], "attachments").get("wrap") is True, "... a row that wraps")
check(picks == [["a.png", "big.png", "b.jpg"]], "... offered the folder's pictures, not node_modules' (%s)" % picks)
check("b.jpg" in "".join(texts(find(view["root"], "preview:0"))), "... the chip names it")
check(any(c.get("kind") == "image" and c.get("fit") == "cover" for c in find(view["root"], "preview:0")["children"][0]["children"]), "... its thumbnail")
view_event("attach", "click")
check(wait_view(lambda r: find(r, "unattach:0") is not None and find(r, "unattach:1") is None), "picked again: still one")
answers["input/pick"] = lambda p: 0
view_event("attach", "click")
check(wait_view(lambda r: find(r, "unattach:1") is not None), "another: two chips")
check("64×64" in texts(find(view["root"], "preview:1")),
      "... the PNG's size (%s)" % texts(find(view["root"], "preview:1")))
pops = []
answers["view/popover"] = lambda p: pops.append(p) or True
view_event("preview:1", "click")
check(pump(lambda: len(pops) == 1, 10) and pops[0].get("center") is True and pops[0]["root"] == {"kind": "image", "icon": os.path.join(work, "a.png"), "fit": "contain"},
      "a chip clicked: the picture big, in the chat's middle (%s)" % pops[:1])
view_event("preview", "closed")
view_event("unattach:1", "click")
check(wait_view(lambda r: find(r, "unattach:1") is None and find(r, "unattach:0") is not None), "✕: dropped (the preview's closed before it not taken for the chat's tab closed)")
view_event("prompt", "submit", "what are these? @a.png")
check(wait_view(lambda r: any(t == "You said: **what are these? @a.png**" for t in texts(r))), "sent with pictures: answered")
content = json.load(open(os.path.join(work, "content.json")))
pics = [c for c in content if c["type"] == "image"]
check([p["source"]["media_type"] for p in pics] == ["image/jpeg", "image/png"], "... the attached one, then the @-mentioned one")
check(pics[1]["source"]["data"] == base64.b64encode(open(icon, "rb").read()).decode(), "... base64, byte for byte")
check(content[-1] == {"type": "text", "text": "what are these? @a.png"} and not any("a.png" in c.get("text", "") for c in content[:-1]),
      "... the text last, no note for the picture")
check(find(view["root"], "unattach:0") is None, "... the chips gone")
def has_thumb(n, base, name):
    if not isinstance(n, dict): return False
    if n.get("kind") == "markdown" and n.get("base") == base and n.get("text") == "![%s](%s)" % (name, name): return True
    return any(has_thumb(c, base, name) for c in n.get("children", []) + ([n["child"]] if "child" in n else []))
check(has_thumb(view["root"], os.path.join(work, "sub"), "b.jpg"), "... shown small in the message (its folder the base: the IDE's path from WSL)")
view_event("prompt", "submit", "and @big.png")
check(pump(lambda: any(m == "ide/message" and "too big" in p["text"] for m, p in seen), 10), "too big: said so")
check(wait_view(lambda r: any(t == "You said: **and @big.png**" for t in texts(r))), "... the text sent all the same")
content = json.load(open(os.path.join(work, "content.json")))
check(not any(c["type"] == "image" for c in content), "... without it")
view_event("prompt", "picture", base64.b64encode(open(icon, "rb").read()).decode())
check(wait_view(lambda r: find(r, "unattach:0") is not None and "pasted-1.png" in "".join(texts(find(r, "preview:0")))),
      "a picture pasted (the IDE's \"picture\" event): attached as pasted-1.png")
check(find(view["root"], "prompt").get("pictures") is True, "... the prompt takes pictures")
view_event("prompt", "submit", "what is pasted?")
check(wait_view(lambda r: any(t == "You said: **what is pasted?**" for t in texts(r))), "... sent")
content = json.load(open(os.path.join(work, "content.json")))
pics = [c for c in content if c["type"] == "image"]
check(len(pics) == 1 and pics[0]["source"]["data"] == base64.b64encode(open(icon, "rb").read()).decode(), "... as the image pasted")
view_event("prompt", "picture", base64.b64encode(b"not a png").decode())
check(pump(lambda: any(m == "ide/message" and "can't be read" in p["text"] for m, p in seen), 10), "not a PNG: said so, not attached")

# Rewind: a message's button once claude has echoed it; clicked, a dry run, then the pick — the code and the
# conversation: a.txt as it was, the message and what came after gone, its text back in the prompt.
argv = json.load(open(os.path.join(work, "argv.json")))
cenv = json.load(open(os.path.join(work, "env.json")))
check("--replay-user-messages" in argv and cenv["CLAUDE_CODE_ENABLE_SDK_FILE_CHECKPOINTING"] == "1", "claude started with --replay-user-messages and file checkpoints")
with open(os.path.join(work, "a.txt"), "w") as f: f.write("one\n")
view_event("prompt", "submit", "change a.txt")
check(wait_view(lambda r: any(k.startswith("allow:") for k in all_keys(r))), "an edit asked")
view_event([k for k in all_keys(view["root"]) if k.startswith("allow:")][0], "click")
check(wait_until(lambda: open(os.path.join(work, "a.txt")).read() == "uno\ndos\n"), "... allowed: a.txt edited")
def user_key(r, text):
    def walk(n):
        if not isinstance(n, dict): return None
        if n.get("key", "").startswith("u") and any(t == text for t in texts(n)): return n["key"]
        for c in n.get("children", []) + ([n["child"]] if "child" in n else []):
            k = walk(c)
            if k: return k
        return None
    return walk(r)
check(wait_view(lambda r: user_key(r, "change a.txt") and ("rewind:" + user_key(r, "change a.txt")) in all_keys(r) and find(r, "stop") is None),
      "the message sent: a Rewind button")
key = user_key(view["root"], "change a.txt")
picks = []
answers["input/menu"] = lambda p: picks.append([r["text"] + " | " + r["detail"] for r in p["items"]] + ([] if p["key"].startswith("rewind:u") else ["BAD KEY " + p["key"]])) or 0
view_event("rewind:" + key, "click")
check(wait_until(lambda: os.path.exists(os.path.join(work, "rewind_conversation.json"))), "picked: the conversation rewound")
check(picks and picks[0][0] == "Rewind the code and the conversation | a.txt · +2 −1" and len(picks[0]) == 3,
      "... the pick offered the code and the conversation (a.txt · +2 −1), each alone (%s)" % picks)
check(json.load(open(os.path.join(work, "rewind_files.json")))["user_message_id"].startswith("user-"), "... the files rewound to that message")
check(open(os.path.join(work, "a.txt")).read() == "one\n", "... a.txt as it was")
check(wait_view(lambda r: user_key(r, "change a.txt") is None and find(r, "prompt").get("text") == "change a.txt"),
      "... the message gone from the transcript, its text back in the prompt")
check(user_key(view["root"], "what is pasted?") is not None, "... the ones before it kept")
view_event("prompt", "submit", "no edit: just talk")
check(wait_view(lambda r: user_key(r, "no edit: just talk") and ("rewind:" + user_key(r, "no edit: just talk")) in all_keys(r) and find(r, "stop") is None),
      "another message: its Rewind button")
picks[:] = []
view_event("rewind:" + user_key(view["root"], "no edit: just talk"), "click")
check(wait_view(lambda r: user_key(r, "no edit: just talk") is None), "no file changed since: rewound")
check(picks == [["Rewind the conversation | No file changed since"]], "... only the conversation offered (%s)" % picks)
ide_request("shutdown", None)
ide_send({"jsonrpc": "2.0", "method": "exit"})
proc.wait(timeout=10)

print("\n%d failed" % len(failures) if failures else "\nall passed")
sys.exit(1 if failures else 0)
