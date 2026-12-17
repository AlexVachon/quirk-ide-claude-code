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
json.dump({k: os.environ.get(k) for k in ["VIRTUAL_ENV", "QUIRK_HOME", "PATH", "CLAUDE_CODE_SSE_PORT"]},
          open(os.path.join(os.getcwd(), "env.json"), "w"))
session = sys.argv[sys.argv.index("--resume") + 1] if "--resume" in sys.argv else "fake-session"
started = False
n = 0
for line in sys.stdin:
    m = json.loads(line)
    if m.get("type") == "control_request" and m["request"]["subtype"] == "initialize":
        out({"type": "control_response", "response": {"subtype": "success", "request_id": m["request_id"], "response": {
            "commands": [{"name": "compact", "description": "Clear history but keep a summary", "argumentHint": "<instructions>"},
                         {"name": "review", "description": "Review a pull request", "aliases": ["rv"]}]}}})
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
        out({"type": "system", "subtype": "init", "session_id": session, "model": "fake-model", "permissionMode": mode})
    n += 1
    text = m["message"]["content"][-1]["text"]
    json.dump(m["message"]["content"], open(os.path.join(os.getcwd(), "content.json"), "w"))
    for piece in ["You said: ", "**" + text + "**"]:
        out({"type": "stream_event", "event": {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": piece}}})
    out({"type": "assistant", "message": {"content": [{"type": "text", "text": "You said: **" + text + "**"}]}})
    if text.startswith("no edit"):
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
