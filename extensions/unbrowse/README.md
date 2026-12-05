# Unbrowse extension for Claude SEO

Free SERP text from a [local Unbrowse node](https://github.com/unbrowse-ai/unbrowse):
Google organic results (titles, urls, snippets, People Also Ask, and AI Overview
text when the answer includes it), Google autocomplete, and Bing organic results.

DataForSEO stays installed for the metrics Unbrowse does not have: search
volume, keyword difficulty, CPC, and backlinks. With only Unbrowse, those are
reported as **not measured**.

This is a fork addition. It is not affiliated with or endorsed by the Unbrowse
project or by the Claude SEO authors.

## Install

```bash
npm install -g unbrowse
unbrowse start
./extensions/unbrowse/install.sh
```

Windows: `.\extensions\unbrowse\install.ps1`.

Full steps: [docs/UNBROWSE-SETUP.md](docs/UNBROWSE-SETUP.md).

The installer registers the MCP server Unbrowse documents for Claude Code:

```bash
claude mcp add --scope user unbrowse --env UNBROWSE_NODE=http://127.0.0.1:7788 -- unb mcp --agent first
```

No API key is stored. `UNBROWSE_NODE` defaults to `http://127.0.0.1:7788`
(`UNBROWSE_URL` is an alias for the bundled script).

## Commands

| Command | What it asks the node |
|---------|------------------------|
| `/seo unbrowse serp <keyword>` | Google organic results, People Also Ask, AI Overview text |
| `/seo unbrowse autocomplete <seed>` | Google autocomplete suggestions |
| `/seo unbrowse bing <keyword>` | Bing organic results |
| `/seo unbrowse check` | Whether the local node answers |

`SEO_SERP_PROVIDER=dataforseo` sends SERP text back to DataForSEO. Leave it
unset to prefer Unbrowse when the node is connected.

## Which skills use it

Prefer Unbrowse for result text: `seo-audit`, `seo-page`, `seo-content-brief`,
`seo-cluster`, `seo-sxo`, `seo-plan`, `seo-geo`, `seo-local`.

Keep DataForSEO (or the skill's existing free source) for numbers Unbrowse
cannot measure: `seo-content` (volume, difficulty), `seo-backlinks`,
`seo-maps`, `seo-technical` (on-page and Lighthouse), `seo-images` (image SERP),
`seo-ecommerce` (shopping prices and ranked-keyword lists).

## Uninstall

```bash
./extensions/unbrowse/uninstall.sh
```
