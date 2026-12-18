# Claude Code for Quirk IDE — todo

What VS Code's Claude Code extension has that this one doesn't yet, in
the order they're being done. `[ide]` / `[lib]` mark work that lands in
Quirk IDE or a library rather than here.

## Left to do

Nothing left from VS Code's list right now.

## Done

- [x] Several conversations at once: Claude Code: Open in New Tab, each
      chat its own view (`claude.chat.2`...) and `claude`; the WebSocket
      server takes several CLIs, each answered on its own connection
      (0.16.0)
- [x] Rewind: a button on each message sent (`--replay-user-messages`
      uuids); the code (`rewind_files`, dry run first; file checkpoints
      on), the conversation (`rewind_conversation`), or both (0.11.0)
- [x] A picture pasted (Ctrl+V): window 1.19.0's `clipboard_image()`,
      the IDE's input `pictures: true` sending a "picture" event
      (base64 PNG); thumbnails shown from WSL too (0.10.0)
- [x] Pictures in the prompt: the paperclip (a pick of the folder's
      pictures, chips until sent) and an `@` of one, sent as image
      blocks, shown small in the message (0.9.0)
- [x] Fix with Claude: in an error's quick fixes and a problem's
      right-click, the chat asked to fix it with the lines around it
      (the IDE's `editor/quickfix` / `problems/context` menus) (0.8.0)
- [x] Subagents: an Agent row says what its subagent is doing and how
      many tools it used; opened, each step and what it said last
      (`parent_tool_use_id`, `--forward-subagent-text`, `task_*`) (0.7.0)
- [x] The model and its effort: picks on the line over the prompt
      (`initialize`'s `models`, `set_model`, `apply_flag_settings`
      effortLevel, `get_settings`), kept for the next chat (0.6.0)
- [x] Auto mode in the permission modes; `initialPermissionMode` (0.5.0)
- [x] The chat as VS Code's: the permission mode (Shift+Tab), cards with
      "don't ask again", questions and plans, tool rows that open, edits
      as inline diffs, todos, thinking, the model and context used (0.4.0)
- [x] Past conversations (search, delete, resume), prompt history (0.3.0)
- [x] The folder's chosen environment; snippets (0.2.0)
