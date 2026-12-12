# Startet den lebenden Hintergrund beim Anmelden (geplante Aufgabe, sofort, ohne Verzögerung – wie beim Widget).
# Aufruf:  .\install_autostart_task.ps1                 Hintergrund beim Anmelden starten, Widget-Autostart abschalten
#          .\install_autostart_task.ps1 -KeepWidget     nur den Hintergrund einrichten, Widget-Autostart nicht anfassen
#          .\install_autostart_task.ps1 -Remove         Aufgabe entfernen und das Widget wieder als Autostart einrichten
param([switch]$Remove, [switch]$KeepWidget)
$name = 'Horizont-Hintergrund'; $widgetTask = 'Systemlage-Widget'
$dir = Split-Path -Parent $MyInvocation.MyCommand.Path; $root = Split-Path -Parent $dir
if ($Remove) {
    Unregister-ScheduledTask -TaskName $name -Confirm:$false -ErrorAction SilentlyContinue
    if (Get-ScheduledTask -TaskName $widgetTask -ErrorAction SilentlyContinue) { Enable-ScheduledTask -TaskName $widgetTask | Out-Null }
    "Aufgabe '$name' entfernt, Widget-Aufgabe wieder aktiv."; return
}
$exe = Join-Path $root '.venv\Scripts\pythonw.exe'; $script = Join-Path $dir 'livewall.py'
if (-not (Test-Path $exe)) { throw "pythonw.exe nicht gefunden: $exe" }
$user = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
$action = New-ScheduledTaskAction -Execute $exe -Argument ('"' + $script + '" --monitor primary') -WorkingDirectory $dir
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $user
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew -StartWhenAvailable
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
Register-ScheduledTask -TaskName $name -Action $action -Trigger $trigger -Settings $settings -Principal $principal -Force | Out-Null
"Aufgabe '$name' eingerichtet für $user (startet beim Anmelden)."
if (-not $KeepWidget) {
    if (Get-ScheduledTask -TaskName $widgetTask -ErrorAction SilentlyContinue) { Disable-ScheduledTask -TaskName $widgetTask | Out-Null; "Widget-Aufgabe '$widgetTask' deaktiviert (nicht gelöscht)." }
    $lnk = Join-Path ([Environment]::GetFolderPath('Startup')) 'Systemlage-Widget.lnk'
    if (Test-Path $lnk) { Remove-Item $lnk; "Widget-Verknüpfung im Autostart-Ordner entfernt (mit ..\install_autostart.ps1 jederzeit neu anlegbar)." }
}
Get-ScheduledTask | Where-Object { $_.TaskName -in $name, $widgetTask } | Select-Object TaskName, State | Format-Table -AutoSize
