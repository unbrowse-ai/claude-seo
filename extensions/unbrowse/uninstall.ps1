# Claude SEO: Unbrowse extension uninstaller (Windows).
$ErrorActionPreference = "Stop"
$SkillDir = Join-Path $HOME ".claude/skills/seo-unbrowse"
$AgentFile = Join-Path $HOME ".claude/agents/seo-unbrowse.md"
if (Test-Path $SkillDir) { Remove-Item -Recurse -Force $SkillDir; Write-Host "Removed $SkillDir" }
if (Test-Path $AgentFile) { Remove-Item -Force $AgentFile; Write-Host "Removed $AgentFile" }
$McpConfigFile = Join-Path $HOME ".claude.json"
if (Test-Path $McpConfigFile) {
    $existing = Get-Content $McpConfigFile -Raw | ConvertFrom-Json
    if ($existing.mcpServers -and $existing.mcpServers.unbrowse) {
        $existing.mcpServers.PSObject.Properties.Remove("unbrowse")
        $parent = Split-Path -Parent $McpConfigFile
        $temp = Join-Path $parent (".settings." + [guid]::NewGuid().ToString() + ".json")
        $existing | ConvertTo-Json -Depth 8 | Set-Content $temp -Encoding utf8
        Move-Item -Force $temp $McpConfigFile
        Write-Host "Removed unbrowse from $McpConfigFile"
    } else {
        Write-Host "No unbrowse entry in $McpConfigFile"
    }
}
Write-Host "Unbrowse extension uninstalled. The Unbrowse node, if installed, was left running."
