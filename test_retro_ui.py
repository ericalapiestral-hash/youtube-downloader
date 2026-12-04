import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QCoreApplication, QEvent, QUrl
import shiboken6
from retro_ui import Window
import youtube_downloader as engine

class RetroUITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.owns_app = QApplication.instance() is None
        cls.app = QApplication.instance() or QApplication([])
        cls.app.setQuitOnLastWindowClosed(False)

    @classmethod
    def tearDownClass(cls):
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        cls.app.processEvents()
        if cls.owns_app:
            app=cls.app;cls.app=None
            shiboken6.delete(app)

    def dispose(self, widget):
        widget.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.app.processEvents()

    def test_window_and_queue(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = Path(d)/'settings.json'
            cfg.write_text(json.dumps({'auto':False,'folder':d}),encoding='utf-8')
            with patch.object(engine,'CONFIG',cfg), patch.object(engine,'HOME',Path(d)):
                w=Window()
                try:
                    self.assertEqual(w.windowTitle(),'Connector')
                    self.assertFalse(hasattr(w,'workspace_nav'))
                    self.assertIs(w.menu_btn.menu(),w.workspace_menu)
                    self.assertFalse(w.workspace_menu.isVisible())
                    self.assertFalse(w.menu_btn.icon().isNull())
                    self.assertTrue(w.extract_action.isChecked())
                    self.assertIn('Extract',w.extract_action.text())
                    self.assertIn('Studio',w.studio_action.text())
                    self.assertIn('Subtitle',w.subtitle_action.text())
                    with patch.object(w,'edit_media') as fn:
                        w.studio_action.trigger();fn.assert_called_once_with()
                    w.busy=True;w.prepare_workspace_menu()
                    self.assertFalse(w.studio_action.isEnabled())
                    self.assertFalse(w.subtitle_action.isEnabled())
                    w.busy=False;w.prepare_workspace_menu()
                    self.assertTrue(w.studio_action.isEnabled())
                    w.url.setText('https://youtu.be/one')
                    w.add()
                    w.url.setText('https://chzzk.naver.com/video/123')
                    self.assertIn('치지직',w.platform.text())
                    w.add()
                    self.assertEqual(w.table.rowCount(),2)
                    self.assertEqual(w.table.columnCount(),5)
                    self.assertFalse(w.windowIcon().isNull())
                    self.assertIn('썸네일',[w.kind.itemText(i) for i in range(w.kind.count())])
                    self.assertEqual(len(w.jobs[0][0]),5)
                    self.assertGreaterEqual(w.add_btn.minimumHeight(),32)
                    w.resize(820,620);w.show();self.app.processEvents()
                    self.assertTrue(w.scroll.widgetResizable())
                    self.assertFalse(w.form.geometry().intersects(w.preview_panel.geometry()))
                    w.resize(1120,900);self.app.processEvents()
                    self.assertFalse(w.form.geometry().intersects(w.preview_panel.geometry()))
                    w.table.selectRow(1)
                    w.move(-1)
                    self.assertEqual(w.jobs[0][0][0],'https://chzzk.naver.com/video/123')
                    w.dark.setChecked(True)
                    self.assertIn('#101113',self.app.styleSheet())
                    self.assertNotIn('#173B63',self.app.styleSheet())
                    self.assertFalse(w.brand_icon.pixmap().isNull())
                    w.dark.setChecked(False)
                    self.assertIn('#F3F3F4',self.app.styleSheet())
                    self.assertFalse(w.brand_icon.pixmap().isNull())
                    w.dark.setChecked(True)
                    self.assertEqual(w.command_bar.parent(),w.centralWidget())
                    w.preset('MP3','1080p')
                    self.assertFalse(w.quality.isEnabled())
                    w.save()
                    self.assertTrue(json.loads(cfg.read_text(encoding='utf-8'))['retro_dark'])
                finally:
                    w.poll_timer.stop();w.preview_timer.stop();w.close();self.dispose(w)

    def test_editor_dialog(self):
        from editor_ui import EditorDialog
        with tempfile.TemporaryDirectory() as d:
            dialog=EditorDialog(None,d)
            try:
                self.assertFalse(dialog.export_btn.isEnabled())
                self.assertIn('MP4',[dialog.format.itemText(i) for i in range(dialog.format.count())])
                self.assertFalse(dialog.fast.isEnabled())
            finally:dialog.reject();self.dispose(dialog)

    def test_studio_workspace(self):
        from studio_ui import StudioDialog
        with tempfile.TemporaryDirectory() as d:
            dialog=StudioDialog(None,d)
            try:
                self.assertEqual(dialog.windowTitle(),'Connector Studio')
                self.assertFalse(dialog.export.isEnabled())
                self.assertEqual(dialog.sequence.count(),0)
                self.assertEqual(dialog.res.currentText(),'1080p')
                self.assertEqual(dialog.fps.currentText(),'30')
            finally:
                dialog.player.stop();dialog.player.setSource(QUrl());dialog.reject();self.dispose(dialog)

    def test_subtitle_workspace(self):
        from subtitle_ui import SubtitleDialog
        with tempfile.TemporaryDirectory() as d:
            dialog=SubtitleDialog(None,d)
            try:
                self.assertFalse(dialog.export.isEnabled())
                dialog.add()
                dialog.table.item(0,2).setText('日本語 / 한국어')
                self.assertEqual(dialog.rows()[0]['text'],'日本語 / 한국어')
            finally:
                dialog.dirty=False;dialog.reject();self.dispose(dialog)
