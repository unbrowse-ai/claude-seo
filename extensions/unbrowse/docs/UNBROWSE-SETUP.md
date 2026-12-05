# Unbrowse setup

Unbrowse is a local node. It learns a site's own JSON route once and replays
it over HTTP, with no browser after that first walk. Default address:
`http://127.0.0.1:7788`. This extension uses it for Google organic results
(titles, urls, snippets, People Also Ask, and AI Overview text when the answer
includes it), Google autocomplete, and Bing organic results.

It does not provide search volume, keyword difficulty, CPC, or backlinks.
Those stay on DataForSEO when that extension is installed. With only Unbrowse,
the skills say "not measured" and leave the numbers null.

This fork is not affiliated with or endorsed by the Unbrowse authors, Google,
Bing, or the Claude SEO authors.

## 1. Install and start the node

Documented install (https://unbrowse.ai/docs and
https://docs.unbrowse.ai/guides/connect-your-agent):

```bash
npm install -g unbrowse
unbrowse start
```

`unbrowse network off` keeps learning on this machine. Nothing then leaves
127.0.0.1. The default `unbrowse network on` can fetch another node's route
for a site and pay its fee from the node's own balance, up to the per-fetch
maximum. Routes this node learned itself are free for its own agents.

## 2. Connect Claude Code

The token is never written into Claude's config. `unb mcp` signs each message:

```bash
claude mcp add --scope user unbrowse --env UNBROWSE_NODE=http://127.0.0.1:7788 -- unb mcp --agent first
```

Or let the node register it: `unbrowse connect`.

The same entry by hand in `~/.claude.json`:

```json
{
  "mcpServers": {
    "unbrowse": {
      "command": "unb",
      "args": ["mcp", "--agent", "first"],
      "env": {
        "UNBROWSE_NODE": "http://127.0.0.1:7788"
      }
    }
  }
}
```

If `unb` is not on `PATH` and `unbrowse` is, use `"command": "unbrowse"` with
the same args. `UNBROWSE_URL` is the alias this extension's script accepts
when `UNBROWSE_NODE` is unset. Empty names are listed in
`extensions/unbrowse/unbrowse.env.example`. Do not put a token in that file.

For the Python script only, export a token in the shell. Do not commit it:

```bash
export UNBROWSE_NODE=http://127.0.0.1:7788
export UNBROWSE_AGENT_TOKEN="$(unbrowse agent token)"
```

## 3. Register the extension

```bash
./extensions/unbrowse/install.sh
```

Windows: `.\extensions\unbrowse\install.ps1`.

A plugin install already has the skill and agent. The installer only registers
MCP. A manual install also copies them into `~/.claude/skills/seo-unbrowse`
and `~/.claude/agents/seo-unbrowse.md`.

## 4. Check

```bash
"${CLAUDE_PLUGIN_ROOT}/scripts/claude-seo" run --extension unbrowse unbrowse_serp.py check
```

Inside Claude Code: `/seo unbrowse serp coffee`.

`how: called` means a saved route answered. The first successful call for a
goal is often `learned` (the node walked the page once). `browse` means the
page needed a click or a login; that is not a result set.

## Switching providers

| `SEO_SERP_PROVIDER` | SERP text, People Also Ask, AI Overview text, autocomplete, Bing organic |
|---------------------|--------------------------------------------------------------------------|
| unset, or `unbrowse` | Unbrowse when the node is connected, else DataForSEO, else the skill's existing WebSearch path |
| `dataforseo` | DataForSEO even if Unbrowse is connected |

Volume, difficulty, CPC, and backlinks always use DataForSEO or the other
measured sources a skill already names. Unbrowse never fills them.

## Limits

- The node replays routes of sites it has learned. It is not a general crawler
  and it does not solve captchas, logins, or paywalls.
- The site's JSON shape is whatever route was learned. The normalizer keeps a
  row only when it can see a title and an http(s) url. Anything else is left
  unrecognized rather than guessed.
- No speed or price claim is made here beyond Unbrowse's own description of
  `called` (plain HTTP) versus `learned` (one browser walk).
