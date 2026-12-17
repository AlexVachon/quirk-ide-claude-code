# A stand-in for `claude -p --input-format stream-json --output-format
# stream-json` (the chat's tests): each user message gets streamed text,
# then an Edit of a.txt it asks permission for (can_use_tool); allowed,
# the file is changed. Its arguments go to argv.json (to see --resume), its
# environment's variables that matter to env.json.
import json, os, sys

def out(m):
    sys.stdout.write(json.dumps(m) + "\n")
    sys.stdout.flush()

json.dump(sys.argv[1:], open(os.path.join(os.getcwd(), "argv.json"), "w"))
json.dump({k: os.environ.get(k) for k in ["VIRTUAL_ENV", "QUIRK_HOME", "PATH", "CLAUDE_CODE_SSE_PORT", "CLAUDE_CODE_ENABLE_SDK_FILE_CHECKPOINTING"]},
          open(os.path.join(os.getcwd(), "env.json"), "w"))
session = sys.argv[sys.argv.index("--resume") + 1] if "--resume" in sys.argv else "fake-session"
# The models it offers (as initialize answers), what it runs as and its effort (--model, --effort; set_model, apply_flag_settings).
MODELS = [{"value": "default", "resolvedModel": "claude-opus-5-5", "displayName": "Default (recommended)", "description": "Opus 5.5 · For complex work",
           "supportsEffort": True, "supportedEffortLevels": ["low", "medium", "high"]},
          {"value": "opus", "resolvedModel": "claude-opus-5-5", "displayName": "Opus 5.5", "description": "For complex work",
           "supportsEffort": True, "supportedEffortLevels": ["low", "medium", "high"]},
          {"value": "sonnet", "resolvedModel": "claude-sonnet-5-5", "displayName": "Sonnet 5.5", "description": "Most efficient",
           "supportsEffort": True, "supportedEffortLevels": ["low", "medium", "high"]},
          {"value": "claude-haiku-4-5-20251001", "resolvedModel": "claude-haiku-4-5-20251001", "displayName": "Haiku 4.5", "description": "Fastest"}]
def resolved(v):
    return next((m["resolvedModel"] for m in MODELS if m["value"] == v), v)
model = resolved(sys.argv[sys.argv.index("--model") + 1]) if "--model" in sys.argv else "claude-opus-5-5"
effort = sys.argv[sys.argv.index("--effort") + 1] if "--effort" in sys.argv else "medium"
def record(name, value):
    json.dump(value, open(os.path.join(os.getcwd(), name + ".tmp"), "w"))
    os.replace(os.path.join(os.getcwd(), name + ".tmp"), os.path.join(os.getcwd(), name + ".json"))
