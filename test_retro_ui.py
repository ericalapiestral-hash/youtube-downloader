import json
import io
import sys
import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QCoreApplication, QEvent, QUrl
import shiboken6
from retro_ui import Window
import youtube_downloader as engine
import media_preview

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

    def test_two_downloads_finish_with_shared_limits_and_distinct_output_files(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config = root / 'settings.json'
            config.write_text(json.dumps({'auto': False, 'folder': directory, 'fragments': 8}))
            with patch.object(engine, 'CONFIG', config), patch.object(engine, 'HOME', root):
                window = Window()
                try:
                    window.ensure_engine = Mock()
                    window.ensure_aria = Mock(return_value='aria2c')
                    window.inspect_selection = Mock(side_effect=AssertionError('extra parallel probe'))
                    barrier = threading.Barrier(2, timeout=8)
                    def transfer(command, row, _meter):
                        self.assertIn('--disk-cache=32M', ' '.join(command))
                        self.assertEqual(command[command.index('--concurrent-fragments') + 1], '4')
                        self.assertIn('ffmpeg_o:-threads 2', command)
                        barrier.wait()
                        path = Path(command[command.index('-P') + 1]) / 'Shared title.mp4'
                        path.write_bytes(bytes([row + 1]))
                        window.batch.update(row, 75)
                        return {'rc': 0, 'throttle': False, 'transient': False, 'paths': [str(path)]}
                    window.run_transfer = transfer
                    for i in range(2):
                        window.url.setText(f'https://example.org/media-{i}.mp4')
                        window.add()
                    with patch.object(engine, 'ffmpeg_dir', return_value=directory):
                        window.start()
                        deadline = time.monotonic() + 10
                        while window.busy and time.monotonic() < deadline:
                            self.app.processEvents()
                            time.sleep(.005)
                    self.assertFalse(window.busy)
                    self.assertEqual([state for _, _, state in window.jobs], ['완료', '완료'], window.log.toPlainText())
                    self.assertEqual({p.read_bytes() for p in root.glob('*.mp4')}, {bytes([1]), bytes([2])})
                    self.assertEqual(window.bar.value(), 100)
                    self.assertIn('완료 2개', window.count.text())
                    self.assertFalse(list(root.glob('.connector-*')))
                    window.ensure_aria.assert_called_once()
                finally:
                    window.poll_timer.stop();window.preview_timer.stop();self.dispose(window)

    def test_compress_menu_runs_batch_and_reports_each_file(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config = root / 'settings.json'
            config.write_text(json.dumps({'auto': False, 'folder': directory}))
            with patch.object(engine, 'CONFIG', config):
                window = Window()
            try:
                names = [str(root / 'one.mp4'), str(root / 'two.mp4')]
                output = root / 'one.lossless.mp4'
                output.write_bytes(b'saved')
                with patch('retro_ui.QFileDialog.getOpenFileNames', return_value=(names, '')), \
                     patch.object(engine, 'ffmpeg_dir', return_value=directory), \
                     patch('retro_ui.lossless.compress', side_effect=[(output, 90), (None, 0)]) as compress, \
                     patch('retro_ui.QMessageBox.information') as report:
                    window.compress_action.trigger()
                    deadline = time.monotonic() + 6
                    while not report.called and time.monotonic() < deadline:
                        self.app.processEvents()
                        time.sleep(.005)
                    self.assertEqual([c.args[1] for c in compress.call_args_list], names)
                    self.assertIn('90바이트', report.call_args.args[2])
                    self.assertIn('two.mp4 · 용량 절감 없음', report.call_args.args[2])
                    self.assertEqual(window.bar.value(), 100)
            finally:
                window.poll_timer.stop();window.preview_timer.stop();self.dispose(window)

    def test_editor_dialog(self):
        from editor_ui import EditorDialog
        with tempfile.TemporaryDirectory() as d:
            dialog=EditorDialog(None,d)
            try:
                self.assertFalse(dialog.export_btn.isEnabled())
                self.assertIn('MP4',[dialog.format.itemText(i) for i in range(dialog.format.count())])
                self.assertFalse(dialog.fast.isEnabled())
            finally:dialog.reject();self.dispose(dialog)

    def test_file_conversion_opens_with_selected_download_and_submits_each_format(self):
        from conversion_ui import ConversionDialog

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config = root / 'settings.json'
            config.write_text(json.dumps({'auto': False, 'folder': directory}))
            source = root / '다운로드.mp4'
            source.touch()
            slides = root / '발표 자료.pptx'
            slides.touch()
            with patch.object(engine, 'CONFIG', config):
                window = Window()
            job = ('https://example.org/video.mp4', '1080p', 'MP4', directory, False)
            window.jobs.append((job, '다운로드', '완료'))
            window.completed_files[job] = str(source)
            window.redraw()
            window.table.selectRow(0)

            def choose(dialog):
                self.assertEqual(dialog.files.rowCount(), 1)
                dialog.add_paths([source, slides])
                self.assertEqual(dialog.files.rowCount(), 2)
                for row, target in enumerate(('gif', 'pdf')):
                    combo = dialog.files.cellWidget(row, 1)
                    self.assertGreaterEqual(combo.findData(target), 0)
                    combo.setCurrentIndex(combo.findData(target))
                dialog.destination.setText(directory)
                self.assertTrue(dialog.convert_button.isEnabled())
                dialog.submit()
                return dialog.result()

            paths = {'media': 'ffmpeg', 'office': 'soffice', 'hangul': None}
            try:
                with patch('retro_ui.conversion_tools.tool_paths', return_value=paths), \
                     patch.object(ConversionDialog, 'exec', new=choose), \
                     patch.object(window, 'convert_files') as convert:
                    window.convert_action.trigger()
                convert.assert_called_once_with([(str(source.resolve()), 'gif'), (str(slides.resolve()), 'pdf')],
                                                directory, [], paths)
                self.assertFalse(window.editor_open)
            finally:
                window.poll_timer.stop();window.preview_timer.stop();self.dispose(window)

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

    def test_subtitle_preview_updates_on_edits_and_seeks(self):
        from subtitle_model import cue
        from subtitle_ui import SubtitleDialog

        dialog = SubtitleDialog(None, '.')
        try:
            dialog.replace_rows([cue(0, 2000, '日本語'), cue(1000, 3000, '한국어')])
            with patch('subtitle_ui.sub.parse_time', side_effect=AssertionError('Playback reparsed a cue')):
                dialog.position_changed(1500)
                self.assertEqual(dialog.preview.text(), '日本語\n한국어')
                dialog.position_changed(2000)
                self.assertEqual(dialog.preview.text(), '한국어')
                dialog.position_changed(500)
                self.assertEqual(dialog.preview.text(), '日本語')

            dialog.table.item(0, 2).setText('English')
            dialog.table.item(1, 0).setText('invalid')
            dialog.position_changed(1500)
            self.assertEqual(dialog.preview.text(), 'English')

            dialog.table.selectRow(0)
            dialog.remove()
            dialog.position_changed(1500)
            self.assertEqual(dialog.preview.text(), '—')

            dialog.replace_rows([cue(0, 2000, 'Replacement')])
            dialog.position_changed(1500)
            self.assertEqual(dialog.preview.text(), 'Replacement')
        finally:
            dialog.dirty = False
            dialog.reject()
            self.dispose(dialog)

    def until(self, ready):
        deadline = time.monotonic() + 8
        while not ready() and time.monotonic() < deadline:
            self.app.processEvents()
            time.sleep(.005)
        self.assertTrue(ready())

    def test_pasted_url_shows_details_before_cover_and_reuses_them(self):
        with tempfile.TemporaryDirectory() as directory:
            config = Path(directory) / 'settings.json'
            config.write_text(json.dumps({'auto': False, 'folder': directory}))
            with patch.object(engine, 'CONFIG', config):
                window = Window()
            cover_started, release_cover = threading.Event(), threading.Event()
            def slow_cover(*args, **kwargs):
                cover_started.set()
                release_cover.wait(6)
                return io.BytesIO(b'')
            video = dict(title='Fixture', duration=65, id='1', thumbnail='https://example.org/cover.jpg',
                         formats=[{'height': 1080}, {'height': 720}])
            url = 'https://example.org/video.mp4'
            try:
                with patch.object(engine, 'engine_ready') as prepare, \
                     patch.object(media_preview, 'extract', return_value=media_preview.display_info(video)) as inspect, \
                     patch.object(engine, 'request', side_effect=slow_cover):
                    window.auto_enabled = True
                    self.app.clipboard().setText(url)
                    window.paste()
                    self.assertEqual(window.preview_timer.interval(), 0)
                    self.until(lambda: cover_started.is_set())
                    self.assertEqual(window.title.text(), 'Fixture')
                    self.assertIn('1:05', window.info.text())
                    self.assertGreaterEqual(window.quality.findText('720p'), 0)
                    self.assertTrue(window.start_btn.isEnabled())
                    window.add()
                    self.assertEqual(window.jobs[0][1], 'Fixture')
                    window.paste()
                    self.until(lambda: window.metadata is not None)
                    self.assertEqual(window.title.text(), 'Fixture')
                    self.assertEqual(inspect.call_count, 1)
                    prepare.assert_called_once_with()
            finally:
                release_cover.set()
                with patch.object(engine, 'CONFIG', config), patch.object(engine, 'HOME', Path(directory)):
                    window.close()
                self.dispose(window)

    def test_early_title_and_replaced_url_events(self):
        with tempfile.TemporaryDirectory() as directory:
            config = Path(directory) / 'settings.json'
            config.write_text(json.dumps({'auto': False, 'folder': directory}))
            with patch.object(engine, 'CONFIG', config):
                window = Window()
            first = 'https://youtu.be/abcdefghijk'
            second = 'https://example.org/two.mp4'
            def extract(url, token, _kill):
                if url == first:
                    token.wait(6)
                    return None
                return media_preview.display_info({'title': 'Second', 'duration': 2})
            try:
                with patch.object(engine, 'engine_ready'), patch.object(media_preview, 'extract', side_effect=extract), \
                     patch.object(engine, 'request', return_value=io.BytesIO(b'{"title":"First"}')):
                    window.url.setText(first)
                    self.until(lambda: window.title.text() == 'First')
                    self.assertIsNone(window.metadata)
                    self.assertTrue(window.url.isEnabled())
                    first_token = window.lookup.token
                    window.url.setText(second)
                    self.until(lambda: window.metadata is not None)
                    self.assertTrue(first_token.is_set())
                    window.preview_event(first_token, 'error', 'old error')
                    window.preview_event(first_token, 'details', media_preview.display_info({'title':'old video'}))
                    window.preview_event(window.lookup.token, 'title', 'late short title')
                    self.assertEqual(window.title.text(), 'Second')
                    self.assertEqual(window.preview_key, second)
                    self.assertNotIn('old error', window.log.toPlainText())
            finally:
                with patch.object(engine, 'CONFIG', config), patch.object(engine, 'HOME', Path(directory)):
                    window.close()
                self.dispose(window)

    def test_starting_work_releases_running_preview_process(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config = root / 'settings.json'
            config.write_text(json.dumps({'auto': False, 'folder': directory}))
            with patch.object(engine, 'CONFIG', config):
                window = Window()
            marker = root / 'extractor-started'
            script = 'import pathlib,sys,time; pathlib.Path(sys.argv[1]).touch(); time.sleep(30)'
            try:
                with patch.object(engine, 'engine_ready'), \
                     patch.object(engine, 'base_command', return_value=[sys.executable, '-c', script, str(marker)]):
                    window.url.setText('https://example.org/slow.mp4')
                    self.until(marker.exists)
                    self.assertFalse(window.busy)
                    def work():
                        with window.engine_lock:
                            return 'foreground finished'
                    self.assertTrue(window.launch('foreground', work))
                    self.until(lambda: not window.busy)
                    self.assertIn('foreground finished', window.status.text())
                    self.assertIsNone(window.metadata)
                    self.assertNotIn('실패', window.log.toPlainText())
            finally:
                with patch.object(engine, 'CONFIG', config), patch.object(engine, 'HOME', Path(directory)):
                    window.close()
                self.dispose(window)

    def test_recent_direct_preview_skips_probe_after_adding_to_queue(self):
        with tempfile.TemporaryDirectory() as directory:
            config = Path(directory) / 'settings.json'
            config.write_text(json.dumps({'auto': False, 'folder': directory}))
            with patch.object(engine, 'CONFIG', config):
                window = Window()
            try:
                url = 'https://example.com/video.mp4'
                window.url.setText(url)
                details = media_preview.display_info({'title': 'Direct video', 'direct': True})
                with patch.object(engine, 'engine_ready'), patch.object(media_preview, 'extract', return_value=details):
                    window.preview()
                    self.until(lambda: window.preview_key == url)
                window.add()
                self.assertFalse(window.url.text())

                window.ensure_engine = Mock()
                window.ensure_aria = Mock(return_value=None)
                window.inspect_selection = Mock(return_value=None)
                window.media_command = Mock(return_value=['yt-dlp'])
                window.run_transfer = Mock(return_value={'rc': 0, 'transient': False, 'throttle': False})
                window.launch = lambda _label, work, _cancelable: work()

                with patch('retro_ui.time.monotonic', return_value=window.single_transfer_until[url] - 1):
                    window.start()
                window.inspect_selection.assert_not_called()

                with patch('retro_ui.time.monotonic', return_value=window.single_transfer_until[url]):
                    window.start()
                window.inspect_selection.assert_called_once_with(url, window.jobs[0][0][1], 'MP4')
            finally:
                window.poll_timer.stop()
                window.preview_timer.stop()
                self.dispose(window)

    def test_aria_is_checked_after_native_jobs_and_only_once(self):
        with tempfile.TemporaryDirectory() as directory:
            config = Path(directory) / 'settings.json'
            config.write_text(json.dumps({'auto': False, 'folder': directory, 'queue_workers': 1}))
            with patch.object(engine, 'CONFIG', config):
                window = Window()
            try:
                window.ensure_engine = Mock()
                window.inspect_selection = Mock(return_value=None)
                window.launch = lambda _label, work, _cancelable: work()
                calls = []

                def ensure_aria():
                    calls.append('aria-check')
                    return 'aria2c'

                def transfer(command, *_):
                    calls.append(tuple(command))
                    return {'rc': 0, 'transient': False, 'throttle': False}

                window.ensure_aria = ensure_aria
                window.run_transfer = transfer
                window.media_command = lambda url, _q, _k, _d, _r, _n, aria: [url, aria]
                native = 'https://www.twitch.tv/videos/123'
                http = 'https://www.youtube.com/watch?v=example'
                todo = [(i, (url, '720p', 'MP4', directory, False)) for i, url in enumerate((native, http, http))]
                window.download(todo)
                self.assertEqual(calls, [(native, None), 'aria-check', (http, 'aria2c'), (http, 'aria2c')])
            finally:
                window.poll_timer.stop()
                window.preview_timer.stop()
                self.dispose(window)
