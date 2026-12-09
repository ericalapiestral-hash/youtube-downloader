"""Convert local files into formats supported by their document or media type."""

import codecs
from contextlib import contextmanager
import json
import math
import os
from pathlib import Path
import re
import subprocess
import tempfile

import media_edit
from conversion_tools import Cancelled

SOURCES = {
    'hangul': ('hwp', 'hwpx'),
    'word': ('docx', 'doc', 'odt', 'rtf', 'txt'),
    'slides': ('pptx', 'ppt', 'odp', 'ppsx', 'pps'),
    'sheets': ('xlsx', 'xls', 'ods', 'csv', 'tsv'),
    'pdf': ('pdf',),
    'video': ('mp4', 'mkv', 'mov', 'webm', 'avi', 'm4v', 'ts', 'mts', 'm2ts', 'flv', 'wmv', 'mpeg', 'mpg'),
    'audio': ('mp3', 'm4a', 'wav', 'flac', 'ogg', 'opus', 'aac', 'wma', 'aiff', 'aif'),
    'image': ('png', 'jpg', 'jpeg', 'webp', 'bmp', 'tiff', 'tif', 'gif'),
}
GROUPS = {ext: group for group, ext_list in SOURCES.items() for ext in ext_list}

VIDEO_CODECS = {
    'mp4': ('libx264', 'aac'), 'mkv': ('libx264', 'aac'), 'mov': ('libx264', 'aac'),
    'webm': ('libvpx-vp9', 'libopus'), 'avi': ('mpeg4', 'libmp3lame'),
}
AUDIO_CODECS = {
    'mp3': ('libmp3lame', '-q:a', '2'), 'm4a': ('aac', '-b:a', '192k'),
    'wav': ('pcm_s24le',), 'flac': ('flac',), 'ogg': ('libvorbis', '-q:a', '6'),
    'opus': ('libopus', '-b:a', '160k'),
}
IMAGE_CODECS = {
    'png': ('png',), 'jpg': ('mjpeg', '-q:v', '2'), 'webp': ('libwebp', '-lossless', '1'),
    'bmp': ('bmp',), 'tiff': ('tiff',),
}
PDF_IMAGES = ('png', 'jpg')
OFFICE_FILTERS = {
    'word': {'docx': 'Office Open XML Text', 'doc': 'MS Word 97', 'odt': 'writer8',
             'rtf': 'Rich Text Format', 'txt': 'Text (encoded):UTF8', 'pdf': 'writer_pdf_Export'},
    'slides': {'pptx': 'Impress MS PowerPoint 2007 XML', 'ppt': 'MS PowerPoint 97', 'odp': 'impress8',
               'pdf': 'impress_pdf_Export'},
    'sheets': {'xlsx': 'Calc MS Excel 2007 XML', 'xls': 'MS Excel 97', 'ods': 'calc8',
               'csv': 'Text - txt - csv (StarCalc):44,34,76,1,,0,false,false,true,false,false,-1,false,true',
               'tsv': 'Text - txt - csv (StarCalc):9,34,76,1,,0,false,false,true,false,false,-1,false,true',
               'pdf': 'calc_pdf_Export'},
}


def extension(path):
    return Path(path).suffix.lower().removeprefix('.')


def targets(path):
    ext = extension(path)
    group = GROUPS.get(ext)
    if group == 'hangul':
        formats = ('hwpx', 'hwp', 'pdf', 'txt', *PDF_IMAGES)
    elif group in OFFICE_FILTERS:
        formats = tuple(OFFICE_FILTERS[group]) + PDF_IMAGES
    elif group == 'pdf':
        formats = PDF_IMAGES
    elif group == 'video':
        formats = (*VIDEO_CODECS, 'gif', *AUDIO_CODECS, *PDF_IMAGES)
    elif group == 'audio':
        formats = tuple(AUDIO_CODECS)
    elif group == 'image':
        formats = (*IMAGE_CODECS, 'gif', *VIDEO_CODECS) if ext == 'gif' else (*IMAGE_CODECS, 'gif')
    else:
        return ()
    same = {'jpeg': 'jpg', 'tif': 'tiff'}.get(ext, ext)
    return tuple(target for target in formats if target != same)


def backend(path):
    group = GROUPS[extension(path)]
    if group == 'pdf':
        return None
    if group in ('video', 'audio', 'image'):
        return 'media'
    return 'office' if group in OFFICE_FILTERS else 'hangul'


