import unittest,tempfile
from pathlib import Path
import subtitle_model as s
class SubtitleTests(unittest.TestCase):
    def test_unicode_roundtrip(self):
        rows=[s.cue(1000,2500,'日本語\n한글 English')]
        with tempfile.TemporaryDirectory() as d:
            for ext in ('srt','vtt','ass'):
                p=Path(d)/('test.'+ext);p.write_text(s.serialize(rows,ext,{'font':'Yu Gothic'}),encoding='utf-8')
                self.assertEqual(s.read(p),rows)
    def test_style_and_commands(self):
        rows=[s.cue(0,1000,'字幕')]
        self.assertIn('Yu Gothic,54',s.serialize(rows,'ass',{'font':'Yu Gothic','size':54}))
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'a.mp4';p.touch()
            self.assertIn('ass=captions.ass',s.export_command(d,p,Path(d)/'out.mp4','burn'))
            self.assertIn('copy',s.export_command(d,p,Path(d)/'out.mkv','soft'))
            with self.assertRaises(ValueError):s.export_command(d,p,p,'burn')
    def test_invalid_time(self):
        with self.assertRaises(ValueError):s.parse_time('00:00:65')
        with self.assertRaises(ValueError):s.cue(100,99,'bad')
