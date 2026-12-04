"""Download published cover images without fetching video data."""
import shutil
from pathlib import Path

IMAGE_EXTENSIONS=('.jpg','.jpeg','.png','.webp','.gif','.avif','.bmp')
KIND='썸네일'

def command(engine,url,directory):
    return engine.base_command(url=url,metadata=True)+[
        '--skip-download','--write-thumbnail','--no-write-playlist-metafiles',
        '--no-simulate','--windows-filenames','-P',str(directory),
        '-o','thumbnail:%(title).140B [%(extractor_key)s-%(id)s].%(ext)s',
        '--',engine.normalize_url(url)]

def publish(source,destination):
    """Preserve original image format; don't overwrite existing files."""
    destination=Path(destination).resolve()
    source=Path(source)
    out=[]
    for p in sorted(source.iterdir()):
        if not p.is_file() or p.is_symlink() or p.suffix.lower() not in IMAGE_EXTENSIONS:continue
        if not 0<p.stat().st_size<=50*1024*1024:continue
        for n in range(1000):
            dest=destination/(p.name if n==0 else f'{p.stem} ({n}){p.suffix}')
            try:
                with dest.open('xb') as f:
                    try:
                        with p.open('rb') as src:shutil.copyfileobj(src,f)
                    except BaseException:
                        f.close();dest.unlink(missing_ok=True);raise
                out.append(dest);break
            except FileExistsError:continue
        else:raise OSError('썸네일 이름 충돌')
    if not out:raise RuntimeError('저장 가능한 공개 썸네일을 찾지 못했습니다.')
    return out
