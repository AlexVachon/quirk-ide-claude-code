# Claude Code for Quirk IDE

This extension connects [Claude Code](https://code.claude.com) (the `claude`
CLI) to Quirk IDE, the way the VS Code extension does. It uses your own
`claude` login, with no API key.

## Installing

In Quirk IDE, open the Extensions view, find **Claude Code** under
AVAILABLE and click **Install**. Or use **⋯ → Install from Git URL…** with
`github.com/AlexVachon/quirk-ide-claude-code`. Needs the `claude` CLI on
your PATH.


- **Claude Code: Open** (Ctrl+Escape, or the spark button on the tabs' row)
  opens the chat to the right of the current file, as VS Code does. Type
  in the box at the bottom: Enter sends, Shift+Enter starts a new line.
- **Claude Code: Open in New Tab** opens another chat in a tab of its
  own, with its own Claude Code, so you can have several conversations
  going at once. Insert At-Mention and Fix with Claude go to the chat you
  used last. Closing a new tab ends its conversation (it stays in the
  past conversations).
- Claude's answer streams in. Each tool it uses is a row: a grey dot
  while it runs, then green or red, with a `⎿` line saying what came of
  it. Click a row to see the details: a command and its output, or what
  the tool was given and what it returned. An edit shows its change under
  its row as a diff (removed lines on red, added on green). The todo list
  is a checklist. Claude's thinking is a **Thinking** row; click it to
  read it.
- When Claude hands work to a subagent (the **Agent** tool), its row
  says what the subagent is doing now and how many tools it has used
  (`⎿  Running the tests… · 4 tool uses`), and how it ended once it's
  done; a subagent running in the background says so. Click the row to
  see each of its steps (green or red, with what came of each) and what
  it said last.
- **The permission mode**, under the prompt: **Ask before edits**, **Edit
  automatically**, **Plan mode** or **Auto mode**. Click it or press
  **Shift+Tab** for the next one. Claude Code switches at once, even in
  the middle of a turn. In Auto mode, Claude Code itself decides which
  tool calls are safe to run without asking; only the risky ones still
  get a card. If Claude Code refuses a mode (Auto mode turned off for
  your account, say), the chat says why and stays in the one before. The
  `initialPermissionMode` setting picks the mode a new chat starts in.
- Before it runs a command or edits a file (in Ask before edits), it asks
  with a card: **Yes**; Claude Code's own "don't ask again" choices (all
  edits this session, `npm test` commands in this folder...); **No**. An
  edit's card shows its change, and **View changes** opens it as a diff
  tab. To say no *and* tell Claude what to do instead, type in the box
  while the card waits.
- When Claude asks you a question, its options are rows to click. One
  click answers a single question; with several questions (or several
  answers allowed), click **Submit**. Type in the box for an answer of
  your own.
- In Plan mode, Claude's plan comes as a card: **Yes, and auto-accept
  edits**, **Yes, and manually approve edits** or **No, keep planning**.
  Type in the box to say what to change in it.
- The line over the box: a spinner and the seconds while Claude works
  ("Waiting for you" while a card waits). At its right, the model, its
  effort and how full its context is (`Opus 5.5 ▾  Medium effort ▾  23%
  context`). Click the model for the ones Claude Code offers, with what
  each is for; it switches at once, mid-conversation. Click the effort
  for the model's levels (Low, Medium, High). What you pick stays for
  the next chat (⊕).
- Each message tells Claude the file you're on, or the lines you've
  selected, as VS Code's does. The chip under the box shows which
  (`main.qk:3-7`); click it to stop sending it.
- Type `/` (or click **/**) for Claude Code's slash commands (its own,
  your skills and plugins'), with what each does: Up / Down, then Tab or
  Enter.
- Type `@` (or click **@**) to mention files, as many as you like: it
  lists the folder's files (the ones Ctrl+P finds), typing narrows them,
  Tab or Enter puts `@src/main.qk` in. `@file#L3-7` means those lines.
  Each mention tells Claude the file's full path, and the lines
  themselves for a range.
- The chat's header: the conversation's title (its first prompt), **+N -M** (the lines its edits added and removed;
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
- **Pictures**: the paperclip in the prompt's toolbar attaches one of the
  folder's pictures (PNG, JPEG, GIF, WebP), and so does an `@` of one
  (`@docs/screenshot.png`), and so does pasting one (Ctrl+V of a
  screenshot). Each attached picture is a chip over the prompt's text —
  its thumbnail, name and size, × to drop it — on as many lines as it
  takes; click one to see it big over the chat. Claude sees the picture
  itself.
- **The model**: the chip in the prompt's toolbar ("Opus 5.5 Medium")
  opens a panel over the prompt: the models (✓ the one in use), the
  effort as a slider, and Ultracode as a switch.
- **Rewind**: the button on a message you sent goes back to before it.
  Pick the code (the files Claude edited since, put back), the
  conversation (that message and the rest gone, its text back in the
  prompt) or both. Messages of a past conversation opened from the
  history have no button.
- **Fix with Claude**: in an error's quick fixes (the lightbulb, Ctrl+.)
  and on a problem's right-click in Problems. The chat opens and asks
  Claude to fix it, with the file and the lines around it
  (`@src/a.qk#L3-7`). While Claude is working, it goes into the prompt
  for you to send.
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

The chat (`src/chat.qk`, with its parts in `src/chat_*.qk`: the stream,
the tool rows, the modes and cards, questions and plans, the header and
toolbar, the history, the environment) runs `claude -p --input-format stream-json
--output-format stream-json --permission-prompt-tool stdio`: what you type
goes in as user messages, and its permission questions come back as
`can_use_tool` control requests the cards answer (a question's answers
go back in the tool's input, `answers`; "don't ask again" sends Claude
Code's suggestion back as `updatedPermissions`). The mode is
`--permission-mode` when it starts and `set_permission_mode` after. It starts when the chat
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
| `extensions.claude-code.initialPermissionMode` | the mode a new chat starts in: `"default"` (Ask before edits), `"acceptEdits"`, `"plan"` or `"auto"` |
| `extensions.claude-code.useTerminal` | `true`: Open runs Claude Code's own terminal UI in a tab, not the chat |

## Testing

```
python3 tests/drive.py
python3 tests/snippets.py
```

`snippets.py` checks the snippets' prefixes and bodies.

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
  header) and denied, the mode (Shift+Tab, its button; Auto mode, and
  refused), a subagent (running, done, opened, in the background), the
  model and effort picks (switched at once, kept for a new
  chat), a command's card
  with its "don't ask again", a row opened, a question answered, a plan
  (its thinking and todos) kept planning with typed feedback and then
  approved, a past conversation resumed (`--resume`), a new chat;
- **Open** with `useTerminal`;
- a chat started in `initialPermissionMode` `"auto"`;
- a second client replacing the first;
- that the lock file is removed on exit.

It uses a temporary HOME, so your real `~/.claude/ide` is left alone.
