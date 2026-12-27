$ErrorActionPreference = "Stop"

$desktopPath = [Environment]::GetFolderPath("Desktop")
if (-not $desktopPath -or -not (Test-Path $desktopPath)) {
    $desktopPath = Join-Path $env:USERPROFILE "Desktop"
}

$repoRoot = Split-Path -Parent $PSScriptRoot

$oldShortcutPath = Join-Path $desktopPath "Gece Lena.lnk"
if (Test-Path $oldShortcutPath) {
    Remove-Item -Path $oldShortcutPath -Force
    Write-Output "OLD_SHORTCUT_REMOVED: $oldShortcutPath"
}

$shortcutPath = Join-Path $desktopPath "Riven.lnk"
$targetPath = Join-Path $repoRoot "start_riven.bat"
$workingDir = $repoRoot
$iconPath = Join-Path $repoRoot "windows_app\assets\riven_icon.ico"

if (-not (Test-Path $targetPath)) {
    throw "Hedef baslatici bulunamadi: $targetPath"
}
if (-not (Test-Path $iconPath)) {
    throw "Ikon dosyasi bulunamadi: $iconPath"
}

$shell = New-Object -ComObject WScript.Shell
$shortcut = $shell.CreateShortcut($shortcutPath)
$shortcut.TargetPath = $targetPath
$shortcut.WorkingDirectory = $workingDir
$shortcut.IconLocation = "$iconPath,0"
$shortcut.WindowStyle = 7
$shortcut.Description = "Riven - Kisisel Yapay Zeka Asistani"
$shortcut.Save()

Write-Output "SHORTCUT_CREATED: $shortcutPath"
Write-Output "TARGET: $($shortcut.TargetPath)"
Write-Output "ICON: $($shortcut.IconLocation)"
Write-Output "WINDOW_STYLE: $($shortcut.WindowStyle)"
