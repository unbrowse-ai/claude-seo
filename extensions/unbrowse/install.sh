#!/usr/bin/env bash
# Claude SEO: Unbrowse extension installer.
#
# Plugin installs already ship the skill (skills/seo-unbrowse) and the agent
# (agents/seo-unbrowse.md), so only the MCP server is registered there. Manual
# installs (~/.claude/skills/seo) also get the skill and agent copied, with the
# launcher path rewritten. No API key is collected or stored.
set -euo pipefail

main() {
    SKILL_DIR="${HOME}/.claude/skills"
    AGENTS_DIR="${HOME}/.claude/agents"
    MCP_CONFIG_FILE="${HOME}/.claude.json"
    NODE_URL="${UNBROWSE_NODE:-${UNBROWSE_URL:-http://127.0.0.1:7788}}"

    echo "════════════════════════════════════════"
    echo "║ Claude SEO - Unbrowse extension     ║"
    echo "════════════════════════════════════════"

    SOURCE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" >/dev/null 2>&1 && pwd)"

    # Support both manual (~/.claude/skills/seo) and plugin installs
    # (${CLAUDE_PLUGIN_ROOT}, this checkout, or ~/.claude/plugins/cache/...).
    # A plugin install never populates ~/.claude/skills/seo, so that check alone
    # would always abort; check the plugin locations too before failing.
    INSTALL_MODE=""
    PLUGIN_ROOT=""
    if [ -d "${SKILL_DIR}/seo" ]; then
        INSTALL_MODE="manual"
    elif [ -n "${CLAUDE_PLUGIN_ROOT:-}" ] && [ -d "${CLAUDE_PLUGIN_ROOT}/skills/seo" ]; then
        INSTALL_MODE="plugin"; PLUGIN_ROOT="${CLAUDE_PLUGIN_ROOT}"
    else
        _OWN_ROOT="$(cd "${SOURCE_DIR}/../.." >/dev/null 2>&1 && pwd || true)"
        if [ -n "${_OWN_ROOT}" ] && [ -d "${_OWN_ROOT}/skills/seo" ] && [ -f "${_OWN_ROOT}/.claude-plugin/plugin.json" ]; then
            INSTALL_MODE="plugin"; PLUGIN_ROOT="${_OWN_ROOT}"
        else
            _GLOB_MATCH=$(ls -d "${HOME}/.claude/plugins/cache/"*/claude-seo/*/skills/seo 2>/dev/null | tail -n1 || true)
            if [ -n "${_GLOB_MATCH}" ] && [ -d "${_GLOB_MATCH}" ]; then
                INSTALL_MODE="plugin"; PLUGIN_ROOT="$(cd "${_GLOB_MATCH}/../.." >/dev/null 2>&1 && pwd)"
            fi
        fi
    fi
    if [ -z "${INSTALL_MODE}" ]; then
        echo "✗ claude-seo base not installed (no plugin install and no ~/.claude/skills/seo)."
        exit 1
    fi

    if [ "${INSTALL_MODE}" = "plugin" ]; then
        echo "✓ claude-seo plugin detected: registering the MCP server only."
        if [ ! -f "${PLUGIN_ROOT}/skills/seo-unbrowse/SKILL.md" ] || [ ! -f "${PLUGIN_ROOT}/agents/seo-unbrowse.md" ]; then
            echo "! This plugin version does not ship the seo-unbrowse skill and agent yet."
            echo "  Update the claude-seo plugin, then /seo unbrowse will load."
        fi
    fi

    if [ "${INSTALL_MODE}" = "manual" ]; then
        mkdir -p "${SKILL_DIR}/seo-unbrowse" "${AGENTS_DIR}"
        sed -e 's#"${CLAUDE_PLUGIN_ROOT}/scripts/claude-seo"#"$HOME/.claude/skills/seo/scripts/claude-seo"#g' \
            "${SOURCE_DIR}/skills/seo-unbrowse/SKILL.md" > "${SKILL_DIR}/seo-unbrowse/SKILL.md"
        sed -e 's#"${CLAUDE_PLUGIN_ROOT}/scripts/claude-seo"#"$HOME/.claude/skills/seo/scripts/claude-seo"#g' \
            "${SOURCE_DIR}/agents/seo-unbrowse.md" > "${AGENTS_DIR}/seo-unbrowse.md"
        echo "✓ Installed skill: ${SKILL_DIR}/seo-unbrowse/SKILL.md"
        echo "✓ Installed agent: ${AGENTS_DIR}/seo-unbrowse.md"
    fi

    if command -v unb >/dev/null 2>&1; then
        MCP_BIN="unb"
    elif command -v unbrowse >/dev/null 2>&1; then
        MCP_BIN="unbrowse"
    else
        MCP_BIN="unb"
        echo "! Unbrowse is not on PATH. Install it with: npm install -g unbrowse"
        echo "  Then start the node: unbrowse start"
    fi

    echo "→ Registering the Unbrowse MCP server (${NODE_URL})."
    echo "  The agent token is not written here. unb mcp reads the local grant."
    REGISTERED=0
    if command -v claude >/dev/null 2>&1; then
        if claude mcp add --scope user unbrowse --env "UNBROWSE_NODE=${NODE_URL}" -- "${MCP_BIN}" mcp --agent first; then
            REGISTERED=1
            echo "✓ MCP server registered."
        else
            echo "! claude mcp add did not succeed. Writing ~/.claude.json directly."
        fi
    fi
    if [ "${REGISTERED}" -eq 0 ] && command -v python3 >/dev/null 2>&1; then
        CLAUDE_SEO_UNBROWSE_BIN="${MCP_BIN}" CLAUDE_SEO_UNBROWSE_URL="${NODE_URL}" python3 - "${MCP_CONFIG_FILE}" <<'PY'
import json, os, sys, tempfile
settings_path = sys.argv[1]
if os.path.exists(settings_path):
    try:
        with open(settings_path) as handle:
            settings = json.load(handle)
    except json.JSONDecodeError:
        sys.exit(f"✗ {settings_path} is not valid JSON. Nothing was changed.")
else:
    settings = {}
settings.setdefault("mcpServers", {})["unbrowse"] = {
    "command": os.environ["CLAUDE_SEO_UNBROWSE_BIN"],
    "args": ["mcp", "--agent", "first"],
    "env": {"UNBROWSE_NODE": os.environ["CLAUDE_SEO_UNBROWSE_URL"]},
}
parent = os.path.dirname(settings_path) or "."
os.makedirs(parent, exist_ok=True)
fd, tmp = tempfile.mkstemp(dir=parent, prefix=".settings.", suffix=".json")
try:
    with os.fdopen(fd, "w") as handle:
        json.dump(settings, handle, indent=2)
    os.chmod(tmp, 0o600)
    os.replace(tmp, settings_path)
except BaseException:
    try:
        os.unlink(tmp)
    except OSError:
        pass
    raise
print("✓ MCP server configured in ~/.claude.json")
PY
    elif [ "${REGISTERED}" -eq 0 ]; then
        echo "! Neither claude nor python3 is available. Add this mcpServers.unbrowse entry yourself:"
        echo "  command: ${MCP_BIN}"
        echo "  args: mcp --agent first"
        echo "  env: UNBROWSE_NODE=${NODE_URL}"
    fi

    echo
    echo "Done. In Claude Code: /seo unbrowse serp coffee"
    echo "Full docs: extensions/unbrowse/docs/UNBROWSE-SETUP.md"
    echo "Provider switch: SEO_SERP_PROVIDER=unbrowse (default when the node is up) or dataforseo"
}

main "$@"
