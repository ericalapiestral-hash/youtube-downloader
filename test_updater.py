import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import updater

class UpdaterTests(unittest.TestCase):
    def test_clean_environment(self):
        with patch.dict(os.environ,{'_PYI_APPLICATION_HOME_DIR':'old','_MEIPASS2':'old','YTD_UPDATE_READY':'stale','KEEP_ME':'yes'}):
            env=updater.clean_environment()
            self.assertNotIn('_PYI_APPLICATION_HOME_DIR',env)
            self.assertNotIn('_MEIPASS2',env)
            self.assertNotIn('YTD_UPDATE_READY',env)
            self.assertEqual(env['KEEP_ME'],'yes')
            self.assertEqual(env['PYINSTALLER_RESET_ENVIRONMENT'],'1')
    def test_startup_signal(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'ready'
            with patch.dict(os.environ,{'YTD_UPDATE_READY':str(p)}):
                updater.report_ready()
                self.assertEqual(p.read_text(),'ready')
                self.assertNotIn('YTD_UPDATE_READY',os.environ)
    def test_handoff_script(self):
        script=updater.script_for("C:/User's files/app.exe",'C:/new.exe',123,'C:/ready','C:/update.log')
        self.assertIn("User''s files",script)
        self.assertIn('$parentId=123',script)
        self.assertIn('Move-Retry $bak $old',script)
        self.assertIn('PYINSTALLER_RESET_ENVIRONMENT',script)

    def test_manifest_and_checksum(self):
        import update_service as u
        h='a'*64
        info=u.from_manifest(dict(schema=1,version='v3.2.0',name='Downloader.exe',size=100,sha256=h))
        self.assertEqual(info['sha256'],h)
        self.assertEqual(u.checksum_for((h+'  Downloader.exe\n').encode(),'Downloader.exe'),h)
        with self.assertRaises(ValueError):u.validate(dict(info,url='https://example.com/Downloader.exe'))
    def test_staging_verifies_and_preserves_current(self):
        import io, hashlib
        import update_service as u
        data=b'new binary';h=hashlib.sha256(data).hexdigest()
        info=u.from_manifest(dict(schema=1,version='v3.2.0',name='Downloader.exe',size=len(data),sha256=h))
        with tempfile.TemporaryDirectory() as d:
            old=Path(d)/'Downloader.exe';old.write_bytes(b'old binary')
            with patch.object(u,'read_small',return_value=(h+'  Downloader.exe').encode()),patch.object(u,'open_url',return_value=io.BytesIO(data)):
                new,actual=u.stage(info,old)
            self.assertEqual(old.read_bytes(),b'old binary')
            self.assertEqual(new.read_bytes(),data)
            self.assertEqual(actual,h)
    def test_cancel_does_not_replace_current(self):
        import update_service as u
        info=u.from_manifest(dict(schema=1,version='v3.2.0',name='Downloader.exe',size=10,sha256='a'*64))
        with tempfile.TemporaryDirectory() as d:
            old=Path(d)/'Downloader.exe';old.write_bytes(b'old')
            with self.assertRaises(u.Cancelled):u.stage(info,old,cancel=lambda:True)
            self.assertEqual(old.read_bytes(),b'old')
            self.assertEqual(list(Path(d).iterdir()),[old])

    def test_confirmed_cleanup_only_after_acknowledged_start(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);exe=root/'Connector.exe';exe.write_bytes(b'MZtest')
            bak=root/'Connector.exe.bak';bak.write_bytes(b'old')
            lock=root/'Connector.exe.update.lock';lock.touch()
            marker=root/'ready';marker.touch()
            other=root/'other.exe.bak';other.touch()
            self.assertFalse(updater.cleanup_confirmed_update(exe,marker,root))
            self.assertTrue(bak.exists())
            marker.unlink()
            self.assertTrue(updater.cleanup_confirmed_update(exe,marker,root))
            self.assertFalse(bak.exists())
            self.assertFalse(lock.exists())
            self.assertTrue(other.exists())
            self.assertTrue(exe.exists())
    def test_cleanup_preserves_backup_if_executable_missing(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);bak=root/'Connector.exe.bak';bak.touch()
            self.assertFalse(updater.cleanup_confirmed_update(root/'Connector.exe',root/'ready',root))
            self.assertTrue(bak.exists())
