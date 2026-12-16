# Claude Code for Quirk IDE

This extension connects [Claude Code](https://code.claude.com) (the `claude`
CLI) to Quirk IDE, the way the VS Code extension does. It uses your own
`claude` login, with no API key.

- **Claude Code: Open** (Ctrl+Escape, or the spark button on the tabs' row)
  opens the chat to the right of the current file, as VS Code does. Type
  in the box at the bottom: Enter sends, Shift+Enter starts a new line.
  Claude's answer streams in, each tool it uses is a line, and before it
  edits a file or runs a command it asks with a card: **Allow**, **Deny**,
  and for an edit **View changes** (a diff).
- Each message tells Claude the file you're on, or the lines you've
  selected, as VS Code's does. The chip over the box shows which
  (`main.qk:3-7`); click it to stop sending it.
- Type `/` for Claude Code's slash commands (its own, your skills and
  plugins'), with what each does: Up / Down, then Tab or Enter.
- Type `@` to mention files, as many as you like: it lists the folder's
  files (the ones Ctrl+P finds), typing narrows them, Tab or Enter puts
  `@src/main.qk` in. `@file#L3-7` means those lines. Each mention tells
  Claude the file's full path, and the lines themselves for a range.
- The chat's header: **+N -M** (the lines its edits added and removed;
  click it for the files), the clock (this folder's past conversations,
  listed in the chat: newest first, a search box, × deletes one — asked
  first; a row clicked shows it and continues it; the clock again: back)
  and ⊕ (a new conversation). **Stop** interrupts it.
- **Up** / **Down** in the prompt go through what you typed before (in
  this chat and the folder's recent conversations), as in a shell.
- Claude sees the file and the selection you're on: select some lines and
  ask about "this".
- **Claude Code: Insert At-Mention** (Ctrl+Alt+K) puts `@file#L3-7` for the
  lines you've selected into the chat's prompt (with the chat open), or
  tells a terminal Claude.
- Claude's edits open as a diff tab with **Accept** and **Reject** buttons.
  You can change the proposed side before accepting. Saving it (Ctrl+S) also
  accepts. Closing the tab rejects.
- Claude can read the Problems panel (`getDiagnostics`), so it sees the
  errors its edit caused.
- Claude runs in the folder's chosen environment (**Python: Select
  Interpreter**, **Quirk: Select Environment**): its Bash tool finds the
  same `python` and `quirk` as your terminals and F5 (the environment's
  `bin` first on `PATH`, `VIRTUAL_ENV` / `QUIRK_HOME` set). Pick another
  and the chat's Claude Code starts again with it, the same conversation
  resumed (after the current turn, if it's working). A terminal Claude
  (`useTerminal`) gets it when it starts.
- Snippets for Claude Code's own files. In Markdown: `claude-md` (a
  CLAUDE.md), `claude-skill` (a skill's SKILL.md), `claude-command` (a slash
  command in `.claude/commands`), `claude-agent` (a subagent in
  `.claude/agents`). In JSON: `claude-hook` and `claude-permissions`
  (`.claude/settings.json`), `claude-mcp` (a server in `.mcp.json`).

## How it works

It's laid out as **Extensions: New Extension...** makes one (its
`extension.toml` explains each key), so it's also the bigger example of
an extension: commands, a view of its own, snippets, the environment.

The chat (`src/chat.qk`) runs `claude -p --input-format stream-json
--output-format stream-json --permission-prompt-tool stdio`: what you type
goes in as user messages, and its permission questions come back as
`can_use_tool` control requests the cards answer. It starts when the chat
opens (nothing is sent until you type) and is asked `initialize`, whose
answer lists the slash commands. A message starts with an
`<ide_selection>` or `<ide_opened_file>` note when there's a file, and an
`<ide_mention>` note for each `@file`. The IDE draws the chat:
the extension sends it a tree of nodes (`view_set`, `view_patch` in the
extension library).

The connection to the IDE is the same protocol the VS Code extension uses:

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
| `extensions.claude-code.useTerminal` | `true`: Open runs Claude Code's own terminal UI in a tab, not the chat |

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
- the chat, against a fake `claude` (`tests/fake_claude.py`): a message
  streamed back, a permission card allowed (the file edited, +2 -1 in the
  header) and denied, a past conversation resumed (`--resume`), a new chat;
- **Open** with `useTerminal`;
- a second client replacing the first;
- that the lock file is removed on exit.

It uses a temporary HOME, so your real `~/.claude/ide` is left alone.