@contextmanager
def conversion_process(popen, command, cancelled):
    if cancelled():
        raise Cancelled()
    with popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
               text=True, encoding='utf-8', errors='replace') as process:
        yield process
        if cancelled():
            raise Cancelled()


def run_command(popen, command, cancelled, timeout=300):
    with conversion_process(popen, command, cancelled) as process:
        try:
            output, _ = process.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            process.kill()
            process.communicate()
            raise ValueError('변환 도구의 응답 시간이 초과되었습니다.')
    if process.returncode:
        raise ValueError(output.strip()[-1500:] or f'변환 도구 종료 코드 {process.returncode}')
    return output


def input_filter(source):
    ext = extension(source)
    if ext not in ('csv', 'tsv', 'txt'):
        return []
    with source.open('rb') as stream:
        sample = stream.read(65536)
    if sample.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        writer_encoding, calc_encoding = 'UTF16', 65535
    else:
        try:
            codecs.getincrementaldecoder('utf-8-sig')().decode(sample)
            writer_encoding, calc_encoding = 'UTF8', 76
        except UnicodeDecodeError:
            writer_encoding, calc_encoding = 'MS_949', 62
    if ext == 'txt':
        return [f'--infilter=Text (encoded):{writer_encoding}']
    separator = 9 if ext == 'tsv' else 44
    return [f'--infilter=Text - txt - csv (StarCalc):{separator},34,{calc_encoding},1,,0,true,false,true,false,false,0,false']


def office_convert(source, target, folder, office, popen, cancelled):
    profile = folder / 'profile'
    (profile / 'user').mkdir(parents=True)
    # Use a private profile so conversion does not change an open Office session.
    (profile / 'user' / 'registrymodifications.xcu').write_text(
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<oor:items xmlns:oor="http://openoffice.org/2001/registry">'
        '<item oor:path="/org.openoffice.Office.Common/Security/Scripting">'
        '<prop oor:name="MacroSecurityLevel" oor:op="fuse"><value>3</value></prop>'
        '</item></oor:items>', encoding='utf-8')
    export_filter = OFFICE_FILTERS[GROUPS[extension(source)]][target]
    command = [office, f'-env:UserInstallation={profile.as_uri()}', '--headless', '--nologo',
               '--norestore', '--nodefault', *input_filter(source), '--convert-to',
               f'{target}:{export_filter}', '--outdir', str(folder), str(source)]
    output = run_command(popen, command, cancelled)
    files = sorted(folder.glob('*.' + target))
    if not files:
        raise ValueError(output.strip()[-1500:] or 'LibreOffice에서 변환 파일을 만들지 못했습니다.')
    return files


def hangul_convert(source, target, folder, rhwp, popen, cancelled):
    output = folder / source.with_suffix('.' + target).name
    if target == 'pdf':
        command = [rhwp, 'export-pdf', str(source), '-o', str(output)]
    elif target == 'txt':
        pages = folder / 'text'
        run_command(popen, [rhwp, 'export-text', str(source), '-o', str(pages)], cancelled)
        ordered = sorted(pages.glob('*.txt'), key=lambda path: page_number(path, source.stem))
        if not ordered:
            raise ValueError('한글 문서에서 텍스트를 읽지 못했습니다.')
        with output.open('w', encoding='utf-8-sig') as destination:
            for number, page in enumerate(ordered):
                if cancelled():
                    raise Cancelled()
                if number:
                    destination.write('\n\f\n')
                destination.write(page.read_text(encoding='utf-8-sig'))
        return [output]
    else:
        operation = 'export-hwpx' if target == 'hwpx' else 'convert'
        command = [rhwp, operation, str(source), str(output), '--verify-pages']
    run_command(popen, command, cancelled)
    return [output]


def page_number(path, stem):
    suffix = path.stem.removeprefix(stem).removeprefix('_')
    return int(suffix) if suffix.isdecimal() else 0


