"""Cancellable URL previews and a bounded session cache of display data."""
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
import json
import re
import subprocess
import os
import threading
import time
from urllib.parse import parse_qs, urlencode, urlparse

import turbo
import youtube_downloader as engine


def oembed_url(url):
    parsed = urlparse(url)
    host = parsed.hostname
    if parsed.port not in (None, 80, 443):
        return None
    if host in ('youtu.be', 'www.youtu.be'):
        video = parsed.path.strip('/')
    elif host in ('youtube.com', 'www.youtube.com', 'm.youtube.com', 'music.youtube.com'):
        parts = parsed.path.strip('/').split('/')
        if parts == ['watch']:
            video = parse_qs(parsed.query).get('v', [''])[0]
        elif len(parts) == 2 and parts[0] in ('shorts', 'live', 'embed'):
            video = parts[1]
        else:
            return None
    elif host in ('vimeo.com', 'www.vimeo.com') and re.fullmatch(r'/[0-9]+/?', parsed.path) and not parsed.query:
        return 'https://vimeo.com/api/oembed.json?' + urlencode({'url': 'https://vimeo.com' + parsed.path})
    else:
        return None
    if re.fullmatch(r'[A-Za-z0-9_-]{11}', video):
        return 'https://www.youtube.com/oembed?' + urlencode({'url': 'https://www.youtube.com/watch?v=' + video, 'format': 'json'})
    return None


def is_live(info):
    if info.get('is_live') or info.get('live_status') in ('is_live', 'is_upcoming', 'post_live'):
        return True
    return any(is_live(entry) for entry in info.get('entries') or [] if isinstance(entry, dict))


def display_info(info):
    # Long VODs can contain thousands of fragment URLs. Keep just the UI fields.
    return dict(id=info.get('id'), title=info.get('title'), thumbnail=info.get('thumbnail'),
                heights=engine.available_heights(info), duration=engine.duration_label(info),
                size=engine.estimated_size(info), single_transfer=turbo.skip_split_probe(info),
                live=is_live(info))


def extract(url, stopped, kill):
    cmd = engine.base_command(url=url, metadata=True) + ['--skip-download', '--dump-single-json', '--', url]
    if stopped.is_set():
        return None
    with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=engine.FLAGS,
                          start_new_session=os.name != 'nt') as process:
        deadline = time.monotonic() + 90
        while not stopped.is_set():
            try:
                stdout, stderr = process.communicate(timeout=.15)
                if process.returncode:
                    raise ValueError(stderr.decode('utf-8', 'replace').strip() or '영상 정보 조회 실패')
                return display_info(json.loads(stdout))
            except subprocess.TimeoutExpired:
                if time.monotonic() >= deadline:
                    break
        kill(process)
        process.communicate()
        if not stopped.is_set():
            raise TimeoutError('영상 정보 조회 시간이 초과되었습니다.')


@dataclass
class CachedPreview:
    details: dict
    expires: float
    image: bytes = b''


class Lookup:
    def __init__(self, emit, engine_lock, kill, try_update):
        self.emit = emit
        self.engine_lock = engine_lock
        self.kill = kill
        self.try_update = try_update
        self.extractor = ThreadPoolExecutor(max_workers=1, thread_name_prefix='preview')
        self.network = ThreadPoolExecutor(max_workers=2, thread_name_prefix='preview-image-title')
        self.recent = OrderedDict()
        self.futures = []
        self.token = None
        self.url = None
        self.key = None
        self.failed = False

    def cancel(self):
        if self.token is not None:
            self.token.set()
        for future in self.futures:
            future.cancel()
        self.futures.clear()
        self.url = self.key = self.token = None

    def close(self):
        self.cancel()
        self.extractor.shutdown(wait=False, cancel_futures=True)
        self.network.shutdown(wait=False, cancel_futures=True)

    def start(self, url):
        self.cancel()
        token = self.token = threading.Event()
        self.url = url
        self.key = engine.normalize_url(url)
        self.failed = False
        entry = self.recent.pop(self.key, None)
        if entry and time.monotonic() < entry.expires:
            self.recent[self.key] = entry
            return entry
        self.futures.append(self.extractor.submit(self.read_details, self.key, token))
        endpoint = oembed_url(self.key)
        if endpoint:
            self.futures.append(self.network.submit(self.read_optional, 'title', endpoint, token))
        return None

    def read_details(self, url, token):
        try:
            # A foreground download may also need to install or update this EXE.
            with self.engine_lock:
                if token.is_set():
                    return
                engine.engine_ready()
                if token.is_set():
                    return
                try:
                    details = extract(url, token, self.kill)
                except ValueError as exc:
                    message = str(exc).lower()
                    outdated = any(hint in message for hint in ('unable to extract', 'please report this issue',
                                                                'update yt-dlp', 'latest version'))
                    if token.is_set() or not outdated or turbo.throttle(message) or not self.try_update():
                        raise
                    details = extract(url, token, self.kill) if not token.is_set() else None
            if details is not None and not token.is_set():
                self.emit('preview', (token, 'details', details))
        except Exception as exc:
            if not token.is_set():
                self.emit('preview', (token, 'error', str(exc)))

    def remember(self, details):
        entry = CachedPreview(details, time.monotonic() + 120)
        if not details['live']:
            self.recent[self.key] = entry
            if len(self.recent) > 16:
                self.recent.popitem(last=False)
        return entry

    def fetch_image(self, url):
        if isinstance(url, str) and url.startswith('https://'):
            self.futures.append(self.network.submit(self.read_optional, 'image', url, self.token))

    def read_optional(self, kind, url, token):
        limit = 64 * 1024 if kind == 'title' else 4 * 1024 * 1024
        if token.is_set():
            return
        try:
            with engine.request(url, timeout=4 if kind == 'title' else 8) as response:
                data = response.read(limit + 1)
            if not data or len(data) > limit:
                return
            if kind == 'title':
                data = json.loads(data).get('title')
                if not isinstance(data, str) or not data.strip():
                    return
            if not token.is_set():
                self.emit('preview', (token, kind, data))
        except (OSError, ValueError, AttributeError):
            pass
