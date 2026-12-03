[CmdletBinding()]
param(
    [string]$ExePath,
    [string]$TargetPath,
    [string]$ShortcutName = '双智能体实验工作台'
)

$ErrorActionPreference = 'Stop'

if ($ExePath -and $TargetPath) {
    throw 'Specify either ExePath or TargetPath, not both.'
}

if ($ExePath) {
    $resolvedTarget = (Resolve-Path -LiteralPath $ExePath).Path
    if ([IO.Path]::GetExtension($resolvedTarget) -ne '.exe') {
        throw "ExePath must point to an .exe file: $resolvedTarget"
    }
    $linkTarget = $resolvedTarget
    $linkArguments = ''
    $workingDirectory = Split-Path -Parent $resolvedTarget
    $iconLocation = "$resolvedTarget,0"
}
else {
    if (-not $TargetPath) {
        $TargetPath = Join-Path $PSScriptRoot 'run_windows.bat'
    }
    $resolvedTarget = (Resolve-Path -LiteralPath $TargetPath).Path
    $workingDirectory = Split-Path -Parent $resolvedTarget
    $extension = [IO.Path]::GetExtension($resolvedTarget).ToLowerInvariant()
    if ($extension -in @('.bat', '.cmd')) {
        $linkTarget = Join-Path $env:SystemRoot 'System32\cmd.exe'
        $linkArguments = '/c ""' + $resolvedTarget + '""'
    }
    else {
        $linkTarget = $resolvedTarget
        $linkArguments = ''
    }
    $iconLocation = "$env:SystemRoot\System32\shell32.dll,21"
}

$desktop = [Environment]::GetFolderPath('DesktopDirectory')
if ([string]::IsNullOrWhiteSpace($desktop)) {
    $desktop = Join-Path $env:USERPROFILE 'Desktop'
}
if (-not (Test-Path -LiteralPath $desktop)) {
    New-Item -ItemType Directory -Path $desktop -Force | Out-Null
}

$shortcutPath = Join-Path $desktop ($ShortcutName + '.lnk')
$wsh = New-Object -ComObject WScript.Shell
$shortcut = $wsh.CreateShortcut($shortcutPath)
$shortcut.TargetPath = $linkTarget
$shortcut.Arguments = $linkArguments
$shortcut.WorkingDirectory = $workingDirectory
$shortcut.IconLocation = $iconLocation
$shortcut.Description = '双智能体实验分析与运动轨迹回放工作台'
$shortcut.Save()

if (-not (Test-Path -LiteralPath $shortcutPath)) {
    throw "Shortcut was not created: $shortcutPath"
}
Write-Host "Desktop shortcut created: $shortcutPath"
Write-Host "Target: $resolvedTarget"
