# Connector
Formerly Downloader. 기존 설정과 업데이트 호환성을 유지합니다.

# Downloader 3.1 — Retro Modern

Windows 10/11 x64용 다중 플랫폼 영상 다운로드 GUI. YouTube, 치지직, SOOP, Twitch, Kick, TikTok, Instagram, X, Vimeo, 네이버 TV 등 yt-dlp가 처리하는 공개 영상 주소를 지원합니다. 다운로드 권한이 있는 콘텐츠에만 사용하세요.

## 실행
[Releases](https://github.com/ericalapiestral-hash/youtube-downloader/releases)에서 **Downloader.exe**를 받아 쓰기 가능한 폴더에 저장합니다. 첫 실행 후 필수 도구 설치 버튼으로 FFmpeg와 Deno를 설치하고 재실행하세요. 기존 설정 및 엔진을 유지하기 위해 내부 데이터 경로는 `%LOCALAPPDATA%\YouTubeDownloader` 그대로 사용합니다.

## 주소 예시
- YouTube: `https://www.youtube.com/watch?v=VIDEO_ID`
- 치지직: `https://chzzk.naver.com/video/123456`
- SOOP: `https://vod.sooplive.com/player/123456` (구 .co.kr / afreecatv VOD 주소 자동 변환)
- Twitch: `https://www.twitch.tv/videos/123456`
- Kick: `https://kick.com/CHANNEL/videos/VIDEO_ID`
- X(트위터): `https://x.com/USER/status/POST_ID` 또는 기존 `twitter.com` 게시물 주소
- 기타 HTTP(S) 영상 주소: yt-dlp가 추출을 시도합니다.

플랫폼 자동 표시, MP4 및 MP3/M4A/WAV, 화질 선택, 썸네일, 예상 용량, 대기열, HLS 재시도 및 분할 VOD 결합을 제공합니다. 일부 분할 영상은 코덱 또는 해상도 차이로 합치기 실패할 수 있습니다. 화질 정보가 없는 원본 영상은 선택한 해상도를 확인할 수 없을 수 있습니다. 실시간 방송 녹화는 별도로 보장하지 않습니다.

## 업데이트
자동 업데이트 및 복구는 유지합니다. 이전 버전 호환을 위해 릴리스에 동일 바이너리의 `YouTubeDownloader.exe` 별칭과 SHA-256 항목을 제공합니다. 새 설치는 Downloader.exe를 사용하세요. 2.0/2.1에서 재실행 실패 시 직접 최신 EXE를 받으세요. 오류 로그는 `%LOCALAPPDATA%\YouTubeDownloader\update.log`에 저장됩니다.

## 개발 및 배포
개발 테스트에는 FFmpeg와 FFprobe가 필요합니다. Python 3.12에서 `python -m pip install -r requirements.txt`, `python youtube_downloader.py`, `python -m unittest discover -v`를 실행합니다. GitHub Actions가 EXE를 빌드하고 시작 검사를 통과한 뒤 새 버전을 배포합니다.

## 제한
[yt-dlp 지원 사이트](https://github.com/yt-dlp/yt-dlp/blob/master/supportedsites.md)는 사이트 변경에 따라 실제 작동 여부가 달라집니다. DRM, 비공개, 삭제, 로그인/구독 제한을 우회하지 않습니다. 앱은 코드 서명되지 않았습니다. 실제 사이트별 다운로드는 별도 검증이 필요합니다.

## Retro Modern 3.1
8px 기반 간격, 작은 창에서는 세로 배치 및 스크롤, Dark/Light 팔레트, 플랫폼 아이콘, 대기열 진행률, 실제 메타데이터 기반 해상도, 실패/취소 항목 재시도, 완료 파일 실행, 별도 도구 및 설정 창을 지원합니다. 진행률은 현재 영상/음원 스트림 기준이며 병합 중에는 후처리 상태가 표시됩니다. 완료 파일은 세션 중 기록된 경로로 실행합니다. Ctrl+L / Ctrl+Enter / F5 / Ctrl+O / Ctrl+, / Ctrl+T / Delete / F1 지원. Windows 고DPI는 Qt 자동 스케일링과 스크롤 레이아웃을 사용합니다.

## 3.1.1 구성 요소 인식 수정
WinGet 설치 경로, 레지스트리 PATH, FFmpeg/FFprobe 쌍을 확인합니다. 이미 설치된 도구는 건너뛰고 WinGet의 업데이트 없음 응답은 별도 처리하며 다음 도구를 계속 설치합니다. Deno 없이도 치지직 등 영상 다운로드를 시도할 수 있습니다. FFmpeg 경로는 yt-dlp에 직접 전달됩니다. 메타데이터 조회는 FFmpeg 없이도 시도합니다. 사용자 지정 설치 경로는 Windows PATH에 등록해야 할 수 있습니다.

## 3.2.0 Update System Overhaul
앱 업데이트 확인은 다운로드 작업과 독립적으로 진행하며 설치는 작업 종료 후 사용자 동의를 받습니다. API 실패 시 정식 릴리스 매니페스트로 재확인합니다. 다운로드 재시도, 취소, 크기 및 SHA-256 검증, 도우미 준비 확인, EXE 교체 및 재실행 확인, 실패 시 이전 EXE 복구를 적용합니다. 엔진 자동 업데이트는 첫 사용 시 한 번 시도하며 실패해도 기존 엔진을 사용할 수 있습니다. 로그: `%LOCALAPPDATA%\YouTubeDownloader\update.log`. Windows CI는 패키지 시작 및 실제 파일 교체/롤백을 검사합니다. 구버전의 자동 업데이트 자체가 실패한다면 최신 Downloader.exe를 수동으로 받아야 합니다.

## 3.2.1 다운로드 속도
도구 관리 → 다운로드 → 다운로드 속도 모드: 1/4/8/16개 조각, 기본 8개. yt-dlp 네이티브 HLS/DASH 조각 다운로드에 적용되며 일반 HTTP 단일 파일에는 가속을 보장하지 않습니다. 서버 제한 및 디스크 속도에 따라 실제 속도는 달라집니다. 업데이트 도우미 stderr는 update-helper.log에 추가 기록합니다.

## 3.3.0 Adaptive Turbo
도구 관리 → 다운로드에서 회선 속도(10~1000 Mbps), 연결 상한(최대 32), 자동/고정 모드, Aria2c 자동 설치, 영상·음원 동시 다운로드를 설정합니다. Aria2c는 WinGet으로 설치되며 미설치 시 네이티브 엔진을 사용합니다. HTTP 가속은 최대 16개 연결, HLS/DASH는 네이티브 조각 병렬 다운로드입니다. 단일 VOD에 선택된 영상/음원 포맷이 분리되어 있으면 동시 다운로드 후 FFmpeg 무인코딩 병합을 시도합니다. 그 외는 기존 방식입니다. Adaptive 제어는 완료된 작업의 속도 표본과 오류에 따라 다음 작업 연결 수를 조절하며, 실패 시 낮은 연결 수로 한 번 재시도합니다. 429 오류는 추가 자동 요청을 중단합니다. 회선 벤치마크는 사용자 승인 후 Cloudflare에서 최대 32 MB를 수신합니다. 실제 사이트 처리량 및 평균/최고 속도는 표본 추정값입니다. 업데이트 도우미는 PowerShell 모듈 경로를 초기화하고 .NET SHA-256을 사용합니다.

## 3.4.0 Replay & Clip
단일 다시보기 및 클립 URL을 인식합니다. YouTube Clips/Shorts, Twitch Clips/VOD, SOOP VOD/Catch는 공식 yt-dlp 추출기를 이용합니다. CHZZK 공개 클립은 앱에 포함된 전용 플러그인을 자동 구성합니다(공개 API 변경 시 실패할 수 있음). 클립은 원본 전체 저장 방지를 위해 가속 분리 다운로드 경로를 사용하지 않고 yt-dlp 클립 범위 처리를 유지합니다. 사용 권한이 있는 공개 콘텐츠에만 사용하세요. 로그인 제한, DRM, 삭제 영상은 지원하지 않습니다. SOOP CatchStory가 여러 클립을 포함하는 경우 해당 게시물의 여러 클립이 저장될 수 있습니다. V3.3.1의 업데이트 모듈 문법 오류를 수정하고 기존 EXE 교체/복구 검사를 유지합니다.

## 3.5.0 Maximum Throughput
100 Mbps 회선에서도 연결 상한을 32개까지 설정할 수 있습니다. Maximum Throughput은 처음 최대 16개로 시작하여 완료된 작업의 속도와 오류를 비교하고 필요시 다음 작업을 32개까지 늘립니다. 서버 오류 시 낮추며 429 이후 추가 자동 요청은 하지 않습니다. 기존 설정은 유지되므로 도구 관리 → 다운로드에서 Maximum Throughput, 회선 속도 100 Mbps, 최대 연결 수 32개를 선택하세요. 속도 학습값은 저장되며 설정 변경 시 초기화됩니다. 1 MiB 초기 HTTP 버퍼, Aria2c 64 MiB 디스크 캐시, 시간 가중 속도 표본 및 제한된 메모리 사용량을 적용합니다. 클립은 기존 안전 경로를 유지합니다. 회선 속도를 보장하지 않으며 다운로드 도중 연결 수를 변경하지 않습니다.

## 3.6.0 Platform Profiles
YouTube는 yt-dlp 단일 작업에서 선택된 영상/음원 다운로드와 FFmpeg 병합을 처리하며 기존 수동 분리 다운로드는 사용하지 않습니다. HTTP는 Aria2c(설치된 경우), DASH/HLS는 네이티브 엔진을 사용합니다. 치지직/SOOP 다시보기는 3.5.0의 전송 옵션과 분리 지원을 유지합니다. Twitch/Kick는 네이티브 HLS, 클립은 기존 범위 보존 경로, 기타 사이트는 일반 자동 프로필을 사용합니다. 플랫폼별 학습 및 100Mbps 기준 9MB/s 목표 달성 여부를 로그에 표시합니다. 속도 보장은 불가능하며 단위는 MB/s입니다. 기존 업데이트 검사 유지.

## 3.7.0 Connector
앱 이름 및 EXE 아이콘을 Connector 매듭 로고로 변경했습니다. 기존 업데이트 호환성을 위해 동일 바이너리를 Connector.exe, Downloader.exe, YouTubeDownloader.exe로 배포합니다. 기존 설치는 실행 파일명이 자동 변경되지 않을 수 있습니다. 기존 설정 폴더 유지. 파일 형식 '썸네일' 또는 영상 정보의 '썸네일만 저장'으로 공개 커버 이미지 원본을 따로 다운로드할 수 있습니다. '영상·음원과 썸네일 함께 저장' 체크 상태는 항목마다 기록합니다. 원본 JPEG/PNG/WebP 등의 형식을 유지하며 동명 파일을 덮어쓰지 않습니다. 썸네일이 없는 경우 오류를 기록하며 영상 저장 결과는 유지합니다. 썸네일 전용 다운로드에는 FFmpeg가 필요하지 않습니다.

## 3.8.0 Connector MONO
흑백 매듭 아이콘과 어울리는 중립색 Dark/Light 테마. 헤더는 로고의 검은 배경을 제거한 투명 심볼을 사용하고 라이트 모드에서 반전합니다. 카드형 섹션, 단순화한 제목, 하단 고정 작업 버튼, 선택적으로 펼치는 로그, 플랫폼별 작은 식별 색상 및 상태 색상, 리사이즈 썸네일을 적용합니다. 이전 설정과 다운로드 엔진은 유지합니다.

## 3.8.1 Update cleanup
업데이트 정상 실행 확인 후 이전 EXE 백업(.bak)과 이전 잠금 파일을 삭제합니다. 잠금 파일은 앱 데이터 폴더에 두며, 복구 성공 시 실패한 새 파일을 정리합니다. 복구 실패 시 백업을 보존합니다. 이전 업데이트 도우미가 만든 백업도 신규 프로그램의 시작 확인 신호를 소비한 뒤 정리합니다. 이미 남아 있는 백업은 현재 EXE가 정상 실행되는 것을 확인한 다음 수동 삭제할 수 있습니다. 기존 업데이트 로그와 사용자 설정은 보존됩니다.

## 3.9.0 Connector Editor
완료 항목 선택 → 편집 또는 도구 → 미디어 편집(Ctrl+E). 로컬 영상/음원 파일 선택, FFprobe 재생 시간 분석, 타임라인 및 정지 프레임 미리보기, 시작/종료 지점 지정, MP4/MKV/WebM 영상 변환과 MP3/M4A/WAV 음원 추출을 제공합니다. 동일 컨테이너의 무인코딩 자르기는 키프레임에 따라 실제 시작점이 달라질 수 있습니다. 정확한 구간은 재인코딩합니다. 기존 파일을 덮어쓰지 않으며 취소 시 임시 결과를 정리합니다. FFmpeg/FFprobe 설치 필요. 편집 창은 동영상 재생 또는 다중 트랙 타임라인을 제공하지 않습니다.

## 4.0.0 Connector Studio
기존 다운로드와 빠른 자르기/변환을 유지하며 독립적인 Studio 편집 창을 추가했습니다. Qt Multimedia 영상/음원 재생, 파일 보관함, 선택 클립 모니터, 연결된 V1/A1 시퀀스, 타임라인 탐색/확대, 순서 변경, 구간 분할, 음량, 실행 취소/다시 실행, .connector 프로젝트 저장 및 다시 열기, 720p/1080p/4K 24/30/60fps MP4 내보내기를 지원합니다. 최대 24개의 순차 클립이며 실제 다중 레이어, 독립 오디오 트랙, 전환 효과, 자막, GPU 인코딩, 전체 시퀀스 연속 미리보기는 아직 구현되지 않았습니다. 미디어 원본은 보존합니다. 재생은 Qt 지원 코덱에 의존합니다. FFmpeg 내보내기 시 혼합 소스의 해상도/FPS/음원 형식을 정규화합니다. 이전 3.9.0 Windows 짧은 경로 비교 테스트 오류를 수정했습니다.

### 4.0.0 release build correction
Pin PySide6 6.8.3 to avoid unbounded Qt dependency changes. Explicitly release test widgets, timers and Qt application; verify Studio workspace creation before packaging. The prior CI printed 40 passing tests but exited with code 1. No tests are skipped or ignored.

## 4.1.0 Connector Workspace
상단 Extract / Studio / Subtitle 메뉴로 작업 공간을 분리합니다. Subtitle은 독립 대화창으로 열리며 기존 완료 영상을 선택하거나 로컬 파일을 불러옵니다. UTF-8/UTF-16 자막 불러오기, Unicode 텍스트와 시작·종료 싱크 직접 편집, SRT/ASS/VTT 저장, 설치 글꼴·크기·색·외곽선·위치 설정, MP4 자막 합성 및 MKV 선택형 ASS 자막을 지원합니다. ASS 가져오기는 텍스트/시간 중심이며 개별 스타일은 보존하지 않습니다. 미리보기는 영상 아래 활성 자막 텍스트를 표시하고 실제 합성은 FFmpeg libass로 수행합니다. 음성 인식 및 자동 번역은 포함하지 않습니다. 원본과 기존 파일은 덮어쓰지 않습니다.

## 4.1.1 Compact navigation
기본 화면은 영상 추출입니다. 상단 좌측의 세 줄 햄버거 아이콘 또는 Alt+M을 눌러 Extract, Studio, Subtitle을 선택합니다. 기존 상단 작업 공간 버튼과 메뉴 바를 제거하고 도구/설정/보기/도움말을 햄버거 메뉴에 통합했습니다. Studio/Subtitle은 기존 독립 작업 창으로 열리며 닫으면 추출 화면으로 돌아옵니다. 작업 중 편집 진입은 비활성화됩니다. 다운로드 및 편집 엔진 변경 없음.

## 4.1.2 X(트위터) 영상 다운로드
Extract에 공개 동영상 게시물의 공유 링크를 붙여넣고 MP4, 음원 또는 썸네일을 선택할 수 있습니다. `/video/2`처럼 영상 번호가 지정된 링크는 해당 첨부 영상을 선택합니다. X 전용 프로필은 게시물의 동영상을 yt-dlp 단일 작업으로 처리합니다. HTTP는 Aria2c(설치된 경우), HLS는 네이티브 엔진을 사용합니다.

## 4.1.3 다운로드 준비와 자막 미리보기 성능
최근 미리보기에서 영상·음원 개별 전송이 불필요하다고 확인한 경우 추가 포맷 조회를 생략합니다. Aria2c는 실제로 사용하는 첫 작업에서 확인하므로 앞선 썸네일·네이티브 전송은 바로 시작할 수 있습니다. 자막은 표를 편집할 때 타임코드를 분석하고 재생과 탐색 중에는 분석 결과를 재사용합니다.

## 4.2.0 여러 영상 동시 다운로드와 무손실 압축

Extract 대기열에 영상을 추가하고 다운로드를 시작하면 기본 2개가 동시에 진행됩니다. 설정 → 다운로드 → 동시 다운로드 수에서 1~4개를 선택할 수 있습니다. 작업들이 전체 연결 한도와 Aria2c 캐시를 나눠 쓰며, 같은 임시 파일을 사용하는 항목은 순서대로 처리합니다. 전체 속도와 파일별 진행률을 함께 표시합니다. 서버가 요청 제한을 알리면 새 작업은 대기합니다. 중단된 병렬 전송 파일은 같은 항목을 다시 시작할 때 이어받을 수 있습니다.

햄버거 메뉴 → **영상 무손실 압축…**에서 로컬 영상을 하나 이상 선택하세요. 원본 옆에 바로 재생할 수 있는 `.lossless.mp4` 또는 원본에 맞는 MKV·MOV·WebM 파일을 저장합니다. 기존 영상·음원 트랙을 복사해 컨테이너 여유 공간을 줄이고, 지원하는 원시 영상과 PCM 음원에는 FFV1과 FLAC을 사용합니다. 일반 8비트 SDR 영상은 무손실 H.264 인코딩도 시도합니다. 12초가 넘는 영상은 먼저 2초 구간을 시험해 전체 재인코딩이 유리한지 판단합니다.

작은 후보만 검증합니다. 원본과 결과의 디코딩된 영상 및 음원 트랙별 SHA-256, 재생 길이(컨테이너 정밀도 1ms 이내), 트랙 속성을 확인한 뒤 저장합니다. 이미 효율적으로 압축된 영상은 용량이 더 줄지 않을 수 있습니다. 결과 창에서 파일별 절감량을 확인할 수 있습니다. FFmpeg 7과 9 계열의 트랙별 해시 출력을 지원합니다.

## 4.2.1 URL 붙여넣기 후 영상 정보 표시

Extract에 링크를 붙여넣으면 바로 조회를 시작합니다. YouTube와 Vimeo의 지원 링크는 공식 oEmbed에서 제목을 먼저 받아올 수 있습니다. 모든 플랫폼에서 재생시간과 화질은 추출 엔진이 확인하는 즉시 표시하고, 썸네일은 별도로 불러옵니다. 조회 중에도 다른 링크를 붙여넣거나 대기열 추가·다운로드를 시작할 수 있습니다.

최근 일반 영상 16개의 표시 정보를 2분간 메모리에 보관해 같은 링크를 다시 열 때 재사용합니다. 라이브와 방송 예정 영상은 다시 조회합니다. 미리보기에는 설치된 엔진을 바로 사용합니다. 첫 다운로드 때 자동 업데이트를 확인하고, 미리보기에서 오래된 추출기 오류가 발생하면 자동 업데이트가 활성화된 경우 새 엔진으로 다시 시도합니다.

## 4.3.0 파일 형식 변환

햄버거 메뉴 → **파일 형식 변환…**에서 로컬 파일을 여러 개 추가하고 각각 출력 형식을 선택합니다. 기본값은 원본 파일 옆에 저장입니다. 저장 폴더를 지정할 수 있으며, 같은 이름이 있으면 번호를 붙여 저장합니다.

| 원본 | 주요 출력 형식 |
| --- | --- |
| 한글 HWP, HWPX | HWP와 HWPX 상호 변환, PDF, TXT, 페이지별 PNG·JPG |
| PowerPoint PPT, PPTX, ODP, PPS, PPSX | PPT, PPTX, ODP, PDF, 슬라이드별 PNG·JPG |
| Excel XLS, XLSX, ODS, CSV, TSV | XLS, XLSX, ODS, PDF, 시트별 CSV·TSV |
| Word DOC, DOCX, ODT, RTF, TXT | DOC, DOCX, ODT, RTF, TXT, PDF, 페이지별 PNG·JPG |
| PDF | 페이지별 PNG·JPG |
| MP4, MKV, MOV, WebM, AVI, TS 등 | 영상 컨테이너 변환, 애니메이션 GIF, 음원 추출, 첫 프레임 PNG·JPG |
| GIF | 움직임을 유지하는 MP4, MKV, MOV, WebM, AVI, 첫 프레임 이미지 |
| PNG, JPG, WebP, BMP, TIFF | PNG, JPG, WebP, BMP, TIFF, GIF |
| MP3, M4A, WAV, FLAC, OGG, Opus 등 | MP3, M4A, WAV, FLAC, OGG, Opus |

변환은 PC에서 처리합니다. 필요한 경우 변환 창의 **도구 설치 후 변환**으로 무료 LibreOffice, rhwp 또는 FFmpeg를 설치할 수 있습니다. CSV·TSV는 시트마다 별도의 UTF-8 파일로 저장하며 셀에 표시된 값을 담습니다. 문서 서식은 대상 형식과 설치된 글꼴에 따라 달라질 수 있습니다. 영상 코덱이 대상 형식과 호환되면 원본 스트림을 복사하고, 필요한 경우 재인코딩합니다. 영상에서 GIF를 만들 때는 15fps로 한 변을 최대 720픽셀까지 사용합니다.
