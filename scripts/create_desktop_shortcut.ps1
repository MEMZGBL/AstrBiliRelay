param(
    [string]$ProjectDir = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path,
    [string]$ShortcutName = "Bilibili自动回复控制器.lnk"
)

$ErrorActionPreference = "Stop"

$desktop = [Environment]::GetFolderPath("Desktop")
$scriptPath = Join-Path $ProjectDir "src\astrbot_bilibili_control.pyw"

function Get-AstrBotInstallCandidates {
    $items = New-Object System.Collections.Generic.List[string]
    if ($env:USERNAME) {
        $items.Add((Join-Path "D:\Users\$env:USERNAME" "AppData\Local\AstrBot"))
        $items.Add((Join-Path "C:\Users\$env:USERNAME" "AppData\Local\AstrBot"))
    }
    if ($env:LOCALAPPDATA) {
        $items.Add((Join-Path $env:LOCALAPPDATA "AstrBot"))
    }
    if ($env:USERPROFILE) {
        $items.Add((Join-Path $env:USERPROFILE "AppData\Local\AstrBot"))
    }

    $items |
        Select-Object -Unique |
        Where-Object {
            $_ -and
            (Test-Path -LiteralPath (Join-Path $_ "backend\python\pythonw.exe")) -and
            (Test-Path -LiteralPath (Join-Path $_ "backend\launch_backend.py"))
        }
}

$installCandidates = @(Get-AstrBotInstallCandidates)

if (-not $installCandidates) {
    throw "AstrBot Desktop pythonw.exe was not found."
}

$pythonw = Join-Path $installCandidates[0] "backend\python\pythonw.exe"
$shortcutPath = Join-Path $desktop $ShortcutName

$shell = New-Object -ComObject WScript.Shell
$shortcut = $shell.CreateShortcut($shortcutPath)
$shortcut.TargetPath = $pythonw
$shortcut.Arguments = '"' + $scriptPath + '"'
$shortcut.WorkingDirectory = $ProjectDir
$shortcut.Description = "Enable or disable AstrBot Bilibili auto reply"
$icon = Join-Path $installCandidates[0] "astrbot-desktop-tauri.exe"
if (Test-Path $icon) {
    $shortcut.IconLocation = "$icon,0"
}
$shortcut.Save()

Write-Host "Created shortcut: $shortcutPath"
