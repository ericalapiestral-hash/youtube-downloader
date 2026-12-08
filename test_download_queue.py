import tempfile
import threading
import unittest
from pathlib import Path

import download_queue as queue


class DownloadQueueTests(unittest.TestCase):
    def test_same_media_waits_without_blocking_independent_files(self):
        with tempfile.TemporaryDirectory() as folder:
            links = ('https://x.com/name/status/123', 'https://twitter.com/name/status/123?s=1',
                     'https://example.org/other.mp4')
            todo = [(i, (url, '720p', 'MP4', folder, False)) for i, url in enumerate(links)]
            lock = threading.Lock()
            barrier = threading.Barrier(2, timeout=10)
            active = {}
            seen = []

            def transfer(i, job, staging, budget, shared):
                with lock:
                    self.assertNotIn(staging, active)
                    active[staging] = budget
                    self.assertLessEqual(sum(active.values()), 8)
                    seen.append((i, budget))
                if i in (0, 2):
                    barrier.wait()
                with lock:
                    del active[staging]
                self.assertTrue(shared)

            self.assertEqual(queue.run(todo, 2, 8, lambda: False, transfer), 0)
            self.assertEqual(sorted(seen[:2]), [(0, 4), (2, 4)])
            self.assertEqual(seen[-1][0], 1)

    def test_stop_leaves_waiting_jobs_in_queue(self):
        with tempfile.TemporaryDirectory() as folder:
            todo = [(i, (f'https://example.org/{i}', '720p', 'MP4', folder, False)) for i in range(8)]
            stop = threading.Event()
            barrier = threading.Barrier(2, timeout=10)
            seen = []

            def transfer(i, *_):
                seen.append(i)
                barrier.wait()
                if i == 0:
                    stop.set()
                    return '실패'
                self.assertTrue(stop.wait(5))

            self.assertEqual(queue.run(todo, 2, 4, stop.is_set, transfer), 1)
            self.assertEqual(sorted(seen), [0, 1])

    def test_progress_is_bounded_and_rates_combined(self):
        progress = queue.Progress([3, 4])
        progress.start(4)
        for i in range(10000):
            progress.update(3, i / 100)
        progress.update(3, 100)
        progress.update(3, 20)
        progress.speed(3, 120)
        progress.speed(4, 80)
        updates, percent, speed, peak = progress.snapshot()
        self.assertEqual(updates, {3: 100, 4: 0})
        self.assertEqual((percent, speed, peak), (50, 200, 200))
        progress.finish(3)
        self.assertEqual(progress.snapshot(), ({}, 50, 80, 200))

    def test_publish_preserves_colliding_names_and_all_attachments(self):
        with tempfile.TemporaryDirectory() as folder:
            dest = Path(folder).resolve()
            staging = dest / '.connector-transfer-test'
            staging.mkdir()
            existing = dest / 'first.mp4'
            existing.write_bytes(b'existing')
            files = [staging / 'first.mp4', staging / 'second.mp4']
            for path in files:
                path.write_bytes(b'new')
            saved = queue.publish(files + [files[0]], staging)
            self.assertEqual([path.name for path in saved], ['first (1).mp4', 'second.mp4'])
            self.assertEqual(existing.read_bytes(), b'existing')
            self.assertEqual([p.read_bytes() for p in saved], [b'new', b'new'])
            self.assertRaises(ValueError, queue.publish, [existing], staging)
