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
