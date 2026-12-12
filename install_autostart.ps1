# Legt eine Verknuepfung im Autostart-Ordner des angemeldeten Benutzers an (kein Admin noetig).
# Aufruf:  .\install_autostart.ps1            -> Autostart einrichten
#          .\install_autostart.ps1 -Remove    -> Autostart wieder entfernen
param([switch]$Remove)

$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$startup = [Environment]::GetFolderPath('Startup')
$lnk = Join-Path $startup 'Systemlage-Widget.lnk'

if ($Remove) {
    if (Test-Path $lnk) { Remove-Item $lnk; Write-Host "Autostart entfernt: $lnk" } else { Write-Host "Kein Autostart vorhanden: $lnk" }
    return
}

$pythonw = Join-Path $here '.venv\Scripts\pythonw.exe'
$script = Join-Path $here 'sysmon_widget.py'
if (-not (Test-Path $pythonw)) { Write-Host "pythonw.exe nicht gefunden: $pythonw"; return }

$sh = New-Object -ComObject WScript.Shell
$s = $sh.CreateShortcut($lnk)
$s.TargetPath = $pythonw
$s.Arguments = '"' + $script + '"'
$s.WorkingDirectory = $here
$s.Description = 'Desktop-Widget Systemlage'
$s.Save()

Write-Host "Autostart angelegt: $lnk"
Write-Host ("Ziel:      " + $s.TargetPath + " " + $s.Arguments)
Write-Host ("Vorhanden: " + (Test-Path $lnk))
