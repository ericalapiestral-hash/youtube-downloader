import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import youtube_downloader as engine
import thumbnail_support as t

class ThumbnailTests(unittest.TestCase):
    def test_command(self):
        with patch.object(engine,'tool_path',return_value=None),patch.object(engine,'ffmpeg_dir',return_value=None):
            args=t.command(engine,'https://youtu.be/ABC','C:/temp')
            self.assertIn('--skip-download',args)
            self.assertIn('--write-thumbnail',args)
            self.assertNotIn('--concurrent-fragments',args)
    def test_publish(self):
        with tempfile.TemporaryDirectory() as d:
            src=Path(d)/'src';src.mkdir()
            dest=Path(d)/'dest';dest.mkdir()
            (src/'cover.webp').write_bytes(b'image')
            (src/'bad.exe').write_bytes(b'not an image')
            (dest/'cover.webp').write_bytes(b'old')
            paths=t.publish(src,dest)
            self.assertEqual(paths[0].name,'cover (1).webp')
            self.assertEqual((dest/'cover.webp').read_bytes(),b'old')
            self.assertFalse((dest/'bad.exe').exists())
            self.assertEqual(engine.safe_completed_path(str(paths[0]),dest),paths[0])
    def test_connector_update(self):
        import update_service
        self.assertEqual(engine.release_asset_name({'assets':[{'name':'Downloader.exe'},{'name':'Connector.exe'}]}),'Connector.exe')
        info=update_service.from_manifest(dict(schema=1,version='v3.7.0',name='Connector.exe',size=100,sha256='a'*64))
        self.assertEqual(info['name'],'Connector.exe')
