# Create Chotuu Shortcut Script
# Run this once to create the "Chotuu" shortcut

$batPath = "F:\local_ai_system\Chotuu.bat"
$desktopPath = [Environment]::GetFolderPath("Desktop")
$shortcutPath = "$desktopPath\Chotuu.lnk"
$startMenuPath = "$env:APPDATA\Microsoft\Windows\Start Menu\Programs\Chotuu.lnk"

Write-Host "Creating Chotuu Shortcut..."
Write-Host ""

# Verify bat file exists
if (-not (Test-Path $batPath)) {
    Write-Host "Error: Chotuu.bat not found at $batPath"
    exit 1
}

Write-Host "Found Chotuu.bat"

# Create shortcut on Desktop
try {
    $WshShell = New-Object -ComObject WScript.Shell
    $Shortcut = $WshShell.CreateShortcut($shortcutPath)
    $Shortcut.TargetPath = $batPath
    $Shortcut.WorkingDirectory = "F:\local_ai_system"
    $Shortcut.Description = "Personal AI System - Chotuu"
    $Shortcut.WindowStyle = 1
    $Shortcut.IconLocation = "$env:SystemRoot\System32\cmd.exe,0"
    $Shortcut.Save()

    Write-Host "Desktop shortcut created: $shortcutPath"
} catch {
    Write-Host "Error creating desktop shortcut: $_"
    exit 1
}

# Create shortcut in Start Menu
try {
    $StartMenuShortcut = $WshShell.CreateShortcut($startMenuPath)
    $StartMenuShortcut.TargetPath = $batPath
    $StartMenuShortcut.WorkingDirectory = "F:\local_ai_system"
    $StartMenuShortcut.Description = "Personal AI System - Chotuu"
    $StartMenuShortcut.WindowStyle = 1
    $StartMenuShortcut.IconLocation = "$env:SystemRoot\System32\cmd.exe,0"
    $StartMenuShortcut.Save()

    Write-Host "Start Menu shortcut created"
} catch {
    Write-Host "Could not create Start Menu shortcut (not critical)"
}

Write-Host ""
Write-Host "======================================================"
Write-Host "          Chotuu is Ready to Launch!"
Write-Host "======================================================"
Write-Host ""
Write-Host "You can now:"
Write-Host "   1. Double-click Chotuu on your Desktop"
Write-Host "   2. Search Chotuu in Windows Start Menu"
Write-Host ""
Write-Host "This will launch:"
Write-Host "   - Ollama (Local LLM server)"
Write-Host "   - Backend (FastAPI on port 8000)"
Write-Host "   - Frontend (React on port 3000)"
Write-Host ""
