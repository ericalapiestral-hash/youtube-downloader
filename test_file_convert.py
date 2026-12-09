import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import conversion_tools
import file_convert
import youtube_downloader as engine


class FileConversionTests(unittest.TestCase):
    def test_target_choices_match_input_type(self):
        self.assertIn('hwpx', file_convert.targets('기획서.HWP'))
        self.assertIn('hwp', file_convert.targets('기획서.hwpx'))
        self.assertIn('pdf', file_convert.targets('소개.pptx'))
        self.assertIn('csv', file_convert.targets('통계.xlsx'))
        self.assertIn('mp4', file_convert.targets('움짤.gif'))
        self.assertIn('gif', file_convert.targets('영상.mp4'))
        self.assertNotIn('xlsx', file_convert.targets('소개.pptx'))
        self.assertNotIn('jpg', file_convert.targets('사진.jpeg'))
        self.assertEqual(file_convert.targets('program.exe'), ())

    def test_rhwp_installer_rejects_modified_package(self):
        from io import BytesIO
        with tempfile.TemporaryDirectory() as directory, patch.object(engine, 'HOME', Path(directory)), \
             patch.object(engine, 'request', return_value=BytesIO(b'different')), \
             patch.object(conversion_tools, 'RHWP_SIZE', len(b'different')):
            with self.assertRaisesRegex(ValueError, 'SHA-256'):
                conversion_tools.install_rhwp(lambda: False)
            self.assertFalse(conversion_tools.rhwp_folder().exists())

    def test_mp4_to_gif_and_back_preserves_the_animation(self):
        ffdir = engine.ffmpeg_dir()
        self.assertIsNotNone(ffdir, 'FFmpeg and FFprobe are required.')
        tools = {'media': ffdir}
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / '원본 영상.mp4'
            ffmpeg = file_convert.tool(ffdir, 'ffmpeg')
            ffprobe = file_convert.tool(ffdir, 'ffprobe')
            subprocess.run([ffmpeg, '-v', 'error', '-f', 'lavfi', '-i', 'testsrc2=size=160x96:rate=20',
                            '-f', 'lavfi', '-i', 'sine=frequency=410:sample_rate=48000',
                            '-t', '1.6', '-c:v', 'libx264', '-threads:v', '1',
                            '-c:a', 'aac', str(source)], check=True, timeout=30)
            before = source.read_bytes()
            existing = source.with_suffix('.gif')
            existing.write_bytes(b'existing output')

            def convert(path, target):
                return file_convert.convert(path, target, None, tools, subprocess.Popen,
                                            lambda: False, lambda _: None)[0]

            gif = convert(source, 'gif')
            mp4 = convert(gif, 'mp4')
            mp3 = convert(source, 'mp3')
            mkv = convert(source, 'mkv')
            cover = convert(gif, 'png')

            def identify(path):
                return json.loads(subprocess.check_output([
                    ffprobe, '-v', 'error', '-count_frames', '-show_streams', '-show_format',
                    '-of', 'json', str(path)], timeout=30))

            animation = identify(gif)
            video = identify(mp4)
            self.assertEqual(gif.name, '원본 영상 (1).gif')
            self.assertEqual(animation['streams'][0]['codec_name'], 'gif')
            self.assertEqual(video['streams'][0]['codec_name'], 'h264')
            self.assertGreater(int(video['streams'][0]['nb_read_frames']), 15)
            self.assertAlmostEqual(float(video['format']['duration']), 1.6, delta=.16)
            self.assertEqual(identify(mp3)['streams'][0]['codec_name'], 'mp3')
            self.assertEqual([s['codec_name'] for s in identify(mkv)['streams']], ['h264', 'aac'])
            self.assertTrue(cover.read_bytes().startswith(b'\x89PNG'))
            self.assertEqual(source.read_bytes(), before)
            self.assertEqual(existing.read_bytes(), b'existing output')
            self.assertFalse(list(root.glob('.connector-convert-*')))

    def test_invalid_conversion_is_rejected_before_opening_an_engine(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / '보고서.txt'
            source.write_text('보고 데이터', encoding='utf-8')
            with self.assertRaises(ValueError):
                file_convert.convert(source, 'mp4', None, {}, subprocess.Popen, lambda: False, lambda _: None)
            with self.assertRaises(conversion_tools.Cancelled):
                file_convert.convert(source, 'docx', None, {}, subprocess.Popen, lambda: True, lambda _: None)
            self.assertEqual(list(source.parent.iterdir()), [source])
