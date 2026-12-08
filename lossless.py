"""Create a smaller playable file and verify decoded video and audio before publishing."""
from collections import deque
import json
import math
from pathlib import Path
import re
import subprocess
import tempfile

import media_edit


class Cancelled(Exception):
    pass


def tool(directory, name):
    path = Path(directory) / (name + '.exe')
    return str(path if path.is_file() else Path(directory) / name)


def inspect(ffdir, source, popen):
    cmd = [tool(ffdir, 'ffprobe'), '-v', 'error', '-protocol_whitelist', 'file,pipe',
           '-show_format', '-show_streams', '-show_chapters', '-of', 'json', str(source)]
    with popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding='utf-8', errors='replace') as process:
        try:
            stdout, stderr = process.communicate(timeout=60)
        except subprocess.TimeoutExpired:
            process.kill()
            raise ValueError('영상 분석 시간이 초과되었습니다.')
        if process.returncode:
            raise ValueError(stderr.strip() or '영상을 읽을 수 없습니다.')
    info = json.loads(stdout)
    if not media_edit.probe_info(info)['video']:
        raise ValueError('영상 트랙이 있는 파일을 선택하세요.')
    return info


def encoding(stream, deep=False):
    pix = stream.get('pix_fmt', '')
    if (deep and stream['codec_type'] == 'video'
            and stream['codec_name'] in ('h264', 'hevc', 'vp8', 'vp9', 'mpeg4', 'mpeg2video')
            and pix in ('yuv420p', 'yuv422p', 'yuv444p')
            and stream.get('color_transfer') not in ('smpte2084', 'arib-std-b67')
            and not stream.get('side_data_list') and not stream.get('closed_captions')
            and not stream.get('film_grain') and not stream.get('disposition', {}).get('attached_pic')):
        return 'libx264', '+' + pix
    if stream['codec_name'] == 'rawvideo':
        if pix in ('rgb24', 'bgr24'):
            return 'ffv1', 'bgr0'
        if (pix in ('gray', 'bgra', 'bgr0', 'rgb48le', 'rgba64le') or
                re.fullmatch(r'(?:yuva?(?:420|422|444)p|gray)(?:9le|10le|12le|16le)?', pix)):
            return 'ffv1', '+' + pix
    if stream['codec_name'] in ('pcm_s16le', 'pcm_s16be', 'pcm_s24le', 'pcm_s24be'):
        return 'flac', None
    return 'copy', None


def output_suffix(source, streams):
    if any(encoding(stream)[0] != 'copy' for stream in streams):
        return '.mkv'
    suffix = source.suffix.lower()
    if suffix == '.m4v':
        return '.mp4'
    return suffix if suffix in ('.mp4', '.mov', '.webm') else '.mkv'


def input_args(ffdir, source):
    return [tool(ffdir, 'ffmpeg'), '-hide_banner', '-nostdin', '-v', 'error', '-xerror',
            '-protocol_whitelist', 'file,pipe', '-threads', '2', '-noautorotate', '-i', str(source)]


def matroska_track_end(stream, origin):
    value = stream.get('tags', {}).get('DURATION', '')
    match = re.fullmatch(r'(\d+):([0-5]\d):([0-5]\d(?:\.\d+)?)', value)
    if match:
        hours, minutes, seconds = match.groups()
        return int(hours) * 3600 + int(minutes) * 60 + float(seconds) - origin
    return 0


def encode_command(ffdir, source, output, info, *, deep=False, limit=None, sample=None):
    args = input_args(ffdir, source)
    args += ['-n', '-copyts', '-start_at_zero', '-map', '0', '-map_metadata', '0',
             '-map_chapters', '0', '-c', 'copy', '-avoid_negative_ts', 'disabled']
    for index, stream in enumerate(info['streams']):
        codec, pix = encoding(stream, deep)
        if (not sample and source.suffix.lower() == '.mkv' and output.suffix == '.mkv'
                and codec == 'copy' and stream['codec_type'] == 'audio'):
            # Matroska can record a short final packet only in its track duration.
            # FFmpeg otherwise assigns another full codec frame on the next remux.
            end = matroska_track_end(stream, float(info['format'].get('start_time', 0)))
            if end > 0:
                duration_expr = f"'min(DURATION,max(0,round({end:.9f}/TB)-PTS))'"
                args += [f'-bsf:{index}', 'setts=pts=PTS:dts=DTS:duration=' + duration_expr]
        if codec != 'copy':
            args += [f'-c:{index}', codec, f'-threads:{index}', '2']
        if codec == 'libx264':
            args += [f'-qp:{index}', '0', f'-preset:{index}', 'medium',
                     f'-enc_time_base:{index}', stream['time_base']]
        if pix:
            args += [f'-pix_fmt:{index}', pix, f'-fps_mode:{index}', 'passthrough']
        flags = [key for key, enabled in stream.get('disposition', {}).items() if enabled]
        args += [f'-disposition:{index}', '+'.join(flags) or '0']
    if sample:
        args.remove('-copyts')
        args.remove('-start_at_zero')
        position = args.index('-i')
        args[position:position] = ['-ss', str(sample[0])]
        args += ['-t', str(sample[1])]
    if limit:
        args += ['-fs', str(limit)]
    return args + ['-progress', 'pipe:1', '-nostats', str(output)]


