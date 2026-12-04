"""Windows update handoff: wait for unlocked executable, verify startup, roll back on failure."""
import base64
import os
import subprocess
import sys
import uuid
from pathlib import Path

def clean_environment():
    env = {k:v for k,v in os.environ.items() if not k.upper().startswith(('_PYI_', 'PYINSTALLER_')) and k.upper() not in ('_MEIPASS2','YTD_UPDATE_READY')}
    env['PYINSTALLER_RESET_ENVIRONMENT']='1'
    return env

def script_for(old, new, pid, ready, log):
    def quote(s):
        return "'" + str(s).replace("'", "''") + "'"
    prefix = "\n".join(("$old="+quote(old),"$new="+quote(new),"$ready="+quote(ready),"$log="+quote(log),"$parentId="+str(int(pid)))
    return prefix + r'''
$ErrorActionPreference = 'Stop'
$bak = $old + '.bak'
$moved = $false
$installed = $false
$child = $null
function Write-Log([string]$message) {
    Add-Content -LiteralPath $log -Value ("$(Get-Date -Format o) $message") -Encoding UTF8
}
function Move-Retry([string]$src, [string]$dst) {
    for ($i=0; $i -lt 120; $i++) {
        try { Move-Item -LiteralPath $src -Destination $dst -Force -ErrorAction Stop; return }
        catch { if ($i -eq 119) { throw }; Start-Sleep -Milliseconds 500 }
    }
}
try {
    Write-Log 'Update handoff started.'
    $p = Get-Process -Id $parentId -ErrorAction SilentlyContinue
    if ($p -and -not $p.WaitForExit(60000)) { throw 'Old application did not exit.' }
    if (-not (Test-Path -LiteralPath $new -PathType Leaf)) { throw 'Downloaded update is missing.' }
    if (-not (Test-Path -LiteralPath $old -PathType Leaf)) { throw 'Original application is missing.' }
    Move-Retry $old $bak
    $moved = $true
    Move-Retry $new $old
    $installed = $true
    Get-ChildItem Env: | Where-Object { $_.Name -like '_PYI_*' -or $_.Name -eq '_MEIPASS2' } | ForEach-Object { Remove-Item -LiteralPath ("Env:" + $_.Name) }
    $env:PYINSTALLER_RESET_ENVIRONMENT = '1'
    $env:YTD_UPDATE_READY = $ready
    $child = Start-Process -FilePath $old -WorkingDirectory (Split-Path -Parent $old) -PassThru
    $deadline = (Get-Date).AddSeconds(90)
    do {
        if (Test-Path -LiteralPath $ready) { Write-Log 'New application reported ready.'; Remove-Item -LiteralPath $ready -Force -ErrorAction SilentlyContinue; exit 0 }
        $child.Refresh()
        if ($child.HasExited) { throw "New application exited before startup: $($child.ExitCode)" }
        Start-Sleep -Milliseconds 500
    } while ((Get-Date) -lt $deadline)
    throw 'New application did not report ready within 90 seconds.'
} catch {
    $why = $_.Exception.Message
    Write-Log ("Update failed: " + $why)
    Remove-Item Env:YTD_UPDATE_READY -ErrorAction SilentlyContinue
    try {
        if ($child -and -not $child.HasExited) {
            & taskkill.exe /PID $child.Id /T /F | Out-Null
            $child.WaitForExit(15000) | Out-Null
        }
        if ($installed -and (Test-Path -LiteralPath $old)) {
            Move-Retry $old ($old + '.failed')
        }
        if ($moved -and (Test-Path -LiteralPath $bak)) {
            Move-Retry $bak $old
            Write-Log 'Previous executable restored.'
        }
    } catch { Write-Log ("Rollback failed: " + $_.Exception.Message) }
    try {
        Add-Type -AssemblyName System.Windows.Forms
        [System.Windows.Forms.MessageBox]::Show("Update failed. Check the update log: " + $log, "YouTube Downloader", 'OK', 'Error') | Out-Null
    } catch {}
    exit 1
}
'''

def begin_update(old, new, home, pid=None):
    old, new, home = Path(old), Path(new), Path(home)
    home.mkdir(parents=True, exist_ok=True)
    ready = home / ('ready-' + uuid.uuid4().hex)
    log = home / 'update.log'
    script = script_for(old, new, os.getpid() if pid is None else pid, ready, log)
    encoded = base64.b64encode(script.encode('utf-16le')).decode('ascii')
    if sys.platform == 'win32':
        # PyInstaller sets a temporary DLL directory that external programs should not inherit.
        import ctypes
        ctypes.windll.kernel32.SetDllDirectoryW(None)
    try:
        subprocess.Popen(['powershell.exe','-NoProfile','-NonInteractive','-EncodedCommand',encoded],
                         cwd=str(old.parent), env=clean_environment(),
                         creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)|getattr(subprocess,'DETACHED_PROCESS',0))
    finally:
        if sys.platform == 'win32' and getattr(sys,'frozen',False):
            ctypes.windll.kernel32.SetDllDirectoryW(str(sys._MEIPASS))

def report_ready():
    value = os.environ.pop('YTD_UPDATE_READY',None)
    if value:
        Path(value).write_text('ready',encoding='ascii')