def render_pdf(pdf, stem, target, folder, cancelled, progress):
    from PySide6.QtCore import QSize
    from PySide6.QtPdf import QPdfDocument

    document = QPdfDocument()
    if document.load(str(pdf)) != QPdfDocument.Error.None_ or document.pageCount() == 0:
        raise ValueError('PDF 페이지를 열 수 없습니다. 파일 상태와 암호 설정을 확인하세요.')
    files = []
    count = document.pageCount()
    digits = len(str(count))
    for index in range(count):
        if cancelled():
            raise Cancelled()
        points = document.pagePointSize(index)
        scale = min(2, 4096 / max(1, points.width(), points.height()))
        size = QSize(max(1, round(points.width() * scale)), max(1, round(points.height() * scale)))
        image = document.render(index, size)
        output = folder / f'{stem}-{index + 1:0{digits}d}.{target}'
        if image.isNull() or not image.save(str(output), 'JPEG' if target == 'jpg' else 'PNG'):
            raise ValueError(f'{index + 1}페이지 이미지 저장에 실패했습니다.')
        files.append(output)
        progress((index + 1) / count)
    return files


def tool(ffdir, name):
    return str(Path(ffdir) / (name + '.exe' if os.name == 'nt' else name))


def media_info(ffdir, source, popen, cancelled):
    command = [tool(ffdir, 'ffprobe'), '-v', 'error', '-protocol_whitelist', 'file,pipe', '-show_entries',
               'format=duration:stream=codec_type,codec_name,width,height:stream_disposition=attached_pic',
               '-of', 'json', str(source)]
    info = json.loads(run_command(popen, command, cancelled, timeout=60))
    streams = info.get('streams', [])
    video = next((s for s in streams if s.get('codec_type') == 'video' and s.get('codec_name')
                  and not s.get('disposition', {}).get('attached_pic')), None)
    audio = [s['codec_name'] for s in streams if s.get('codec_type') == 'audio' and s.get('codec_name')]
    try:
        duration = float(info.get('format', {}).get('duration') or 0)
    except (TypeError, ValueError):
        duration = 0
    return video, audio, duration if math.isfinite(duration) and duration > 0 else 0


def ffmpeg_convert(popen, command, duration, cancelled, progress):
    last = -1
    error = ''
    with conversion_process(popen, command, cancelled) as process:
        for line in process.stdout:
            line = line.strip()
            if line.startswith('out_time_us=') and duration:
                micros = line.partition('=')[2]
                if re.fullmatch(r'-?\d+', micros):
                    value = max(0, min(99, int(int(micros) / (duration * 10000))))
                    if value > last:
                        last = value
                        progress(value / 100)
            elif line and '=' not in line:
                error = line
        result = process.wait()
    if result:
        raise ValueError(error or f'FFmpeg 종료 코드 {result}')


def encode_video(target, video, audio):
    video_encoder, audio_encoder = VIDEO_CODECS[target]
    video_codec = video['codec_name']
    # Keep compressed tracks intact when the destination supports their codecs.
    compatible = {'mp4': ('h264', 'hevc', 'av1', 'mpeg4'), 'mov': ('h264', 'hevc', 'mpeg4', 'prores'),
                  'mkv': ('h264', 'hevc', 'av1', 'vp8', 'vp9', 'mpeg4', 'mpeg2video', 'ffv1'),
                  'webm': ('vp8', 'vp9', 'av1'), 'avi': ('mpeg4', 'mjpeg')}
    audio_compatible = {'mp4': ('aac', 'mp3', 'alac', 'ac3'), 'mov': ('aac', 'mp3', 'alac', 'ac3', 'pcm_s16le', 'pcm_s24le'),
                        'mkv': ('aac', 'mp3', 'alac', 'flac', 'opus', 'vorbis', 'ac3', 'pcm_s16le', 'pcm_s24le'),
                        'webm': ('vorbis', 'opus'), 'avi': ('mp3', 'pcm_s16le')}
    args = ['-map', '0:V:0', '-map', '0:a?']
    if video_codec in compatible[target]:
        args += ['-c:v', 'copy']
    else:
        args += ['-c:v', video_encoder, '-threads:v', '2']
        if video_encoder == 'libvpx-vp9':
            args += ['-crf', '23', '-b:v', '0', '-deadline', 'good', '-cpu-used', '4', '-row-mt', '1']
        else:
            args += ['-vf', 'pad=ceil(iw/2)*2:ceil(ih/2)*2', '-pix_fmt', 'yuv420p']
            args += ['-preset', 'veryfast', '-crf', '18'] if video_encoder == 'libx264' else ['-q:v', '3']
    if audio:
        copy_audio = all(codec in audio_compatible[target] for codec in audio)
        args += ['-c:a', 'copy'] if copy_audio else ['-c:a', audio_encoder, '-b:a', '160k']
    if target == 'mp4' and video_codec == 'hevc':
        args += ['-tag:v', 'hvc1']
    return args


