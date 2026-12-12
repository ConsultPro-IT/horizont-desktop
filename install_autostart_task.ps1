# Richtet den Autostart als geplante Aufgabe "Beim Anmelden" ein (statt der Verknüpfung im Autostart-Ordner).
# Warum: Der Autostart-Ordner wird von Windows erst nach allen Run-Einträgen abgearbeitet (hier ca. 5 Minuten nach der Anmeldung),
# eine Anmelde-Aufgabe startet dagegen sofort. Aufruf:  .\install_autostart_task.ps1   |   Entfernen:  .\install_autostart_task.ps1 -Remove
param([switch]$Remove)
$name = 'Systemlage-Widget'
if ($Remove) { Unregister-ScheduledTask -TaskName $name -Confirm:$false -ErrorAction SilentlyContinue; "Aufgabe entfernt."; return }
$dir = Split-Path -Parent $MyInvocation.MyCommand.Path
$exe = Join-Path $dir '.venv\Scripts\pythonw.exe'
$script = Join-Path $dir 'sysmon_widget.py'
if (-not (Test-Path $exe)) { throw "pythonw.exe nicht gefunden: $exe" }
$user = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
$action = New-ScheduledTaskAction -Execute $exe -Argument ('"' + $script + '"') -WorkingDirectory $dir
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $user
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew -StartWhenAvailable
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
Register-ScheduledTask -TaskName $name -Action $action -Trigger $trigger -Settings $settings -Principal $principal -Force | Out-Null
"Aufgabe '$name' eingerichtet für $user (startet beim Anmelden, ohne Verzögerung)."
Get-ScheduledTask -TaskName $name | Select-Object TaskName, State | Format-Table -AutoSize
