# YouTube Downloader 2.1.1 — Retro Modern

Windows 10/11 x64용 PySide6 (Qt) GUI. Windows 98에서 영감을 받은 Retro Modern 테마, 라이트/다크 모드, 자동 영상 정보 조회, 대기열 순서 변경과 상태 표시를 제공합니다. 다운로드 권한이 있는 콘텐츠에만 사용하세요.

## 실행
[Releases](https://github.com/ericalapiestral-hash/youtube-downloader/releases)에서 YouTubeDownloader.exe를 받아 쓰기 가능한 폴더에 저장합니다. 첫 실행 후 필수 도구 설치 버튼으로 FFmpeg 및 Deno를 설치하고 재실행하세요. yt-dlp는 공식 GitHub 릴리스에서 SHA-256 확인 후 설치됩니다. 앱은 시작 시 엔진 업데이트 및 새 앱 버전을 확인하며, 앱 교체는 사용자 동의 후 진행합니다. 앱은 코드 서명되지 않았습니다.

## 개발
Python 3.12 및 `python -m pip install -r requirements.txt` 설치 후 `python youtube_downloader.py` 실행. `python -m unittest discover -v`로 기본 테스트.

## 배포
GitHub Actions에서 Windows build and release를 실행하거나, VERSION에 맞는 태그(예: v2.1.1)를 푸시합니다. Windows EXE와 SHA256SUMS.txt가 생성됩니다.

## 제한
대기열은 순차 처리하며 용량은 추정치입니다. 다운로드 취소 시 부분 파일이 남을 수 있습니다. SHA-256 확인은 코드 서명을 대체하지 않습니다. 실제 Windows 다운로드와 업데이트는 CI 및 사용자 PC에서 확인해야 합니다.

## 자동 업데이트 복구
2.1.1부터 기존 EXE의 잠금 해제를 재시도하고 새 GUI의 시작 확인 신호를 기다립니다. 실패 시 이전 EXE 복원을 시도하고 `%LOCALAPPDATA%\YouTubeDownloader\update.log`에 기록합니다. 2.0/2.1에서 이미 업데이트 재실행에 실패했다면 Releases에서 최신 EXE를 직접 받아 기존 프로그램을 종료한 뒤 실행하세요.
