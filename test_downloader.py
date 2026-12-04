import unittest
from youtube_downloader import valid_url, version, format_args, estimated_size, platform_for, normalize_url, duration_label, release_asset_name
class Tests(unittest.TestCase):
    def test_urls(self):
        self.assertTrue(valid_url('https://youtu.be/abc'))
        self.assertEqual(platform_for('https://youtube.com.evil.example/x'),'기타 사이트')
        self.assertTrue(valid_url('https://example.org/video.mp4'))
        self.assertFalse(valid_url('file:///C:/video.mp4'))
        self.assertFalse(valid_url('http://127.0.0.1/video.mp4'))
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

    def test_platforms(self):
        self.assertEqual(platform_for('https://chzzk.naver.com/video/123'),'치지직')
        self.assertEqual(platform_for('https://vod.sooplive.co.kr/player/123'),'SOOP')
        self.assertEqual(platform_for('https://www.twitch.tv/videos/123'),'Twitch')
        self.assertEqual(platform_for('https://kick.com/channel/videos/id'),'Kick')
        self.assertEqual(normalize_url('https://vod.sooplive.co.kr/player/123'),'https://vod.sooplive.com/player/123')
        self.assertEqual(normalize_url('https://vod.afreecatv.com/player/123'),'https://vod.sooplive.com/player/123')
        self.assertEqual(normalize_url('https://chzzk.naver.com/video/123'),'https://chzzk.naver.com/video/123')
    def test_split_vod(self):
        data={'entries':[{'duration':3600,'filesize':1048576},{'duration':120,'filesize':1048576}]}
        self.assertEqual(duration_label(data),'1:02:00')
        self.assertEqual(estimated_size(data),'2.0 MiB (예상)')
        self.assertEqual(estimated_size({'entries':[{},{}]}),'알 수 없음')
    def test_update_compatibility(self):
        self.assertEqual(release_asset_name({'assets':[{'name':'YouTubeDownloader.exe'}]}),'YouTubeDownloader.exe')
        self.assertEqual(release_asset_name({'assets':[{'name':'YouTubeDownloader.exe'},{'name':'Downloader.exe'}]}),'Downloader.exe')

    def test_actual_heights_and_completed_file(self):
        from youtube_downloader import available_heights, safe_completed_path
        import tempfile
        from pathlib import Path
        a={'formats':[{'height':1080,'vcodec':'avc1'},{'height':720,'vcodec':'avc1'},{'height':2160,'has_drm':True},{'height':480,'vcodec':'none'}]}
        b={'formats':[{'height':720,'vcodec':'avc1'}]}
        self.assertEqual(available_heights(a),[1080,720])
        self.assertEqual(available_heights({'entries':[a,b]}),[720])
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'video.mp4';p.touch()
            self.assertEqual(safe_completed_path(str(p),d),p.resolve())
            bad=Path(d)/'bad.exe';bad.touch()
            self.assertIsNone(safe_completed_path(str(bad),d))
