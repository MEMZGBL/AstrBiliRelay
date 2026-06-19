param(
    [string]$AstrBotRoot = "$env:USERPROFILE\.astrbot"
)

$ErrorActionPreference = "Stop"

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
            (Test-Path -LiteralPath (Join-Path $_ "backend\launch_backend.py")) -and
            (Test-Path -LiteralPath (Join-Path $_ "backend")) -and
            (Test-Path -LiteralPath (Join-Path $_ "webui"))
        }
}

$installCandidates = @(Get-AstrBotInstallCandidates)

if (-not $installCandidates) {
    throw "AstrBot Desktop install directory was not found."
}

$installDir = $installCandidates[0]
$pythonw = Join-Path $installDir "backend\python\pythonw.exe"
$python = Join-Path $installDir "backend\python\python.exe"
$pythonExe = if (Test-Path $pythonw) { $pythonw } else { $python }
$launchBackend = Join-Path $installDir "backend\launch_backend.py"
$webuiDir = Join-Path $installDir "webui"
$backendDir = Join-Path $installDir "backend"
$logsDir = Join-Path $AstrBotRoot "logs"

if (-not (Test-Path -LiteralPath $pythonExe)) {
    throw "AstrBot Python executable was not found: $pythonExe"
}
if (-not (Test-Path -LiteralPath $backendDir)) {
    throw "AstrBot backend directory was not found: $backendDir"
}

Get-CimInstance Win32_Process -Filter "Name='python.exe' OR Name='pythonw.exe'" |
    Where-Object { $_.CommandLine -like "*launch_backend.py*" -and $_.CommandLine -like "*AstrBot*" } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }

New-Item -ItemType Directory -Force -Path $logsDir | Out-Null
$env:ASTRBOT_ROOT = $AstrBotRoot
Start-Process -FilePath $pythonExe `
    -ArgumentList @($launchBackend, "--webui-dir", $webuiDir) `
    -WorkingDirectory $backendDir `
    -WindowStyle Hidden `
    -RedirectStandardOutput (Join-Path $logsDir "bilibili-control-backend.out.log") `
    -RedirectStandardError (Join-Path $logsDir "bilibili-control-backend.err.log")

Write-Host "AstrBot install directory: $installDir"
Write-Host "AstrBot backend restarted with ASTRBOT_ROOT=$AstrBotRoot"
