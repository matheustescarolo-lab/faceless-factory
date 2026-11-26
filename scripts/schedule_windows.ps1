# Programa el lote diario en el Programador de tareas de Windows (sin abrir nada a mano).
# Uso (PowerShell, en la carpeta del proyecto):
#   powershell -ExecutionPolicy Bypass -File scripts\schedule_windows.ps1                  # 1 video a las 10:00 y 18:00
#   powershell -ExecutionPolicy Bypass -File scripts\schedule_windows.ps1 -Times "09:30" -Limit 2
#   powershell -ExecutionPolicy Bypass -File scripts\schedule_windows.ps1 -Remove
# Las claves se leen de .env (nunca van en la tarea). La laptop debe estar encendida a esa hora.
param(
  [string[]]$Times = @("10:00", "18:00"),
  [int]$Limit = 1,
  [int]$AutoRefill = 6,
  [switch]$Remove
)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Name = "FacelessFactoryBatch"
if ($Remove) { Unregister-ScheduledTask -TaskName $Name -Confirm:$false; Write-Host "Tarea eliminada"; exit 0 }

$Py = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $Py)) { $Py = (Get-Command python).Source }
$Log = Join-Path $Root "output\logs\scheduler.log"
New-Item -ItemType Directory -Force -Path (Split-Path $Log) | Out-Null
$Cmd = "/c cd /d `"$Root`" && `"$Py`" pipeline\run_batch.py --limit $Limit --auto-refill $AutoRefill >> `"$Log`" 2>&1"
$Action = New-ScheduledTaskAction -Execute "cmd.exe" -Argument $Cmd -WorkingDirectory $Root
$Triggers = $Times | ForEach-Object { New-ScheduledTaskTrigger -Daily -At $_ }
$Settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -WakeToRun -ExecutionTimeLimit (New-TimeSpan -Hours 3) -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName $Name -Action $Action -Trigger $Triggers -Settings $Settings -Force | Out-Null
Write-Host "Tarea '$Name' programada: $($Times -join ', ') | $Limit video(s) por corrida | log: $Log"
