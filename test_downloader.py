import unittest
from youtube_downloader import valid_url, version, format_args, estimated_size
class Tests(unittest.TestCase):
    def test_urls(self):
        self.assertTrue(valid_url('https://youtu.be/abc'))
        self.assertFalse(valid_url('https://youtube.com.evil.example/x'))
        self.assertFalse(valid_url('https://x@youtube.com/x'))
    def test_version(self):
        self.assertGreater(version('v2.10.0'),version('2.9.0'))
        self.assertIsNone(version('v2.0.0-beta'))
    def test_formats(self):
        self.assertIn('height<=1080',format_args('1080p','MP4')[1])
        self.assertIn('mp3',format_args('1080p','MP3'))
    def test_size(self):
        self.assertEqual(estimated_size({'requested_formats':[{'filesize':1048576},{'filesize':1048576}]}),'2.0 MiB (예상)')
        self.assertEqual(estimated_size({}),'알 수 없음')
