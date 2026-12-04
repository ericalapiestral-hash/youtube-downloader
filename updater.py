"""Transactional Windows updater with helper acknowledgement and verified rollback."""
import base64
import hashlib
import os
import subprocess
import sys
import time
import uuid
from datetime import datetime
from pathlib import Path

def log_line(home,message):
    try:
        home=Path(home);home.mkdir(parents=True,exist_ok=True)
        with (home/'update.log').open('a',encoding='utf-8') as f:f.write(datetime.now().isoformat(timespec='seconds')+' '+str(message)+'\n')
    except OSError:pass

def clean_environment():
    env={k:v for k,v in os.environ.items() if not k.upper().startswith(('_PYI_', 'PYINSTALLER_')) and k.upper() not in ('_MEIPASS2','YTD_UPDATE_READY','YTD_UPDATE_SKIP','PSMODULEPATH')}
    env['PYINSTALLER_RESET_ENVIRONMENT']='1'
    return env

def script_for(old,new,pid,ready,log,ack=None,digest=None,test=False):
    def q(s):return "'"+str(s).replace("'","''")+"'"
    ack=ack or str(ready)+'.ack'
    if not digest:digest=hashlib.sha256(Path(new).read_bytes()).hexdigest() if Path(new).is_file() else ''
    prefix='\n'.join(('$old='+q(old),'$new='+q(new),'$ready='+q(ready),'$log='+q(log),'$ack='+q(ack),'$digest='+q(digest),'$parentId='+str(int(pid)),'$test='+('$true' if test else '$false')))
    return prefix+r'''
$ErrorActionPreference='Stop'
$bak=$old+'.bak'
$moved=$false
$installed=$false
$child=$null
$lock=$null
function Write-Log([string]$message) {
    try { Add-Content -LiteralPath $log -Value ("$(Get-Date -Format o) $message") -Encoding UTF8 } catch {}
}
function Move-Retry([string]$src,[string]$dst) {
    for ($i=0;$i -lt 80;$i++) {
        try { Move-Item -LiteralPath $src -Destination $dst -Force -ErrorAction Stop;return }
        catch { if ($i -eq 79) {throw};Start-Sleep -Milliseconds 500 }
    }
}
function Start-App([bool]$rollback) {
    Get-ChildItem Env: | Where-Object { $_.Name -like '_PYI_*' -or $_.Name -eq '_MEIPASS2' } | ForEach-Object { Remove-Item -LiteralPath ("Env:"+$_.Name) }
    $env:PYINSTALLER_RESET_ENVIRONMENT='1'
    $env:YTD_UPDATE_SKIP='1'
    if ($rollback) { Remove-Item Env:YTD_UPDATE_READY -ErrorAction SilentlyContinue }
    else { $env:YTD_UPDATE_READY=$ready }
    if ($test) { $proc = Start-Process -FilePath $old -WorkingDirectory (Split-Path -Parent $old) -ArgumentList '--smoke-test' -PassThru }
    else { $proc = Start-Process -FilePath $old -WorkingDirectory (Split-Path -Parent $old) -PassThru }
    return $proc
}
try {
    $lock=[System.IO.File]::Open($old+'.update.lock','OpenOrCreate','ReadWrite','None')
    if (!(Test-Path -LiteralPath $new -PathType Leaf) -or !(Test-Path -LiteralPath $old -PathType Leaf)) {throw 'Missing update or current executable.'}
    $sha=[System.Security.Cryptography.SHA256]::Create()
    $inputStream=[System.IO.File]::OpenRead($new)
    try {$actual=[BitConverter]::ToString($sha.ComputeHash($inputStream)).Replace('-','')}
    finally {$inputStream.Dispose();$sha.Dispose()}
    if ($digest -notmatch '^[a-fA-F0-9]{64}
    Set-Content -LiteralPath $ack -Value 'ready' -Encoding ASCII
    Write-Log 'Helper ready; waiting for application exit.'
    if ($parentId -gt 0) {
        $p=Get-Process -Id $parentId -ErrorAction SilentlyContinue
        if ($p -and (-not $p.WaitForExit(60000))) {throw 'Old application did not exit.'}
    }
    # Renaming the old executable may require waiting for the onefile parent to release it.
    Move-Retry $old $bak
    $moved=$true
    Move-Retry $new $old
    $installed=$true
    $child=Start-App $false
    $deadline=(Get-Date).AddSeconds(90)
    do {
        if (Test-Path -LiteralPath $ready) {
            Write-Log 'SUCCESS: new application started.'
            Remove-Item -LiteralPath $ready -Force -ErrorAction SilentlyContinue
            if ($test) { $child.WaitForExit(15000) | Out-Null }
            exit 0
        }
        $child.Refresh()
        if ($child.HasExited) {throw "New application exited before startup: $($child.ExitCode)"}
        Start-Sleep -Milliseconds 500
    } while ((Get-Date) -lt $deadline)
    throw 'New application startup timed out.'
} catch {
    $why=$_.Exception.Message
    Write-Log ("FAILED: "+$why)
    try {
        if ($child -and (-not $child.HasExited)) {
            & taskkill.exe /PID $child.Id /T /F | Out-Null
            $child.WaitForExit(15000) | Out-Null
        }
        if ($installed -and (Test-Path -LiteralPath $old)) {
            Move-Retry $old ($old+'.failed')
        }
        if ($moved -and (Test-Path -LiteralPath $bak)) {
            Move-Retry $bak $old
            Write-Log 'ROLLBACK: previous executable restored.'
            if (!$test) { Start-App $true | Out-Null }
        } elseif (!$moved -and (Test-Path -LiteralPath $ack) -and !$test) {
            # Relaunch only if the original process has already exited.
            if (!(Get-Process -Id $parentId -ErrorAction SilentlyContinue)) {Start-App $true | Out-Null}
        }
    } catch {Write-Log ("ROLLBACK ERROR: "+$_.Exception.Message)}
    if (!$test -and (Test-Path -LiteralPath $ack)) {
        try {
            Add-Type -AssemblyName System.Windows.Forms
            [System.Windows.Forms.MessageBox]::Show("Update failed. Previous version restored if possible. Log: "+$log,"Downloader",'OK','Error') | Out-Null
        } catch {}
    }
    exit 1
} finally {
    if ($lock) {$lock.Dispose()}
    Remove-Item -LiteralPath $ack -Force -ErrorAction SilentlyContinue
}
'''

