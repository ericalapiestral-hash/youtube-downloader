import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import media_edit as e

class MediaEditTests(unittest.TestCase):
    def test_range(self):
        self.assertEqual(e.range_check(1,3,5),(1,3))
        for a,b in ((3,1),(0,0),(0,6),(-1,2)):
            with self.assertRaises(ValueError):e.range_check(a,b,5)
    def test_commands(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'source.mp4';p.touch()
            info=e.probe_info({'format':{'duration':'10'},'streams':[{'codec_type':'video'},{'codec_type':'audio'}]})
            args=e.export_command(d,p,Path(d)/'trim.mp4',1,5,info,'mp4')
            self.assertIn('libx264',args);self.assertIn('4.000',args)
            self.assertIn('copy',e.export_command(d,p,Path(d)/'trim.mp4',1,5,info,'mp4',True))
            self.assertIn('libmp3lame',e.export_command(d,p,Path(d)/'trim.mp3',1,5,info,'mp3'))
            with self.assertRaises(ValueError):e.export_command(d,p,p,1,5,info,'mp4')
            with self.assertRaises(ValueError):e.export_command(d,p,Path(d)/'trim.mkv',1,5,info,'mkv',True)
    def test_no_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);src=root/'original.mp4';src.write_bytes(b'original');tmp=root/'temp.mp4';tmp.write_bytes(b'edited')
            with self.assertRaises(FileExistsError):e.publish(tmp,src,src)
            dest=root/'edited.mp4';self.assertEqual(e.publish(tmp,dest,src),dest.resolve())
            self.assertEqual(src.read_bytes(),b'original');self.assertEqual(dest.read_bytes(),b'edited')
    def test_cover_not_video(self):
        info=e.probe_info({'format':{'duration':'2'},'streams':[{'codec_type':'video','disposition':{'attached_pic':1}},{'codec_type':'audio'}]})
        self.assertIsNone(info['video'])
