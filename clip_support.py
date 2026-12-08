"""Bundled public CHZZK clip extractor. No credentials or DRM bypass."""
import os
from tempfile import NamedTemporaryFile
from pathlib import Path

# Public playback endpoint structure referenced from the Unlicense CHZZK
# extractor gist by vallisneria, revision viewed 2026-12-04.
# https://gist.github.com/vallisneria/8b42f023aee7a9f2d8e97daf74ad0d4e
PLUGIN = r'''
import re
from yt_dlp.extractor.common import InfoExtractor
from yt_dlp.utils import ExtractorError, int_or_none, url_or_none

class DownloaderChzzkClipIE(InfoExtractor):
    IE_NAME = 'downloader:chzzk:clip'
    _VALID_URL = r'https?://chzzk\.naver\.com/clips/(?P<id>[\w-]+)(?:[/?#]|$)'

    def _real_extract(self, url):
        cid = self._match_id(url)
        base = 'https://api.chzzk.naver.com/service/v1/'
        response = self._download_json(base + 'play-info/clip/' + cid, cid)
        play = response.get('content')
        if not isinstance(play, dict):
            raise ExtractorError('Public clip unavailable', expected=True)
        if play.get('adult') or play.get('isPrivate') or play.get('subscriberOnly') or play.get('isDrm'):
            raise ExtractorError('Restricted clip is not supported', expected=True)
        vid, key = play.get('videoId'), play.get('inKey')
        if play.get('vodStatus') != 'ABR_HLS' or not isinstance(vid, str) or not re.fullmatch(r'[A-Za-z0-9_-]+', vid) or not isinstance(key, str) or not key:
            raise ExtractorError('Public clip playback format unavailable', expected=True)
        headers = {'Referer': 'https://chzzk.naver.com/'}
        formats, subtitles = self._extract_mpd_formats_and_subtitles(
            'https://apis.naver.com/neonplayer/vodplay/v1/playback/' + vid,
            cid, headers=headers, query={'key':key,'env':'real','lc':'en_US','cpl':'en_US'})
        formats = [f for f in formats if not f.get('has_drm')]
        if not formats:
            raise ExtractorError('No unprotected clip format', expected=True)
        detail = (self._download_json(base + 'clips/' + cid + '/detail', cid, fatal=False) or {}).get('content') or {}
        owner = play.get('ownerChannel') or {}
        return {'id':cid,'title':detail.get('clipTitle') or play.get('contentTitle') or cid,
                'formats':formats,'subtitles':subtitles,'http_headers':headers,
                'duration':int_or_none(detail.get('duration')),
                'thumbnail':url_or_none(detail.get('thumbnailImageUrl')),
                'uploader':owner.get('channelName'),'channel_id':owner.get('channelId')}
'''

def ensure_plugin(home):
    # yt-dlp --plugin-dirs expects a root containing plugin package directories.
    root=Path(home)/'downloader-plugins'
    dest=root/'chzzk-public-clip'/'yt_dlp_plugins'/'extractor'/'downloader_chzzk.py'
    dest.parent.mkdir(parents=True,exist_ok=True)
    if not dest.exists() or dest.read_text(encoding='utf-8')!=PLUGIN:
        with NamedTemporaryFile(dir=dest.parent, suffix='.tmp', delete=False) as tmp:
            temp_path=Path(tmp.name)
        try:
            temp_path.write_text(PLUGIN,encoding='utf-8')
            os.replace(temp_path,dest)
        finally:
            temp_path.unlink(missing_ok=True)
    return root
