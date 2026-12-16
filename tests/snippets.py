#!/usr/bin/env python3
# The snippets (snippets/*.json, named in extension.toml): Markdown's for
# CLAUDE.md, skills, slash commands and subagents, JSON's for settings.json's
# hooks and permissions and .mcp.json's servers. Each one's prefix, and the
# bodies kept as Claude Code reads them (a slash command's \$ARGUMENTS kept).
import json, os, sys

here = os.path.dirname(os.path.abspath(__file__))
root = os.path.dirname(here)


def load(name):
    with open(os.path.join(root, "snippets", name)) as f:
        return {v["prefix"]: "\n".join(v["body"]) for v in json.load(f).values()}


def check(ok, what):
    if not ok:
        print("FAIL " + what)
        sys.exit(1)
    print("ok   " + what)


manifest = open(os.path.join(root, "extension.toml")).read()
check('"snippets/markdown.json"' in manifest and '"snippets/json.json"' in manifest, "the manifest names both files")
md = load("markdown.json")
check(list(md) == ["claude-md", "claude-skill", "claude-command", "claude-agent"], "Markdown's prefixes")
js = load("json.json")
check(list(js) == ["claude-hook", "claude-permissions", "claude-mcp"], "JSON's prefixes")
check("${4:What Claude should do with} \\$ARGUMENTS" in md["claude-command"], "a command's $ARGUMENTS kept (escaped)")
check(md["claude-skill"].startswith("---\nname: ${1:skill-name}\ndescription: "), "a skill's front matter")
check('"${1:PostToolUse}": [' in js["claude-hook"] and '{ "type": "command", "command": "${3:make lint}" }' in js["claude-hook"], "a hook")
print("\nall passed")