def launch_helper(script,cwd,diagnostic=None):
    encoded=base64.b64encode(script.encode('utf-16le')).decode('ascii')
    powershell=Path(os.environ.get('SystemRoot',r'C:\Windows'))/'System32'/'WindowsPowerShell'/'v1.0'/'powershell.exe'
    if sys.platform=='win32':
        import ctypes
        ctypes.windll.kernel32.SetDllDirectoryW(None)
    try:
        diagnostic=Path(diagnostic or Path(cwd)/'update-helper.log')
        with diagnostic.open('ab') as output:
            return subprocess.Popen([str(powershell),'-NoProfile','-NonInteractive','-EncodedCommand',encoded],cwd=str(cwd),env=clean_environment(),stdin=subprocess.DEVNULL,stdout=output,stderr=subprocess.STDOUT,
                creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    finally:
        if sys.platform=='win32' and getattr(sys,'frozen',False):
            ctypes.windll.kernel32.SetDllDirectoryW(str(sys._MEIPASS))

def begin_update(old,new,home,pid=None,digest=None):
    old,new,home=Path(old),Path(new),Path(home)
    home.mkdir(parents=True,exist_ok=True)
    token=uuid.uuid4().hex
    ready=home/('ready-'+token);ack=home/('ack-'+token)
    process=launch_helper(script_for(old,new,os.getpid() if pid is None else pid,ready,home/'update.log',ack,digest),old.parent,home/'update-helper.log')
    deadline=time.monotonic()+12
    while time.monotonic()<deadline:
        if ack.exists():return
        if process.poll() is not None:raise RuntimeError('업데이트 도우미 시작 실패. update.log 확인')
        time.sleep(.1)
    # Do not close the application unless the helper has acknowledged.
    process.terminate()
    raise RuntimeError('업데이트 도우미 응답 시간 초과. 현재 버전 유지')

def report_ready():
    value=os.environ.pop('YTD_UPDATE_READY',None)
    if value:Path(value).write_text('ready',encoding='ascii')
 -or $actual -ne $digest) {throw 'Staged update checksum mismatch.'}
    Set-Content -LiteralPath $ack -Value 'ready' -Encoding ASCII
    Write-Log 'Helper ready; waiting for application exit.'
    if ($parentId -gt 0) {
        $p=Get-Process -Id $parentId -ErrorAction SilentlyContinue
        if ($p -and (-not $p.WaitForExit(60000))) {throw 'Old application did not exit.'}
    }
    # Renaming the old executable may require waiting for the onefile parent to release it.
    Move-Retry $old $bak
    $moved=$true
    Move-Retry $new $old
    $installed=$true
    $child=Start-App $false
    $deadline=(Get-Date).AddSeconds(90)
    do {
        if (Test-Path -LiteralPath $ready) {
            Write-Log 'SUCCESS: new application started.'
            Remove-Item -LiteralPath $ready -Force -ErrorAction SilentlyContinue
            if ($test) { $child.WaitForExit(15000) | Out-Null }
            exit 0
        }
        $child.Refresh()
        if ($child.HasExited) {throw "New application exited before startup: $($child.ExitCode)"}
        Start-Sleep -Milliseconds 500
    } while ((Get-Date) -lt $deadline)
    throw 'New application startup timed out.'
} catch {
    $why=$_.Exception.Message
    Write-Log ("FAILED: "+$why)
    try {
        if ($child -and (-not $child.HasExited)) {
            & taskkill.exe /PID $child.Id /T /F | Out-Null
            $child.WaitForExit(15000) | Out-Null
        }
        if ($installed -and (Test-Path -LiteralPath $old)) {
            Move-Retry $old ($old+'.failed')
        }
        if ($moved -and (Test-Path -LiteralPath $bak)) {
            Move-Retry $bak $old
            Write-Log 'ROLLBACK: previous executable restored.'
            if (!$test) { Start-App $true | Out-Null }
        } elseif (!$moved -and (Test-Path -LiteralPath $ack) -and !$test) {
            # Relaunch only if the original process has already exited.
            if (!(Get-Process -Id $parentId -ErrorAction SilentlyContinue)) {Start-App $true | Out-Null}
        }
    } catch {Write-Log ("ROLLBACK ERROR: "+$_.Exception.Message)}
    if (!$test -and (Test-Path -LiteralPath $ack)) {
        try {
            Add-Type -AssemblyName System.Windows.Forms
            [System.Windows.Forms.MessageBox]::Show("Update failed. Previous version restored if possible. Log: "+$log,"Downloader",'OK','Error') | Out-Null
        } catch {}
    }
    exit 1
} finally {
    if ($lock) {$lock.Dispose()}
    Remove-Item -LiteralPath $ack -Force -ErrorAction SilentlyContinue
}
'''

def launch_helper(script,cwd,diagnostic=None):
    encoded=base64.b64encode(script.encode('utf-16le')).decode('ascii')
    powershell=Path(os.environ.get('SystemRoot',r'C:\Windows'))/'System32'/'WindowsPowerShell'/'v1.0'/'powershell.exe'
    if sys.platform=='win32':
        import ctypes
        ctypes.windll.kernel32.SetDllDirectoryW(None)
    try:
        diagnostic=Path(diagnostic or Path(cwd)/'update-helper.log')
        with diagnostic.open('ab') as output:
            return subprocess.Popen([str(powershell),'-NoProfile','-NonInteractive','-EncodedCommand',encoded],cwd=str(cwd),env=clean_environment(),stdin=subprocess.DEVNULL,stdout=output,stderr=subprocess.STDOUT,
                creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    finally:
        if sys.platform=='win32' and getattr(sys,'frozen',False):
            ctypes.windll.kernel32.SetDllDirectoryW(str(sys._MEIPASS))

def begin_update(old,new,home,pid=None,digest=None):
    old,new,home=Path(old),Path(new),Path(home)
    home.mkdir(parents=True,exist_ok=True)
    token=uuid.uuid4().hex
    ready=home/('ready-'+token);ack=home/('ack-'+token)
    process=launch_helper(script_for(old,new,os.getpid() if pid is None else pid,ready,home/'update.log',ack,digest),old.parent,home/'update-helper.log')
    deadline=time.monotonic()+12
    while time.monotonic()<deadline:
        if ack.exists():return
        if process.poll() is not None:raise RuntimeError('업데이트 도우미 시작 실패. update.log 확인')
        time.sleep(.1)
    # Do not close the application unless the helper has acknowledged.
    process.terminate()
    raise RuntimeError('업데이트 도우미 응답 시간 초과. 현재 버전 유지')

def report_ready():
    value=os.environ.pop('YTD_UPDATE_READY',None)
    if value:Path(value).write_text('ready',encoding='ascii')
