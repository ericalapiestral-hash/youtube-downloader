import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtWidgets import QApplication
from retro_ui import Window
import youtube_downloader as engine

class RetroUITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_window_and_queue(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = Path(d)/'settings.json'
            cfg.write_text(json.dumps({'auto':False,'folder':d}),encoding='utf-8')
            with patch.object(engine,'CONFIG',cfg), patch.object(engine,'HOME',Path(d)):
                w=Window()
                try:
                    self.assertIn('Retro Modern',w.windowTitle())
                    w.url.setText('https://youtu.be/one')
                    w.add()
                    w.url.setText('https://youtu.be/two')
                    w.add()
                    self.assertEqual(w.table.rowCount(),2)
                    w.table.selectRow(1)
                    w.move(-1)
                    self.assertEqual(w.jobs[0][0][0],'https://youtu.be/two')
                    w.dark.setChecked(True)
                    self.assertIn('#292f36',self.app.styleSheet())
                    w.preset('MP3','1080p')
                    self.assertFalse(w.quality.isEnabled())
                    w.save()
                    self.assertTrue(json.loads(cfg.read_text(encoding='utf-8'))['retro_dark'])
                finally:
                    w.close()
