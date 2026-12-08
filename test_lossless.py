import hashlib
import shutil
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import lossless
import youtube_downloader as engine


class LosslessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ffdir = engine.ffmpeg_dir()
        if not cls.ffdir:
            raise RuntimeError('FFmpeg and FFprobe are required for the lossless media tests.')

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)
        self.ffmpeg = lossless.tool(self.ffdir, 'ffmpeg')

    def source(self, name, options):
        source = self.directory / name
        cmd = [self.ffmpeg, '-v', 'error', '-f', 'lavfi', '-i', 'testsrc2=size=160x96:rate=25',
               '-f', 'lavfi', '-i', 'aevalsrc=0.113*sin(2*PI*440*t):s=48000', '-t', '2', '-threads:v', '1']
        subprocess.run(cmd + options + [str(source)], check=True, timeout=30, capture_output=True)
        return source

    def compress(self, path):
        return lossless.compress(self.ffdir, path, subprocess.Popen, lambda: False, lambda _: None)

    def sample_hashes(self, path):
        hashes = []
        for selector, codec, fmt in [('0:v:0', 'rawvideo', 'rawvideo'), ('0:a:0', 'pcm_s32le', 's32le')]:
            samples = subprocess.check_output([self.ffmpeg, '-v', 'error', '-i', str(path),
                                               '-map', selector, '-c', codec, '-threads', '1',
                                               '-f', fmt, '-'], timeout=30)
            hashes.append(hashlib.sha256(samples).digest())
        return hashes

    def test_streamhash_output_versions(self):
        digest = 'abc01234' * 8
        self.assertEqual(lossless.stream_hash('0,v,SHA256=' + digest), (0, digest))
        self.assertEqual(lossless.stream_hash('1,      960000, ' + digest), (1, digest))
        self.assertEqual(lossless.stream_hash('1, 960000, ' + digest + ', S=1, 4, ' + digest), (1, digest))
        self.assertIsNone(lossless.stream_hash('#hash: SHA256'))
        self.assertIsNone(lossless.stream_hash('0, 960000, abc'))

    def test_raw_video_and_24_bit_pcm_keep_samples_and_duration(self):
        source = self.source('original.avi', ['-c:v', 'rawvideo', '-pix_fmt', 'yuv420p', '-c:a', 'pcm_s24le'])
        digest = hashlib.sha256(source.read_bytes()).digest()
        existing = self.directory / 'original.lossless.mkv'
        existing.write_bytes(b'keep')
        out, saved = self.compress(source)
        self.assertGreater(saved, source.stat().st_size // 2)
        self.assertEqual(out.name, 'original.lossless (1).mkv')
        self.assertEqual(existing.read_bytes(), b'keep')
        result = lossless.inspect(self.ffdir, out, subprocess.Popen)
        self.assertEqual([s['codec_name'] for s in result['streams']], ['ffv1', 'flac'])
        self.assertEqual(float(result['format']['duration']), 2)
        self.assertEqual(self.sample_hashes(source), self.sample_hashes(out))
        self.assertEqual(hashlib.sha256(source.read_bytes()).digest(), digest)

    def test_already_encoded_video_can_shrink_by_lossless_reencoding(self):
        source = self.source('intra.mp4', ['-c:v', 'libx264', '-g', '1', '-qp', '1', '-c:a', 'aac'])
        out, saved = self.compress(source)
        self.assertGreater(saved, source.stat().st_size // 10)
        self.assertEqual(out.suffix, '.mp4')
        self.assertEqual(self.sample_hashes(source), self.sample_hashes(out))
        info = lossless.inspect(self.ffdir, out, subprocess.Popen)
        self.assertEqual(float(info['format']['duration']), 2.0)

    def test_reject_content_mismatch_and_clean_temporary_files(self):
        source = self.source('padded.mp4', ['-c:v', 'libx264', '-c:a', 'aac', '-moov_size', '262144'])
        with tempfile.TemporaryDirectory() as directory:
            different = Path(directory) / 'different.mp4'
            subprocess.run([self.ffmpeg, '-v', 'error', '-i', str(source), '-map', '0',
                            '-vf', 'negate', '-c:v', 'libx264', '-qp', '0', '-threads:v', '1',
                            '-c:a', 'copy', str(different)], check=True, timeout=30)
            self.assertLess(different.stat().st_size, source.stat().st_size)
            self.assertNotEqual(self.sample_hashes(source)[0], self.sample_hashes(different)[0])
            original = lossless.inspect(self.ffdir, source, subprocess.Popen)
            lossless.verify_tracks(original, lossless.inspect(self.ffdir, different, subprocess.Popen))
            real_run = lossless.run

            def supply_changed_output(cmd, *args):
                if cmd[-1] == 'pipe:1':
                    return real_run(cmd, *args)
                shutil.copyfile(different, cmd[-1])
                return []

            with patch.object(lossless, 'run', side_effect=supply_changed_output):
                with self.assertRaisesRegex(ValueError, 'SHA-256'):
                    self.compress(source)
        self.assertEqual(list(self.directory.iterdir()), [source])

    def test_two_audio_tracks_subtitles_and_chapters(self):
        video = self.source('input.mp4', ['-c:v', 'libx264', '-c:a', 'aac'])
        source = self.directory / 'multi.mkv'
        captions = self.directory / 'captions.srt'
        captions.write_text('1\n00:00:00,125 --> 00:00:01,500\nConnector\n', encoding='utf-8')
        meta = self.directory / 'chapters.txt'
        meta.write_text(';FFMETADATA1\n[CHAPTER]\nTIMEBASE=1/1000\nSTART=0\nEND=1200\ntitle=Opening\n')
        subprocess.run([self.ffmpeg, '-v', 'error', '-i', str(video), '-i', str(captions),
                        '-f', 'ffmetadata', '-i', str(meta), '-map', '0:v', '-map', '0:a', '-map', '0:a',
                        '-map', '1:s', '-map_chapters', '2', '-metadata:s:a:1', 'language=eng',
                        '-metadata:s:s:0', 'language=kor', '-c', 'copy', '-reserve_index_space', '262144',
                        str(source)], check=True, timeout=30)
        out, saved = self.compress(source)
        self.assertGreater(saved, 0)
        info = lossless.inspect(self.ffdir, out, subprocess.Popen)
        self.assertEqual([s['codec_type'] for s in info['streams']], ['video', 'audio', 'audio', 'subtitle'])
        self.assertEqual(info['streams'][2]['tags']['language'], 'eng')
        self.assertEqual(info['streams'][3]['tags']['language'], 'kor')
        self.assertEqual(info['chapters'][0]['tags']['title'], 'Opening')
        subs = subprocess.check_output([self.ffmpeg, '-v', 'error', '-i', str(out), '-map', '0:s', '-f', 'srt', '-'])
        self.assertIn(b'Connector', subs)

    def test_no_larger_file_and_cancel(self):
        source = self.source('compact.mkv', ['-c:v', 'ffv1', '-c:a', 'flac'])

        def larger(cmd, *_):
            Path(cmd[-1]).write_bytes(b'x' * (source.stat().st_size + 1))
            return []

        with patch.object(lossless, 'run', side_effect=larger):
            self.assertEqual(self.compress(source), (None, 0))
        with self.assertRaises(lossless.Cancelled):
            lossless.compress(self.ffdir, source, subprocess.Popen, lambda: True, lambda _: None)
        self.assertEqual(list(self.directory.iterdir()), [source])
