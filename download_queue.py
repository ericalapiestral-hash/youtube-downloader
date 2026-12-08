"""Schedule independent output files and collect transfer samples off the UI thread."""
from collections import deque
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
import hashlib
import json
from pathlib import Path
import threading
import time

import media_edit
import youtube_downloader as engine


def worker_count(value):
    try:
        return min(4, max(1, int(value)))
    except (TypeError, ValueError):
        return 2


def staging_dir(job):
    url, quality, kind, directory, _ = job
    identity = json.dumps([engine.normalize_url(url), quality, kind]).encode()
    suffix = hashlib.sha256(identity).hexdigest()[:20]
    return Path(directory).expanduser().resolve() / ('.connector-transfer-' + suffix)


def publish(paths, staging):
    saved = []
    for raw in dict.fromkeys(paths):
        path = engine.safe_completed_path(raw, staging)
        if not path or path.parent != staging:
            raise ValueError('다운로드한 파일을 확인할 수 없습니다.')
        for n in range(1000):
            name = path.name if n == 0 else f'{path.stem} ({n}){path.suffix}'
            try:
                saved.append(media_edit.publish(path, staging.parent / name, path))
                break
            except FileExistsError:
                continue
        else:
            raise FileExistsError('동일한 다운로드 파일 이름이 너무 많습니다.')
    return saved


def run(todo, workers, cap, stopped, transfer):
    # Jobs sharing resumable files must take turns. Other groups stay runnable.
    groups = {}
    for row, job in todo:
        groups.setdefault(staging_dir(job), deque()).append((row, job))
    ready = deque(groups)
    slots = min(worker_count(workers), cap, len(ready))
    if not slots:
        return 0
    failures = 0
    active = {}
    free = cap
    with ThreadPoolExecutor(max_workers=slots) as pool:
        while ready or active:
            while ready and len(active) < slots and not stopped():
                share = free // min(len(ready), slots - len(active))
                budget = 1 << (share.bit_length() - 1)
                key = ready.popleft()
                row, job = groups[key].popleft()
                future = pool.submit(transfer, row, job, key, budget, slots > 1)
                active[future] = (key, budget)
                free -= budget
            if not active:
                break
            finished, _ = wait(active, return_when=FIRST_COMPLETED)
            for future in finished:
                key, budget = active.pop(future)
                free += budget
                failures += future.result() == '실패'
                if groups[key]:
                    ready.append(key)
    return failures


class Progress:
    def __init__(self, rows):
        self.lock = threading.Lock()
        self.rows = dict.fromkeys(rows, 0.0)
        self.dirty = {}
        self.total = 0.0
        self.speeds = {}
        self.peak = 0.0

    def start(self, row):
        with self.lock:
            self.dirty[row] = self.rows[row]

    def update(self, row, value):
        with self.lock:
            previous = self.rows[row]
            if value > previous:
                self.total += value - previous
                self.rows[row] = self.dirty[row] = value

    def speed(self, row, value):
        with self.lock:
            now = time.monotonic()
            self.speeds[row] = (now, value)
            self.peak = max(self.peak, self.current(now))

    def finish(self, row):
        with self.lock:
            self.speeds.pop(row, None)

    def current(self, now):
        return sum(value for ts, value in self.speeds.values() if now - ts < 3)

    def snapshot(self):
        with self.lock:
            changes, self.dirty = self.dirty, {}
            return changes, self.total / max(1, len(self.rows)), self.current(time.monotonic()), self.peak
