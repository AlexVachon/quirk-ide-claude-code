# Changelog

## 0.16.0

- **Several conversations at once**: Claude Code: Open in New Tab (in
  the command palette) opens another chat in a tab of its own, with its
  own Claude Code. Insert At-Mention and Fix with Claude go to the chat
  used last. Closing one of these tabs ends its conversation; you can
  pick it up again from the past conversations.
- Several Claude Code CLIs can be connected to the IDE at once (each
  chat's, and one started in a terminal): each gets its own answers.
  Before, a new one disconnected the one before.

## 0.15.0

- **Past conversations in a popover, as VS Code's**: the clock in the
  chat's header opens them in a dropdown under it, over the
  conversation, instead of replacing the whole chat. A search box at its
  top (type to narrow them, Enter for the first), each one's title and
  when, × to delete one; click one to show it and continue it. Escape, a
  click outside or the clock again closes it. Needs the Quirk IDE from
  2026-12-18; an older one lists them in the chat as before.

## 0.14.1

- Claude Code: Open (and Fix with Claude) splits the window for the chat
  at once, "Starting Claude Code..." in it while the extension starts,
  instead of a few seconds later. Needs the Quirk IDE from 2026-12-17
  (an older one ignores it).

## 0.14.0

- **Attached pictures, as VS Code's**: each one is a chip at the top of
  the prompt box, over the text and with a line under it — its
  thumbnail, its name, its size (494×620) and × to drop it. Many of them
  wrap onto more lines instead of pushing the toolbar's buttons (the
  mode, the model, @, /, Send) out of the box. Click a chip to see the
  picture big in the middle of the chat (Escape, its × or a click
  outside closes it). Needs the Quirk IDE from 2026-12-17: an older one
  doesn't show the chips (the pictures are still sent).

## 0.13.0

- **The model picker, as VS Code's**: one chip in the prompt's toolbar
  ("Opus 5.5 Medium") opens a panel over the prompt, as wide as it:
  "Select a model", each model with what it's for and a ✓ on the one in
  use; the effort as a slider of the model's levels; **Ultracode** as a
  switch (when Claude Code offers it: Claude may then fan the work out
  to many agents). The slider and the switch act at once, and the panel
  stays open; a model picked closes it. On an older IDE the chip opens
  the menu of models instead.
- The chip no longer flips back to the previous model for a moment when
  you switch twice quickly.

## 0.12.0

- The model, effort and Rewind choices open as a menu under their
  button (what each is for on a dimmer line, ✓ the one in force), as
  VS Code's, not in the box at the top of the window. Needs Quirk IDE
  on Quirk 7.139.0. An older IDE still shows its quick pick.

## 0.11.0

- **Rewind**, as VS Code's: each message you send gets a Rewind button.
  It offers to put back the code (the files Claude edited since, as they
  were before that message: Claude Code's file checkpoints), the
  conversation (that message and everything after it gone), or both,
  with the files and lines it would change. Rewinding the conversation
  puts what you typed back in the prompt, its pictures attached again,
  to change and send again.

## 0.10.0

- **A picture pasted** into the prompt (Ctrl+V of a screenshot, or of
  an image copied in a browser) is attached as the paperclip's are: a
  chip until it's sent ("pasted-1.png"...). Needs Quirk IDE on Quirk
  7.138.0 (it reads the clipboard's picture).
- The pictures in a message show in the Windows IDE when the folder is
  in WSL (their folder is sent as the markdown's `base`, which the IDE
  translates).

## 0.9.0

- **Pictures in the prompt**: the paperclip in the prompt's toolbar
  picks one of the folder's pictures (PNG, JPEG, GIF, WebP). It shows as
  a chip until it's sent (click the chip to drop it). An `@` of a
  picture sends it too. Claude gets them as images, not as files to
  read. They show small in your message. One over 3.75 MB isn't sent,
  and the chat says so.

## 0.8.0

- **Fix with Claude**, in an error's quick fixes (the lightbulb, Ctrl+.)
  and on a problem's right-click in Problems: the chat opens (even with
  `useTerminal`) and asks Claude to fix it, with the file and the lines
  around it @-mentioned. While Claude is working on something else it
  goes into the prompt instead. Needs a Quirk IDE whose extensions can
  add to those menus (`menu = ["editor/quickfix", "problems/context"]`).

## 0.7.0

- **Subagents**: what an Agent tool's subagent does is kept on its row
  (it was dropped). Folded, the row says what it's doing now and how
  many tools it used; opened, each step with how it went, and what the
  subagent said last. One in the background is done when its task is.

## 0.6.0

- **The model and its effort**, as VS Code's: on the line over the
  prompt, the model is a button (a pick of the models Claude Code
  offers, with what each is for; switched at once) and so is its effort
  (the model's levels). What's picked stays for the next chat.

## 0.5.0

- **Auto mode** in the permission modes (Shift+Tab, after Plan mode):
  Claude Code decides which tool calls are safe to run without asking,
  and still asks for the risky ones.
- The `initialPermissionMode` setting: the mode a new chat starts in
  (`"default"`, `"acceptEdits"`, `"plan"` or `"auto"`).
- A mode Claude Code refuses (Auto mode turned off for the account) goes
  back to the one before, and the chat says why.

## 0.4.0

- Its own repo, installed from the Quirk IDE extensions library. Its
  manifest gains `publisher`, `icon`, `repository` and `[[settings]]`.
- The chat works like VS Code's:
  - the permission mode (Shift+Tab);
  - permission cards with Claude Code's "don't ask again" choices (type
    in the box to say no and tell Claude what to do instead);
  - question and plan cards;
  - tool rows that open, and edits as inline diffs;
  - todos and thinking;
  - the model and how much context is used.
- The grey icons have dark versions for light themes.

## 0.3.0

- Past conversations are listed in the chat: search them, delete one, or
  click a row to resume it.
- Up / Down go through earlier prompts.

## 0.2.0

- Runs in the folder's chosen environment. It restarts and resumes when
  the environment changes.
- Snippets for CLAUDE.md, skills, slash commands, subagents, hooks,
  permissions and `.mcp.json`.

## 0.1.0

- The `claude` CLI's IDE integration, as VS Code's extension has it:
  - a WebSocket MCP server and `~/.claude/ide/<port>.lock`;
  - the selection and @-mentions sent to Claude;
  - its edits shown as diffs to accept or reject;
  - the Problems.
- The chat beside the current file: streamed answers, permission cards,
  past conversations, new chat, Stop.
- **Claude Code: Open** (Ctrl+Escape, or the spark button on the tabs'
  row).