def media_convert(source, target, folder, ffdir, popen, cancelled, progress):
    video, audio, duration = media_info(ffdir, source, popen, cancelled)
    output = folder / source.with_suffix('.' + target).name
    base = [tool(ffdir, 'ffmpeg'), '-nostdin', '-hide_banner', '-loglevel', 'error', '-xerror', '-n',
            '-protocol_whitelist', 'file,pipe', '-filter_threads', '2', '-filter_complex_threads', '2',
            '-threads', '2', '-progress', 'pipe:1', '-nostats']
    command = base + ['-i', str(source)]
    if target in AUDIO_CODECS:
        if not audio:
            raise ValueError('원본에 음원 트랙이 없습니다.')
        command += ['-map', '0:a:0', '-c:a', *AUDIO_CODECS[target]]
    elif not video:
        raise ValueError('원본에 영상 또는 이미지가 없습니다.')
    elif target in VIDEO_CODECS:
        command += encode_video(target, video, audio)
    elif target == 'gif':
        palette = folder / 'palette.png'
        fit = "scale='min(720,iw)':'min(720,ih)':force_original_aspect_ratio=decrease"
        filters = f'fps=15,{fit}:flags=lanczos' if GROUPS[extension(source)] == 'video' else fit
        palette_command = command + ['-map', '0:V:0', '-vf', filters + ',palettegen', '-frames:v', '1', '-update', '1', str(palette)]
        ffmpeg_convert(popen, palette_command, duration, cancelled, lambda ratio: progress(ratio / 3))
        command += ['-i', str(palette), '-filter_complex', f'[0:V:0]{filters}[v];[v][1:v]paletteuse',
                    '-an', '-loop', '0']
        return_gif = lambda ratio: progress(1 / 3 + ratio * 2 / 3)
        ffmpeg_convert(popen, command + [str(output)], duration, cancelled, return_gif)
        return [output]
    else:
        command += ['-map', '0:V:0', '-frames:v', '1', '-c:v', *IMAGE_CODECS[target], '-update', '1']
    ffmpeg_convert(popen, command + [str(output)], duration, cancelled, progress)
    return [output]


def publish_outputs(files, destination, source):
    if not files or any(not path.is_file() for path in files):
        raise ValueError('변환 결과 파일을 확인할 수 없습니다.')
    outputs = []
    for path in files:
        if path.stat().st_size == 0 and extension(path) in ('csv', 'tsv', 'txt'):
            path.write_bytes(codecs.BOM_UTF8)
        for count in range(1000):
            name = path.name if not count else f'{path.stem} ({count}){path.suffix}'
            try:
                outputs.append(media_edit.publish(path, destination / name, source))
                break
            except FileExistsError:
                continue
        else:
            raise FileExistsError(f'저장할 파일 이름을 정할 수 없습니다. {path.name}')
    return outputs


def convert(source, target, destination, tools, popen, cancelled, progress):
    source = Path(source).expanduser().resolve()
    if not source.is_file() or target not in targets(source):
        raise ValueError('지원하는 입력 파일과 변환 형식을 선택하세요.')
    destination = Path(destination).expanduser().resolve() if destination else source.parent
    if cancelled():
        raise Cancelled()
    group = GROUPS[extension(source)]
    kind = backend(source)
    wants_pages = group not in ('video', 'audio', 'image') and target in PDF_IMAGES
    effective = 'pdf' if wants_pages else target
    destination.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.connector-convert-', dir=destination) as work:
        folder = Path(work)
        if kind == 'office':
            files = office_convert(source, effective, folder, tools[kind], popen, cancelled)
        elif kind == 'hangul':
            files = hangul_convert(source, effective, folder, tools[kind], popen, cancelled)
        elif kind == 'media':
            files = media_convert(source, effective, folder, tools[kind], popen, cancelled, progress)
        else:
            files = [source]
        if wants_pages:
            files = render_pdf(files[0], source.stem, target, folder, cancelled, progress)
        if cancelled():
            raise Cancelled()
        return publish_outputs(files, destination, source)
