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

    def test_winget_no_upgrade(self):
        import youtube_downloader as e
        self.assertTrue(e.winget_no_upgrade(0x8A15002B))
        self.assertTrue(e.winget_no_upgrade(-1978335189))
        self.assertFalse(e.winget_no_upgrade(1))
    def test_dependency_policy_and_paths(self):
        import youtube_downloader as e
        from unittest.mock import patch
        with patch.object(e,'ffmpeg_dir',return_value='C:/ffmpeg/bin'),patch.object(e,'tool_path',return_value=None):
            args=e.base_command(url='https://chzzk.naver.com/video/123')
            self.assertIn('--ffmpeg-location',args)
            self.assertNotIn('--js-runtimes',args)
        with patch.object(e,'ffmpeg_dir',return_value=None),patch.object(e,'tool_path',return_value=None):
            self.assertIsInstance(e.base_command(metadata=True),list)
            with self.assertRaises(RuntimeError):e.base_command()
    def test_ffmpeg_pair(self):
        import youtube_downloader as e
        from unittest.mock import patch
        from pathlib import Path
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'ffmpeg.exe';p.touch()
            with patch.object(e,'tool_candidates',return_value=iter([p])):
                self.assertIsNone(e.ffmpeg_dir())
            p.with_name('ffprobe.exe').touch()
            with patch.object(e,'tool_candidates',return_value=iter([p])):
                self.assertEqual(e.ffmpeg_dir(),str(p.parent))

    def test_fragment_modes(self):
        import youtube_downloader as e
        from unittest.mock import patch
        self.assertEqual(e.fragment_count('16'),16)
        self.assertEqual(e.fragment_count('bad'),8)
        self.assertEqual(e.fragment_count(99),8)
        with patch.object(e,'ffmpeg_dir',return_value='C:/ffmpeg/bin'),patch.object(e,'tool_path',return_value=None):
            for n in (1,4,8,16,32):
                args=e.base_command(fragments=n)
                self.assertEqual(args[args.index('--concurrent-fragments')+1],str(n))
            self.assertNotIn('--concurrent-fragments',e.base_command(metadata=True))

    def test_media_kind(self):
        import youtube_downloader as e
        for url in ('https://chzzk.naver.com/clips/Ab_C-123','https://youtube.com/clip/Ugkx123','https://clips.twitch.tv/Example','https://vod.sooplive.com/player/123/catchstory'):
            self.assertTrue(e.is_clip(url),url)
        self.assertFalse(e.is_clip('https://chzzk.naver.com/video/123'))
        self.assertIn('다시보기',e.media_kind('https://www.twitch.tv/videos/123'))
        self.assertEqual(e.normalize_url('https://chzzk.naver.com/clip/Ab_C-123?x=1'),'https://chzzk.naver.com/clips/Ab_C-123')
        self.assertEqual(e.normalize_url('https://vod.sooplive.co.kr/player/123/catchstory'),'https://vod.sooplive.com/player/123/catchstory')

    def test_x_post_links(self):
        from youtube_downloader import media_label

        links = {
            'https://x.com/Creator/status/123?s=20&t=share': 'https://x.com/i/status/123',
            'https://www.twitter.com/Creator/status/123#share': 'https://x.com/i/status/123',
            'https://mobile.twitter.com/i/web/status/123/video/2?s=20': 'https://x.com/i/status/123/video/2',
            'https://twitter.com/statuses/123/photo/1/': 'https://x.com/i/status/123/photo/1',
        }
        for link, expected in links.items():
            with self.subTest(link=link):
                self.assertEqual(media_label(link), 'X · 게시물 동영상')
                self.assertEqual(normalize_url(link), expected)

        for link in (
            'https://x.com/i/spaces/1234567890123',
            'https://x.com/Creator/status/123/analytics',
            'https://x.com:8443/Creator/status/123',
            'https://x.com.example.org/Creator/status/123',
        ):
            with self.subTest(link=link):
                self.assertEqual(normalize_url(link), link)

    def test_clip_command_and_plugin(self):
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        import youtube_downloader as e
        from clip_support import ensure_plugin,PLUGIN
        compile(PLUGIN,'chzzk_plugin','exec')
        with tempfile.TemporaryDirectory() as d, patch.object(e,'HOME',Path(d)), patch.object(e,'ffmpeg_dir',return_value='C:/ffmpeg/bin'),patch.object(e,'tool_path',return_value=None):
            args=e.base_command(url='https://chzzk.naver.com/clips/ABC',fragments=32,aria='aria2c')
            self.assertIn('--plugin-dirs',args)
            self.assertEqual(args[args.index('--concurrent-fragments')+1],'1')
            self.assertNotIn('aria2c',args)
            self.assertTrue((ensure_plugin(d)/'chzzk-public-clip'/'yt_dlp_plugins'/'extractor'/'downloader_chzzk.py').is_file())

    def test_youtube_profile_command(self):
        import youtube_downloader as e
        from unittest.mock import patch
        with patch.object(e,'ffmpeg_dir',return_value='C:/ffmpeg/bin'),patch.object(e,'tool_path',return_value=None):
            args=e.base_command(url='https://youtu.be/ABC',fragments=16,aria='aria2c')
            self.assertIn('--min-split-size=2M',' '.join(args))
            args=e.base_command(url='https://chzzk.naver.com/video/123',fragments=16,aria='aria2c')
            self.assertIn('--min-split-size=4M',' '.join(args))
