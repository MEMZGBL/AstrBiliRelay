param(
    [string]$AstrBotRoot = "$env:USERPROFILE\.astrbot",
    [string]$SessData = "",
    [string]$BiliJct = "",
    [string]$DeviceId = "",
    [string]$UserAgent = "",
    [switch]$Enable
)

$ErrorActionPreference = "Stop"

function Read-JsonFile {
    param([string]$Path)
    $raw = Get-Content -LiteralPath $Path -Raw -Encoding UTF8
    if ($raw.Length -gt 0 -and [int][char]$raw[0] -eq 0xFEFF) {
        $raw = $raw.Substring(1)
    }
    return $raw | ConvertFrom-Json
}

function Write-JsonFile {
    param([string]$Path, [object]$Value)
    $json = $Value | ConvertTo-Json -Depth 100
    [System.IO.File]::WriteAllText($Path, $json + [Environment]::NewLine, [System.Text.UTF8Encoding]::new($true))
}

$projectDir = Resolve-Path (Join-Path $PSScriptRoot "..")
$sourcePlugin = Join-Path $projectDir "astrbot_plugin_bilibili_native"

if (-not (Test-Path -LiteralPath $sourcePlugin)) {
    throw "Plugin source not found: $sourcePlugin"
}

if (-not (Test-Path -LiteralPath $AstrBotRoot)) {
    throw "AstrBot root not found: $AstrBotRoot"
}

$dataDir = Join-Path $AstrBotRoot "data"
$configPath = Join-Path $dataDir "cmd_config.json"
$pluginsDir = Join-Path $dataDir "plugins"
$pluginDir = Join-Path $pluginsDir "astrbot_plugin_bilibili_native"

if (-not (Test-Path -LiteralPath $configPath)) {
    throw "AstrBot config not found: $configPath"
}

New-Item -ItemType Directory -Force -Path $pluginsDir | Out-Null
if (Test-Path -LiteralPath $pluginDir) {
    Remove-Item -LiteralPath $pluginDir -Recurse -Force
}
Copy-Item -LiteralPath $sourcePlugin -Destination $pluginDir -Recurse

$cfg = Read-JsonFile -Path $configPath
if (-not $cfg.platform) {
    $cfg | Add-Member -MemberType NoteProperty -Name platform -Value @()
}

$platform = $cfg.platform | Where-Object { $_.id -eq "bilibili_dm" -or $_.type -eq "bilibili_native" -or $_.type -eq "bilibili" } | Select-Object -First 1
if (-not $platform) {
    $platform = [pscustomobject]@{}
    $cfg.platform = @($cfg.platform) + $platform
}

$currentEnable = if ($null -ne $platform.enable) { [bool]$platform.enable } else { $false }
$nextEnable = if ($PSBoundParameters.ContainsKey("Enable")) { [bool]$Enable } else { $currentEnable }
$nextSessData = if ($SessData) { $SessData } else { [string]$platform.SESSDATA }
$nextBiliJct = if ($BiliJct) { $BiliJct } else { [string]$platform.bili_jct }
$nextDeviceId = if ($DeviceId) { $DeviceId } else { [string]$platform.device_id }
$nextUserAgent = if ($UserAgent) { $UserAgent } else { [string]$platform.user_agent }

if (-not $nextDeviceId) {
    try {
        $nextDeviceId = (Get-CimInstance Win32_ComputerSystemProduct).UUID
    } catch {
        $nextDeviceId = [guid]::NewGuid().ToString()
    }
}

if (-not $nextUserAgent) {
    $nextUserAgent = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36 Edg/124.0.0.0"
}

$platform | Add-Member -Force -MemberType NoteProperty -Name id -Value "bilibili_dm"
$platform | Add-Member -Force -MemberType NoteProperty -Name type -Value "bilibili_native"
$platform | Add-Member -Force -MemberType NoteProperty -Name enable -Value $nextEnable
$platform | Add-Member -Force -MemberType NoteProperty -Name SESSDATA -Value $nextSessData
$platform | Add-Member -Force -MemberType NoteProperty -Name bili_jct -Value $nextBiliJct
$platform | Add-Member -Force -MemberType NoteProperty -Name device_id -Value $nextDeviceId
$platform | Add-Member -Force -MemberType NoteProperty -Name user_agent -Value $nextUserAgent
$platform | Add-Member -Force -MemberType NoteProperty -Name polling_interval -Value 5
$platform | Add-Member -Force -MemberType NoteProperty -Name message_batch_size -Value 20
$platform | Add-Member -Force -MemberType NoteProperty -Name ignore_self_message -Value $true

$backup = "$configPath.bak_bilibili_native_" + (Get-Date -Format "yyyyMMddHHmmss")
Copy-Item -LiteralPath $configPath -Destination $backup
Write-JsonFile -Path $configPath -Value $cfg

Write-Host "Installed native Bilibili adapter to: $pluginDir"
Write-Host "Updated AstrBot config: $configPath"
Write-Host "Backup: $backup"
if (-not $nextSessData -or -not $nextBiliJct) {
    Write-Host "SESSDATA or bili_jct is missing. Fill them in AstrBot WebUI or rerun this script with parameters."
}
