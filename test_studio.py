import tempfile,unittest
from pathlib import Path
import studio_model as m
class StudioTests(unittest.TestCase):
    def test_project(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'a.mp4';p.touch();info={'duration':10,'video':{'codec_type':'video'},'audio':None}
            c=m.clip(p,info);project=m.Project();project.set([c]);project.split(0,4)
            self.assertEqual(m.duration(project.clips),10);self.assertEqual(len(project.clips),2)
            project.undo();self.assertEqual(len(project.clips),1);project.redo();self.assertEqual(len(project.clips),2)
            path=Path(d)/'x.connector';m.save_project(path,project.clips,'1080p',30);self.assertEqual(len(m.read_project(path)['clips']),2)
            args=m.render_command(d,project.clips,Path(d)/'out.mp4')
            graph=args[args.index('-filter_complex')+1]
            self.assertIn('concat=n=2:v=1:a=1',graph);self.assertIn('anullsrc',graph)
            with self.assertRaises(ValueError):m.render_command(d,project.clips,p)