def video_streams(info):
    return [s for s in info['streams'] if s['codec_type'] == 'video' and not s.get('disposition', {}).get('attached_pic')]


def hash_command(ffdir, path, original):
    args = input_args(ffdir, path)
    # Use the original pixel layout for both reads. Doubles represent every
    # sample from integer PCM up to 32 bits and from float PCM exactly.
    args += ['-map', '0:V', '-map', '0:a?', '-c:v', 'rawvideo', '-threads:v', '1',
             '-fps_mode:v', 'passthrough', '-c:a', 'pcm_f64le']
    for index, stream in enumerate(video_streams(original)):
        args += [f'-pix_fmt:v:{index}', stream['pix_fmt']]
    return args + ['-progress', 'pipe:1', '-nostats', '-f', 'streamhash', '-hash', 'sha256', 'pipe:1']


def stream_hash(line):
    # FFmpeg 7 writes "index,type,SHA256=hash". Newer versions use
    # "index, byte count, hash" and can append decoded stream side data.
    match = re.fullmatch(r'(\d+),\s*(?:[va],SHA256=|\d+,\s*)([0-9a-f]{64})(?:, S=\d+.*)?', line, re.I)
    if match:
        return int(match[1]), match[2].lower()
    return None


def run(cmd, popen, cancelled, progress, duration):
    if cancelled():
        raise Cancelled()
    hashes = []
    errors = deque(maxlen=4)
    with popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding='utf-8', errors='replace') as process:
        for line in process.stdout:
            line = line.strip()
            if cancelled():
                process.kill()
                raise Cancelled()
            if line.startswith('out_time_us='):
                value = line.partition('=')[2]
                if value.lstrip('-').isdigit():
                    progress(max(0, min(1, int(value) / (duration * 1e6))))
            elif (entry := stream_hash(line)) is not None:
                hashes.append(entry)
            elif line and '=' not in line:
                errors.append(line)
        code = process.wait()
    if cancelled():
        raise Cancelled()
    if code:
        raise ValueError('FFmpeg 처리 실패 · ' + (' '.join(errors) or str(code)))
    return hashes


def same_time(left, right):
    return math.isclose(float(left), float(right), rel_tol=0, abs_tol=.00100001)


def verify_tracks(original, result, deep=False):
    before, after = original['streams'], result['streams']
    if not same_time(original['format']['duration'], result['format']['duration']):
        raise ValueError('재생 길이가 달라 결과를 저장하지 않았습니다.')
    if len(before) != len(after):
        raise ValueError('트랙 수가 달라 결과를 저장하지 않았습니다.')
    for old, new in zip(before, after):
        codec, pix = encoding(old, deep)
        expected = {'copy': old['codec_name'], 'libx264': 'h264'}.get(codec, codec)
        keys = ('codec_type', 'width', 'height', 'sample_rate', 'channels', 'color_range',
                'color_space', 'color_transfer', 'color_primaries', 'chroma_location', 'field_order')
        changed = any(old.get(key) not in (None, 'unknown', 'unspecified') and
                      old[key] != new.get(key) for key in keys)
        if old.get('pix_fmt') and new.get('pix_fmt') != (pix or old['pix_fmt']).lstrip('+'):
            changed = True
        for key in ('channel_layout', 'sample_aspect_ratio'):
            if old.get(key) not in (None, 'unknown', 'N/A', '0:1') and old[key] != new.get(key):
                changed = True
        for key in ('title', 'language'):
            value = old.get('tags', {}).get(key)
            if value not in (None, 'und') and new.get('tags', {}).get(key) != value:
                changed = True
        if old.get('side_data_list', []) != new.get('side_data_list', []):
            changed = True
        if old.get('disposition', {}) != new.get('disposition', {}):
            changed = True
        if new['codec_name'] != expected or changed:
            raise ValueError('영상·음원 또는 트랙 속성이 달라 결과를 저장하지 않았습니다.')
        if 'start_time' in old and 'start_time' in new:
            old_offset = float(old['start_time']) - float(original['format'].get('start_time', 0))
            new_offset = float(new['start_time']) - float(result['format'].get('start_time', 0))
            if not same_time(old_offset, new_offset):
                raise ValueError('트랙의 시작 위치가 달라 결과를 저장하지 않았습니다.')
        if 'duration' in old and 'duration' in new and not same_time(old['duration'], new['duration']):
            raise ValueError('트랙의 길이가 달라 결과를 저장하지 않았습니다.')
    chapters, new_chapters = original.get('chapters', []), result.get('chapters', [])
    if len(chapters) != len(new_chapters) or any(
        not same_time(a['start_time'], b['start_time']) or not same_time(a['end_time'], b['end_time'])
        or a.get('tags', {}).get('title') != b.get('tags', {}).get('title') for a, b in zip(chapters, new_chapters)
    ):
        raise ValueError('챕터가 달라 결과를 저장하지 않았습니다.')


