"""Discover and install the optional desktop conversion tools."""

import hashlib
import os
from pathlib import Path
import platform
import shutil
import subprocess
import tempfile
import zipfile

import youtube_downloader as engine

TOOL_NAMES = {'media': 'FFmpeg', 'office': 'LibreOffice', 'hangul': 'rhwp (한글 문서)'}
WINGET_PACKAGES = {'media': 'Gyan.FFmpeg', 'office': 'TheDocumentFoundation.LibreOffice'}
RHWP_VERSION = '0.9.2'
RHWP_ASSET = f'rhwp-v{RHWP_VERSION}-windows-x86_64.zip'
RHWP_SIZE = 30_918_418
RHWP_SHA256 = 'd0b2a4676e4380d54926373019d74f29e809a72646f6aca2d29829765569779f'


class Cancelled(Exception):
    pass


def office_path():
    if os.name == 'nt':
        for key in ('ProgramFiles', 'ProgramW6432', 'ProgramFiles(x86)', 'LOCALAPPDATA'):
            base = os.getenv(key)
            if base:
                root = Path(base) / 'Programs' if key == 'LOCALAPPDATA' else Path(base)
                for name in ('soffice.com', 'soffice.exe'):
                    candidate = root / 'LibreOffice' / 'program' / name
                    if candidate.is_file():
                        return str(candidate)
    return shutil.which('soffice.com') or shutil.which('soffice') or shutil.which('libreoffice')


def rhwp_folder():
    return engine.HOME / 'converters' / f'rhwp-{RHWP_VERSION}'


def tool_paths():
    bundled = rhwp_folder() / 'rhwp.exe'
    return {
        'media': engine.ffmpeg_dir(),
        'office': office_path(),
        'hangul': str(bundled) if bundled.is_file() else shutil.which('rhwp'),
    }


def can_install(kind):
    if os.name != 'nt':
        return False
    if kind == 'hangul':
        return platform.machine().lower() in ('amd64', 'x86_64', 'arm64')
    return shutil.which('winget') is not None


def install_rhwp(cancelled):
    folder = rhwp_folder()
    folder.parent.mkdir(parents=True, exist_ok=True)
    url = f'https://github.com/edwardkim/rhwp/releases/download/v{RHWP_VERSION}/{RHWP_ASSET}'
    with tempfile.TemporaryDirectory(prefix='.rhwp-install-', dir=folder.parent) as work:
        archive = Path(work) / RHWP_ASSET
        digest = hashlib.sha256()
        size = 0
        with engine.request(url, timeout=30) as response, archive.open('wb') as file:
            while chunk := response.read(256 * 1024):
                if cancelled():
                    raise Cancelled()
                size += len(chunk)
                if size > RHWP_SIZE:
                    raise ValueError('rhwp 패키지 크기가 배포 정보와 다릅니다.')
                digest.update(chunk)
                file.write(chunk)
        if size != RHWP_SIZE or digest.hexdigest() != RHWP_SHA256:
            raise ValueError('rhwp 패키지 SHA-256 검증에 실패했습니다.')
        with zipfile.ZipFile(archive) as package:
            # The complete upstream archive, including its notices, is pinned above.
            package.extractall(work)
        if cancelled():
            raise Cancelled()
        extracted = Path(work) / 'rhwp'
        if not (extracted / 'rhwp.exe').is_file():
            raise ValueError('rhwp 패키지에서 실행 파일을 찾지 못했습니다.')
        try:
            extracted.rename(folder)
        except OSError:
            if not (folder / 'rhwp.exe').is_file():
                raise
    return str(folder / 'rhwp.exe')


def install(kind, popen, cancelled, log):
    if cancelled():
        raise Cancelled()
    if not can_install(kind):
        raise ValueError(f'{TOOL_NAMES[kind]} 실행 파일을 설치하고 PATH에 등록하세요.')
    if kind == 'hangul':
        return install_rhwp(cancelled)
    command = ['winget', 'install', '--exact', '--id', WINGET_PACKAGES[kind], '--source', 'winget',
               '--accept-source-agreements', '--accept-package-agreements', '--disable-interactivity']
    with popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
               text=True, encoding='utf-8', errors='replace') as process:
        try:
            stdout, _ = process.communicate(timeout=900)
        except subprocess.TimeoutExpired:
            process.kill()
            process.communicate()
            raise ValueError(f'{TOOL_NAMES[kind]} 설치 시간이 초과되었습니다.')
    if cancelled():
        raise Cancelled()
    if stdout:
        log(stdout.strip())
    found = tool_paths()[kind]
    if not found:
        raise ValueError(f'{TOOL_NAMES[kind]} 설치 후 실행 파일을 찾지 못했습니다. WinGet 종료 코드 {process.returncode}')
    return found
