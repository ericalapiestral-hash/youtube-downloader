import unittest
import turbo
class TurboTests(unittest.TestCase):
    def test_protocol_routing(self):
        args=turbo.downloader_args(32,'aria2c')
        self.assertIn('dash,m3u8:native',args)
        self.assertIn('--concurrent-fragments',args)
        self.assertIn('--split=16',' '.join(args))
        self.assertIn('native',turbo.downloader_args(8))
    def test_speed(self):
        self.assertEqual(turbo.speed_bytes('[download] 10% at 2.00MiB/s'),2*1024**2)
        self.assertEqual(turbo.speed_bytes('[#abc DL:5MiB ETA:2s]'),5*1024**2)
        self.assertTrue(turbo.throttle('HTTP Error 429: Too Many Requests'))
    def test_adaptive(self):
        self.assertEqual(turbo.initial_connections('adaptive',{},'host',32,100),8)
        self.assertEqual(turbo.next_connections(16,1e6,{},True,32,1000),8)
        self.assertEqual(turbo.next_connections(8,5e6,{},False,32,1000),16)
    def test_split(self):
        info={'requested_formats':[{'format_id':'137','vcodec':'avc1','acodec':'none'},{'format_id':'140','vcodec':'none','acodec':'aac'}]}
        self.assertEqual(turbo.separate_formats(info),('137','140'))
        self.assertIsNone(turbo.separate_formats(dict(info,is_live=True)))
        self.assertIsNone(turbo.separate_formats(dict(info,entries=[{}])))

    def test_maximum_100mbps(self):
        self.assertEqual(turbo.initial_connections('maximum',{},'host',32,100),16)
        self.assertEqual(turbo.next_connections(16,9.2e6,{},False,32,100,'maximum'),32)
        self.assertEqual(turbo.next_connections(16,12e6,{},False,32,100,'maximum'),16)
        self.assertEqual(turbo.next_connections(32,9e6,{},True,32,100,'maximum'),16)
        self.assertEqual(turbo.initial_connections('maximum',{'host':{'n':8}},'host',32,100),8)
        self.assertEqual(turbo.initial_connections('maximum',{},'host',4,100),4)
    def test_meter_bounded(self):
        m=turbo.Meter()
        self.assertEqual(m.sample('main','at 10MiB/s'),10*1024**2)
        avg,peak=m.summary()
        self.assertEqual(avg,peak)
