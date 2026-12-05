# Claude SEO: Unbrowse extension installer (Windows).
#
# Plugin installs already ship the skill (skills/seo-unbrowse) and the agent
# (agents/seo-unbrowse.md), so only the MCP server is registered there. Manual
# installs (~/.claude/skills/seo) also get the skill and agent copied. No API
# key is collected or stored. The agent token is not written into Claude's config.
$ErrorActionPreference = "Stop"
$SkillDir = Join-Path $HOME ".claude/skills"
$AgentsDir = Join-Path $HOME ".claude/agents"
$SourceDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$NodeUrl = if ($env:UNBROWSE_NODE) { $env:UNBROWSE_NODE } elseif ($env:UNBROWSE_URL) { $env:UNBROWSE_URL } else { "http://127.0.0.1:7788" }
$InstallMode = ""
$PluginRoot = ""
if (Test-Path (Join-Path $SkillDir "seo")) {
    $InstallMode = "manual"
} elseif ($env:CLAUDE_PLUGIN_ROOT -and (Test-Path (Join-Path $env:CLAUDE_PLUGIN_ROOT "skills/seo"))) {
    $InstallMode = "plugin"; $PluginRoot = $env:CLAUDE_PLUGIN_ROOT
} else {
    $OwnRoot = Split-Path -Parent (Split-Path -Parent $SourceDir)
    if ((Test-Path (Join-Path $OwnRoot "skills/seo")) -and (Test-Path (Join-Path $OwnRoot ".claude-plugin/plugin.json"))) {
        $InstallMode = "plugin"; $PluginRoot = $OwnRoot
    } else {
        $Cached = Get-ChildItem -Path (Join-Path $HOME ".claude/plugins/cache/*/claude-seo/*/skills/seo") -Directory -ErrorAction SilentlyContinue | Select-Object -Last 1
        if ($Cached) { $InstallMode = "plugin"; $PluginRoot = Split-Path -Parent (Split-Path -Parent $Cached.FullName) }
    }
}
if (-not $InstallMode) { throw "claude-seo base not installed (no plugin install and no ~/.claude/skills/seo)." }
if ($InstallMode -eq "plugin") {
    Write-Host "claude-seo plugin detected: registering the MCP server only."
    if (-not ((Test-Path (Join-Path $PluginRoot "skills/seo-unbrowse/SKILL.md")) -and (Test-Path (Join-Path $PluginRoot "agents/seo-unbrowse.md")))) {
        Write-Host "! This plugin version does not ship the seo-unbrowse skill and agent yet. Update the claude-seo plugin, then /seo unbrowse will load."
    }
}
if ($InstallMode -eq "manual") {
    $SkillTarget = Join-Path $SkillDir "seo-unbrowse"
    New-Item -ItemType Directory -Path $SkillTarget -Force | Out-Null
    $SkillText = Get-Content (Join-Path $SourceDir "skills/seo-unbrowse/SKILL.md") -Raw
    $AgentText = Get-Content (Join-Path $SourceDir "agents/seo-unbrowse.md") -Raw
    $ManualLauncher = '"$HOME/.claude/skills/seo/scripts/claude-seo"'
    $PluginLauncher = '"${CLAUDE_PLUGIN_ROOT}/scripts/claude-seo"'
    $SkillText.Replace($PluginLauncher, $ManualLauncher) | Set-Content (Join-Path $SkillTarget "SKILL.md") -Encoding utf8
    New-Item -ItemType Directory -Path $AgentsDir -Force | Out-Null
    $AgentText.Replace($PluginLauncher, $ManualLauncher) | Set-Content (Join-Path $AgentsDir "seo-unbrowse.md") -Encoding utf8
    Write-Host "Installed skill: $SkillTarget"
    Write-Host "Installed agent: $AgentsDir\seo-unbrowse.md"
}
$McpBin = "unb"
if (-not (Get-Command unb -ErrorAction SilentlyContinue) -and (Get-Command unbrowse -ErrorAction SilentlyContinue)) {
    $McpBin = "unbrowse"
}
if (-not (Get-Command unb -ErrorAction SilentlyContinue) -and -not (Get-Command unbrowse -ErrorAction SilentlyContinue)) {
    Write-Host "! Unbrowse is not on PATH. Install it with: npm install -g unbrowse"
}
Write-Host "Registering the Unbrowse MCP server ($NodeUrl). The token is not stored."
$Registered = $false
if (Get-Command claude -ErrorAction SilentlyContinue) {
    & claude mcp add --scope user unbrowse --env "UNBROWSE_NODE=$NodeUrl" -- $McpBin mcp --agent first
    if ($LASTEXITCODE -eq 0) { $Registered = $true; Write-Host "MCP server registered." }
}
if (-not $Registered) {
    $McpConfigFile = Join-Path $HOME ".claude.json"
    $existing = $null
    if (Test-Path $McpConfigFile) {
        $existing = Get-Content $McpConfigFile -Raw | ConvertFrom-Json
    } else {
        $existing = [pscustomobject]@{}
    }
    if (-not $existing.mcpServers) {
        $existing | Add-Member -NotePropertyName mcpServers -NotePropertyValue ([pscustomobject]@{}) -Force
    }
    $entry = [pscustomobject]@{
        command = $McpBin
        args = @("mcp", "--agent", "first")
        env = [pscustomobject]@{ UNBROWSE_NODE = $NodeUrl }
    }
    $existing.mcpServers | Add-Member -NotePropertyName unbrowse -NotePropertyValue $entry -Force
    $parent = Split-Path -Parent $McpConfigFile
    if (-not (Test-Path $parent)) { New-Item -ItemType Directory -Path $parent -Force | Out-Null }
    $temp = Join-Path $parent (".settings." + [guid]::NewGuid().ToString() + ".json")
    $existing | ConvertTo-Json -Depth 8 | Set-Content $temp -Encoding utf8
    Move-Item -Force $temp $McpConfigFile
    Write-Host "MCP server configured in $McpConfigFile"
}
Write-Host "Done. In Claude Code: /seo unbrowse serp coffee"
Write-Host "Full docs: extensions/unbrowse/docs/UNBROWSE-SETUP.md"