started = False
n = 0
checkpoints = {}
ultracode = False
said = {}
sent_order = []
for line in sys.stdin:
    m = json.loads(line)
    if m.get("type") == "control_request" and m["request"]["subtype"] == "initialize":
        out({"type": "control_response", "response": {"subtype": "success", "request_id": m["request_id"], "response": {
            "commands": [{"name": "compact", "description": "Clear history but keep a summary", "argumentHint": "<instructions>"},
                         {"name": "review", "description": "Review a pull request", "aliases": ["rv"]}], "models": MODELS}}})
        continue
    if m.get("type") == "control_request" and m["request"]["subtype"] == "get_settings":
        out({"type": "control_response", "response": {"subtype": "success", "request_id": m["request_id"], "response": {
            "applied": {"model": model, "effort": effort if model != "claude-haiku-4-5-20251001" else None,
                        "ultracode": ultracode, "ultracodeAvailable": True}}}})
        continue
    if m.get("type") == "control_request" and m["request"]["subtype"] == "set_model":
        model = resolved(m["request"]["model"])
        record("set_model", m["request"])
        out({"type": "control_response", "response": {"subtype": "success", "request_id": m["request_id"], "response": {"model": model}}})
        continue
    if m.get("type") == "control_request" and m["request"]["subtype"] == "apply_flag_settings":
        if m["request"]["settings"].get("effortLevel") == "max":
            out({"type": "control_response", "response": {"subtype": "error", "request_id": m["request_id"], "error": "max isn't offered"}})
            continue
        effort = m["request"]["settings"].get("effortLevel", effort)
        ultracode = m["request"]["settings"].get("ultracode", ultracode)
        record("flag_settings", m["request"])
        out({"type": "control_response", "response": {"subtype": "success", "request_id": m["request_id"]}})
        continue
    if m.get("type") == "control_request" and m["request"]["subtype"] == "rewind_files":
        # (Rewind: a.txt as it was when that message came — its checkpoint)
        req = m["request"]
        snap = checkpoints.get(req["user_message_id"])
        apath = os.path.join(os.getcwd(), "a.txt")
        now = open(apath).read() if os.path.exists(apath) else None
        if req["user_message_id"] not in checkpoints:
            out({"type": "control_response", "response": {"subtype": "error", "request_id": m["request_id"], "error": "No checkpoint"}})
        elif req.get("dry_run"):
            changed = now != snap
            ins = len(set((now or "").splitlines()) - set((snap or "").splitlines())) if changed else 0
            dels = len(set((snap or "").splitlines()) - set((now or "").splitlines())) if changed else 0
            out({"type": "control_response", "response": {"subtype": "success", "request_id": m["request_id"], "response": {
                "canRewind": True, "filesChanged": [apath] if changed else [], "insertions": ins, "deletions": dels}}})
        else:
            if snap is None:
                if os.path.exists(apath): os.remove(apath)
            else:
                open(apath, "w").write(snap)
            record("rewind_files", req)
            out({"type": "control_response", "response": {"subtype": "success", "request_id": m["request_id"], "response": {"canRewind": True}}})
        continue
    if m.get("type") == "control_request" and m["request"]["subtype"] == "rewind_conversation":
        req = m["request"]
        record("rewind_conversation", req)
        uid = req["target_message_uuid"]
        gone = [u for u in sent_order[sent_order.index(uid):]] if uid in sent_order else []
        out({"type": "control_response", "response": {"subtype": "success", "request_id": m["request_id"], "response": {
            "rewound": bool(gone), "targetMessageUuid": uid, "prefillText": "<ide_selection>a note</ide_selection>\n" + said.get(uid, ""), "removedUserMessageUuids": gone}}})
        continue
    if m.get("type") == "control_request" and m["request"]["subtype"] == "interrupt":
        out({"type": "control_response", "response": {"subtype": "success", "request_id": m["request_id"]}})
        out({"type": "result", "subtype": "error_during_execution", "is_error": True, "result": "Interrupted"})
        continue
    if m.get("type") == "control_request" and m["request"]["subtype"] == "set_permission_mode":
        if m["request"]["mode"] == "auto" and os.path.exists(os.path.join(os.getcwd(), "no_auto")):
            out({"type": "control_response", "response": {"subtype": "error", "request_id": m["request_id"],
                                                          "error": "Auto mode is not available"}})
            continue
        json.dump(m["request"], open(os.path.join(os.getcwd(), "mode.tmp"), "w"))
        os.replace(os.path.join(os.getcwd(), "mode.tmp"), os.path.join(os.getcwd(), "mode.json"))
        out({"type": "control_response", "response": {"subtype": "success", "request_id": m["request_id"]}})
        continue
    if m.get("type") != "user":
        continue
    if not started:
        started = True
        mode = sys.argv[sys.argv.index("--permission-mode") + 1] if "--permission-mode" in sys.argv else "default"
        out({"type": "system", "subtype": "init", "session_id": session, "model": model, "permissionMode": mode})
    n += 1
    content = m["message"]["content"]
    if "--replay-user-messages" in sys.argv:
        # (echoed with its uuid, as the real one does: Rewind; a.txt checkpointed as it is now)
        uid = "user-%d" % n
        apath = os.path.join(os.getcwd(), "a.txt")
        checkpoints[uid] = open(apath).read() if os.path.exists(apath) else None
        said[uid] = content[-1].get("text", "") if content[-1].get("type") == "text" else ""
        sent_order.append(uid)
        out({"type": "user", "isReplay": True, "uuid": uid, "session_id": session, "parent_tool_use_id": None, "message": m["message"]})
    pictures = [c for c in content if c.get("type") == "image"]
    text = content[-1]["text"] if content[-1].get("type") == "text" else "%d picture%s" % (len(pictures), "" if len(pictures) == 1 else "s")
    json.dump(m["message"]["content"], open(os.path.join(os.getcwd(), "content.json"), "w"))
    for piece in ["You said: ", "**" + text + "**"]:
        out({"type": "stream_event", "event": {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": piece}}})
    out({"type": "assistant", "message": {"content": [{"type": "text", "text": "You said: **" + text + "**"}]}})
    if text.startswith("agent:") or text.startswith("agentbg:"):
        # A subagent: the Agent tool, its steps (parent_tool_use_id), its progress (task_*), then the Agent's result.
        bg = text.startswith("agentbg:")
        aid = "agent%d" % n
        out({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": aid, "name": "Agent",
                                                           "input": {"description": "Look around", "prompt": "List the files", "subagent_type": "general-purpose"}}]}})
        out({"type": "system", "subtype": "task_started", "task_id": "t%d" % n, "tool_use_id": aid, "description": "Look around", "is_backgrounded": bg})
        if bg:
            out({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": aid, "content": "Async agent launched"}]}})
        out({"type": "user", "parent_tool_use_id": aid, "message": {"content": [{"type": "text", "text": "List the files"}]}})
        out({"type": "assistant", "parent_tool_use_id": aid, "message": {"content": [{"type": "tool_use", "id": "s1-%d" % n, "name": "Bash", "input": {"command": "ls"}}]}})
        out({"type": "system", "subtype": "task_progress", "task_id": "t%d" % n, "tool_use_id": aid, "description": "Running ls"})
        out({"type": "stream_event", "parent_tool_use_id": aid, "event": {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": "IGNORED"}}})
        if text.endswith("wait"):            # (the test looks at it while it runs, then says go on)
            while True:                      # (requests meanwhile answered, as the real one does)
                w = json.loads(sys.stdin.readline())
                if w.get("type") != "control_request": break
                res = {"applied": {"model": model, "effort": effort}} if w["request"]["subtype"] == "get_settings" else {}
                out({"type": "control_response", "response": {"subtype": "success", "request_id": w["request_id"], "response": res}})
        out({"type": "user", "parent_tool_use_id": aid, "message": {"content": [{"type": "tool_result", "tool_use_id": "s1-%d" % n, "content": "a.txt\nb.txt"}]}})
        out({"type": "assistant", "parent_tool_use_id": aid, "message": {"content": [{"type": "tool_use", "id": "s2-%d" % n, "name": "Read", "input": {"file_path": "/x/nope.txt"}}]}})
        out({"type": "user", "parent_tool_use_id": aid, "message": {"content": [{"type": "tool_result", "tool_use_id": "s2-%d" % n, "is_error": True, "content": "File does not exist."}]}})
        out({"type": "assistant", "parent_tool_use_id": aid, "message": {"content": [{"type": "text", "text": "There are **two** files."}]}})
        out({"type": "system", "subtype": "task_notification", "task_id": "t%d" % n, "tool_use_id": aid, "status": "completed"})
        if not bg:
            out({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": aid, "content": [{"type": "text", "text": "There are two files."}]}]}})
        out({"type": "result", "subtype": "success", "is_error": False, "result": "done"})
        continue
    if text.startswith("no edit") or text.startswith("Fix this") or text.startswith("what are") or text.startswith("what is") or text.startswith("and @"):
        out({"type": "result", "subtype": "success", "is_error": False, "result": "done"})
        continue
    if text.split(":")[0] in ("bash", "ask", "plan"):
        # The newer cards: a command (with a suggestion), a question, a plan (with thinking and todos first).
        kind = text.split(":")[0]
        usage = {"input_tokens": 1000, "cache_read_input_tokens": 49000, "output_tokens": 100}
        if kind == "plan":
            for piece in ["Let me ", "think."]:
                out({"type": "stream_event", "event": {"type": "content_block_delta", "index": 0, "delta": {"type": "thinking_delta", "thinking": piece}}})
            out({"type": "stream_event", "event": {"type": "content_block_stop", "index": 0}})
            out({"type": "assistant", "message": {"usage": usage, "content": [{"type": "thinking", "thinking": "Let me think."}]}})
            todos = {"todos": [{"content": "Read it", "status": "completed", "activeForm": "Reading it"},
                               {"content": "Plan it", "status": "in_progress", "activeForm": "Planning it"},
                               {"content": "Do it", "status": "pending", "activeForm": "Doing it"}]}
            out({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "todo%d" % n, "name": "TodoWrite", "input": todos}]}})
            out({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "todo%d" % n, "content": "ok"}]}})
            name, inp, extra = "ExitPlanMode", {"plan": "1. Read it\n2. Do it"}, {}
        elif kind == "ask":
            name, inp, extra = "AskUserQuestion", {"questions": [{"question": "Which colour?", "header": "Colour", "multiSelect": False,
                                                                  "options": [{"label": "Red", "description": "Warm"}, {"label": "Blue", "description": "Cool"}]}]}, {}
        else:
            name, inp = "Bash", {"command": "npm test", "description": "Run the tests"}
            extra = {"permission_suggestions": [{"type": "addRules", "rules": [{"toolName": "Bash", "ruleContent": "npm test:*"}],
                                                 "behavior": "allow", "destination": "localSettings"}]}
        tid = "tool%d" % n
        out({"type": "assistant", "message": {"usage": usage, "content": [{"type": "tool_use", "id": tid, "name": name, "input": inp}]}})
        req = {"subtype": "can_use_tool", "tool_name": name, "input": inp, "tool_use_id": tid}
        req.update(extra)
        out({"type": "control_request", "request_id": "req%d" % n, "request": req})
        answer = json.loads(sys.stdin.readline())
        while answer.get("type") == "control_request":      # (asked meanwhile, as the real one answers: get_settings after a switch)
            sub = answer["request"]["subtype"]
            res = {"applied": {"model": model, "effort": effort}} if sub == "get_settings" else {}
            out({"type": "control_response", "response": {"subtype": "success", "request_id": answer["request_id"], "response": res}})
            answer = json.loads(sys.stdin.readline())
        json.dump(answer, open(os.path.join(os.getcwd(), "answer.tmp"), "w"))
        os.replace(os.path.join(os.getcwd(), "answer.tmp"), os.path.join(os.getcwd(), "answer.json"))     # (whole when it's seen)
        allowed = answer["response"]["response"]["behavior"] == "allow"
        out({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": tid, "is_error": not allowed,
                                                      "content": "line one\nline two" if allowed else "denied"}]}})
        out({"type": "result", "subtype": "success", "is_error": False, "result": "done",
             "modelUsage": {"fake-model": {"contextWindow": 100000}}})
        continue
    path = os.path.join(os.getcwd(), "a.txt")
    edit = {"file_path": path, "old_string": "one\n", "new_string": "uno\ndos\n"}
    tid = "tool%d" % n
    out({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": tid, "name": "Edit", "input": edit}]}})
    out({"type": "control_request", "request_id": "req%d" % n,
         "request": {"subtype": "can_use_tool", "tool_name": "Edit", "input": edit, "tool_use_id": tid}})
    answer = json.loads(sys.stdin.readline())
    allowed = answer["response"]["response"]["behavior"] == "allow"
    if allowed:
        t = open(path).read()
        open(path, "w").write(t.replace("one\n", "uno\ndos\n", 1))
    out({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": tid, "is_error": not allowed,
                                                  "content": "ok" if allowed else "denied"}]}})
    out({"type": "result", "subtype": "success", "is_error": False, "result": "done"})
