from concurrent.futures import Future
import queue
import threading
import unittest
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlparse

import media_preview as preview
import youtube_downloader as engine


class MediaPreviewTests(unittest.TestCase):
    def test_official_title_endpoints_use_video_id_only(self):
        video = 'Abc123_-XYZ'
        for url in (f'https://youtu.be/{video}?t=2&share=secret',
                    f'https://www.youtube.com/watch?list=test&v={video}',
                    f'https://m.youtube.com/shorts/{video}'):
            endpoint = urlparse(preview.oembed_url(url))
            self.assertEqual((endpoint.hostname, endpoint.path), ('www.youtube.com', '/oembed'))
            self.assertEqual(parse_qs(endpoint.query)['url'], ['https://www.youtube.com/watch?v=' + video])
        self.assertIn('vimeo.com/api/oembed.json?', preview.oembed_url('https://vimeo.com/123'))
        for url in ('https://youtube.com.example.org/watch?v=' + video, 'https://youtube.com/clip/test',
                    'https://youtube.com/watch?v=invalid', 'https://vimeo.com/123/private',
                    'https://vimeo.com/123?h=secret', 'https://example.org/video.mp4'):
            self.assertIsNone(preview.oembed_url(url))

    def test_compact_preview_preserves_multi_part_facts(self):
        data = {'id': 'post', 'entries': [
            {'duration': 60, 'filesize': 750000, 'formats': [{'height': 1080}, {'height': 720, 'url': 'signed'}]},
            {'duration': 62, 'filesize': 750000, 'formats': [{'height': 720}]}]}
        details = preview.display_info(data)
        self.assertEqual(details['id'], 'post')
        self.assertEqual(details['heights'], [720])
        self.assertEqual(details['duration'], '2:02')
        self.assertEqual(details['size'], engine.estimated_size(data))
        self.assertTrue(details['single_transfer'])
        self.assertFalse(details['live'])
        self.assertNotIn('signed', str(details))
        data['entries'][1]['live_status'] = 'is_upcoming'
        self.assertTrue(preview.display_info(data)['live'])

    def test_cache_expiry_bound_and_live_refresh(self):
        lookup = preview.Lookup(Mock(), threading.Lock(), Mock(), Mock())
        self.addCleanup(lookup.close)
        with patch.object(lookup.extractor, 'submit', side_effect=lambda *_: Future()) as submit, \
             patch('media_preview.time.monotonic', return_value=100) as clock:
            for index in range(20):
                url = f'https://example.org/{index}.mp4'
                self.assertIsNone(lookup.start(url))
                lookup.remember(preview.display_info({'title': str(index)}))
            self.assertEqual(len(lookup.recent), 16)
            self.assertNotIn('https://example.org/0.mp4', lookup.recent)
            self.assertEqual(lookup.start(url).details['title'], '19')
            self.assertEqual(submit.call_count, 20)
            clock.return_value = 220
            self.assertIsNone(lookup.start(url))
            lookup.remember(preview.display_info({'title':'Live','is_live':True}))
            self.assertIsNone(lookup.start(url))
            self.assertEqual(submit.call_count, 22)

    def test_optional_title_failure_preserves_full_preview(self):
        events = queue.Queue()
        lookup = preview.Lookup(lambda *event: events.put(event), threading.Lock(), Mock(), Mock())
        self.addCleanup(lookup.close)
        info = preview.display_info({'title': 'Extractor result'})
        with patch.object(preview, 'extract', return_value=info), patch.object(engine, 'engine_ready'), \
             patch.object(engine, 'request', side_effect=TimeoutError):
            lookup.start('https://youtu.be/abcdefghijk')
            for future in lookup.futures:
                future.result(timeout=5)
        kind, (token, stage, data) = events.get_nowait()
        self.assertEqual((kind, token, stage, data), ('preview', lookup.token, 'details', info))
        self.assertTrue(events.empty())

    def test_failed_outdated_extractor_retries_only_after_update(self):
        notify = Mock()
        update = Mock(return_value=True)
        lookup = preview.Lookup(notify, threading.Lock(), Mock(), update)
        self.addCleanup(lookup.close)
        info = preview.display_info({'title': 'Recovered'})
        url = 'https://example.org/test.mp4'
        token = threading.Event()
        with patch.object(engine, 'engine_ready'), \
             patch.object(preview, 'extract', side_effect=[ValueError('Unable to extract title'), info]) as extract:
            lookup.read_details(url, token)
            self.assertEqual(extract.call_count, 2)
            update.assert_called_once()
            notify.assert_called_once_with('preview', (token, 'details', info))
        update.reset_mock();notify.reset_mock()
        with patch.object(engine, 'engine_ready'), \
             patch.object(preview, 'extract', side_effect=ValueError('HTTP Error 429: Too Many Requests')) as extract:
            lookup.read_details(url, token)
            extract.assert_called_once()
            update.assert_not_called()
            self.assertEqual(notify.call_args.args[1][1], 'error')
