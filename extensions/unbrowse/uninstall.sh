#!/usr/bin/env bash
set -euo pipefail

main() {
    echo "→ Uninstalling Unbrowse extension..."
    SKILL_DIR="${HOME}/.claude/skills/seo-unbrowse"
    AGENT_FILE="${HOME}/.claude/agents/seo-unbrowse.md"
    if [ -d "${SKILL_DIR}" ]; then
        rm -rf "${SKILL_DIR}"
        echo "✓ Removed ${SKILL_DIR}"
    fi
    if [ -f "${AGENT_FILE}" ]; then
        rm -f "${AGENT_FILE}"
        echo "✓ Removed ${AGENT_FILE}"
    fi
    MCP_CONFIG_FILE="${HOME}/.claude.json"
    if [ -f "${MCP_CONFIG_FILE}" ] && command -v python3 >/dev/null 2>&1; then
        python3 - "${MCP_CONFIG_FILE}" <<'PY'
import json, os, sys, tempfile
settings_path = sys.argv[1]
with open(settings_path) as handle:
    settings = json.load(handle)
servers = settings.get("mcpServers") or {}
if "unbrowse" not in servers:
    print("✓ No unbrowse entry in ~/.claude.json")
    raise SystemExit(0)
del servers["unbrowse"]
if servers:
    settings["mcpServers"] = servers
else:
    settings.pop("mcpServers", None)
parent = os.path.dirname(settings_path) or "."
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
print("✓ Removed unbrowse from ~/.claude.json")
PY
    elif command -v claude >/dev/null 2>&1; then
        claude mcp remove unbrowse || true
    else
        echo "  Remove the unbrowse entry from ~/.claude.json yourself, or run: claude mcp remove unbrowse"
    fi
    echo "✓ Unbrowse extension uninstalled. The Unbrowse node, if installed, was left running."
}

main "$@"
