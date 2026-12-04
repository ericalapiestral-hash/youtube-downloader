"""Windows CI: run a real staged EXE replacement and rollback with an invalid EXE."""
import hashlib
import os
from pathlib import Path
import shutil
import sys
import tempfile
import updater

def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()

def run(exe):
    os.environ['QT_QPA_PLATFORM']='offscreen'
    with tempfile.TemporaryDirectory(prefix='Downloader update test ') as d:
        root=Path(d);os.environ['LOCALAPPDATA']=str(root)
        old=root/'Downloader.exe';new=root/'staged.exe';log=root/'update.log'
        shutil.copy2(exe,old);shutil.copy2(exe,new);original=digest(old)
        for broken in (False,True):
            if broken:new.write_bytes(b'not a Windows executable')
            ready=root/('ready-'+str(broken));ack=root/('ack-'+str(broken))
            p=updater.launch_helper(updater.script_for(old,new,0,ready,log,ack,digest(new),True),root)
            rc=p.wait(timeout=180)
            details=log.read_text(encoding='utf-8-sig',errors='replace') if log.exists() else 'No transaction log'
            helper=root/'update-helper.log'
            if helper.exists():print(helper.read_text(encoding='utf-8',errors='replace'))
            print(details)
            assert (rc!=0 if broken else rc==0), (rc,details)
            assert digest(old)==original
            assert not old.with_name(old.name+'.bak').exists(), 'backup remained'
            assert not old.with_name(old.name+'.update.lock').exists(), 'desktop lock remained'
            assert not list(root.glob(old.name+'.failed-*')), 'failed binary remained'
            assert not new.exists(), 'staged update remained'
        data=log.read_text(encoding='utf-8-sig',errors='replace')
        assert 'SUCCESS' in data and 'ROLLBACK: previous executable restored.' in data,data
        print('Packaged EXE update and rollback passed.')

if __name__=='__main__':run(Path(sys.argv[1]).resolve())