def smaller_reencode(ffdir, source, output, info, budget, duration, popen, cancelled, progress):
    if duration > 12:
        sample = output.with_stem('sample')
        seconds = 2
        sample_budget = max(1, int(budget * seconds / duration))
        cmd = encode_command(ffdir, source, sample, info, deep=True, limit=sample_budget,
                             sample=(duration / 3, seconds))
        run(cmd, popen, cancelled, lambda fraction: progress(20 + 5 * fraction), seconds)
        if sample.stat().st_size >= sample_budget * .95:
            return False
    cmd = encode_command(ffdir, source, output, info, deep=True, limit=budget)
    run(cmd, popen, cancelled, lambda fraction: progress(25 + 25 * fraction), duration)
    return output.stat().st_size < budget


def compress(ffdir, filename, popen, cancelled, progress):
    if cancelled():
        raise Cancelled()
    source = media_edit.source_path(filename)
    stat = source.stat()
    original = inspect(ffdir, source, popen)
    duration = float(original['format']['duration'])
    suffix = output_suffix(source, original['streams'])
    with tempfile.TemporaryDirectory(prefix='.connector-compress-', dir=source.parent) as directory:
        directory = Path(directory)
        quick = directory / ('repack' + suffix)
        streams = original['streams']
        run(encode_command(ffdir, source, quick, original), popen, cancelled,
            lambda fraction: progress(20 * fraction), duration)
        candidates = []
        budget = stat.st_size
        if quick.stat().st_size < budget:
            budget = quick.stat().st_size
            candidates.append((budget, quick, False))
        if any(encoding(stream, True)[0] == 'libx264' for stream in streams):
            # Probe a short section before spending CPU on a long encode.
            extension = '.mkv' if suffix == '.webm' else suffix
            deep = directory / ('reencode' + extension)
            try:
                if smaller_reencode(ffdir, source, deep, original, budget, duration, popen, cancelled, progress):
                    candidates.insert(0, (deep.stat().st_size, deep, True))
            except ValueError:
                if not candidates:
                    raise
        if not candidates:
            return None, 0
        # Validate the smallest first. A stream-copy result can still be used
        # when a different container or encoder cannot reproduce source timing.
        count = len(video_streams(original)) + sum(s['codec_type'] == 'audio' for s in streams)
        reference = None
        for size, candidate, deep_encode in candidates:
            try:
                verify_tracks(original, inspect(ffdir, candidate, popen), deep_encode)
                if reference is None:
                    reference = run(hash_command(ffdir, source, original), popen, cancelled,
                                    lambda fraction: progress(50 + 24 * fraction), duration)
                actual = run(hash_command(ffdir, candidate, original), popen, cancelled,
                             lambda fraction: progress(75 + 24 * fraction), duration)
                if ([index for index, _ in reference] != list(range(count))
                        or [index for index, _ in actual] != list(range(count))):
                    raise ValueError('FFmpeg 출력에서 모든 트랙의 SHA-256을 확인할 수 없습니다.')
                if actual != reference:
                    raise ValueError('디코딩한 영상·음원의 SHA-256이 달라 결과를 저장하지 않았습니다.')
                break
            except ValueError:
                if candidate == candidates[-1][1]:
                    raise
        if cancelled():
            raise Cancelled()
        current = source.stat()
        if (stat.st_size, stat.st_mtime_ns) != (current.st_size, current.st_mtime_ns):
            raise ValueError('처리 중 원본이 변경되었습니다.')
        for n in range(1000):
            number = f' ({n})' if n else ''
            dest = source.with_name(f'{source.stem}.lossless{number}{candidate.suffix}')
            try:
                return media_edit.publish(candidate, dest, source), stat.st_size - size
            except FileExistsError:
                continue
        raise FileExistsError('동일한 압축 파일 이름이 너무 많습니다.')
