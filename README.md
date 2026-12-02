# Claude Code for Quirk IDE

This extension connects [Claude Code](https://code.claude.com) (the `claude`
CLI) to Quirk IDE, the way the VS Code extension does. It uses your own
`claude` login, with no API key.

- **Claude Code: Open** (Ctrl+Escape) runs `claude` in a terminal tab that is
  already connected to the IDE.
- Claude sees the file and the selection you're on: select some lines and
  ask about "this".
- **Claude Code: Insert At-Mention** (Ctrl+Alt+K) puts `@file#L3-7` for the
  lines you've selected into Claude's prompt.
- Claude's edits open as a diff tab with **Accept** and **Reject** buttons.
  You can change the proposed side before accepting. Saving it (Ctrl+S) also
  accepts. Closing the tab rejects.
- Claude can read the Problems panel (`getDiagnostics`), so it sees the
  errors its edit caused.

## How it works

This is the same protocol the VS Code extension uses:

- `main.qk` runs a WebSocket server on 127.0.0.1, in `src/ws.qk`.
- It writes `~/.claude/ide/<port>.lock`, which holds the port, the folder and
  an auth token. Only you can read the file.
- A `claude` that was started with `CLAUDE_CODE_SSE_PORT=<port>` connects,
  and so does a `claude` you start yourself in the folder and run `/ide` in.
  The two then speak MCP over the WebSocket.
- The IDE offers these tools (`src/mcp.qk`): `openDiff`, `close_tab`,
  `closeAllDiffTabs`, `getDiagnostics`, `openFile`, `getOpenEditors`,
  `getWorkspaceFolders`, `getCurrentSelection`, `checkDocumentDirty` and
  `saveDocument`.
- The IDE sends Claude two notifications: `selection_changed` and
  `at_mentioned`.

The extension runs where the folder is (`where = "workspace"`). For a WSL
folder, that's inside the distro, next to the `claude` you use there.

## Settings

| setting | |
|---|---|
| `extensions.claude-code.command` | the command to run in place of `claude`, e.g. `"claude --model opus"` |

## Testing

```
python3 tests/drive.py
```

The test plays both sides, the IDE and the CLI. It checks:
- the lock file;
- that a wrong token is refused;
- the WebSocket upgrade;
- MCP initialize and tools/list;
- `getDiagnostics`;
- `openDiff`, accepted (with a 120 KB file) and rejected;
- pings;
- that a selection change reaches Claude;
- the @-mention;
- **Open**;
- a second client replacing the first;
- that the lock file is removed on exit.

It uses a temporary HOME, so your real `~/.claude/ide` is left alone.
