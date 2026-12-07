# MDP (Mp3 Downloader Plus)

yt-dlp 기반 오디오 다운로더 및 MusicBrainz / Apple Music 메타데이터 매칭 태그 편집기.

[![Python Version](https://img.shields.io/badge/Python-3.9+-3776AB?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![UI Framework](https://img.shields.io/badge/GUI-PyQt5-41CD52?style=flat-square&logo=qt&logoColor=white)](https://riverbankcomputing.com/software/pyqt/)
[![License](https://img.shields.io/badge/License-GPL--3.0-blue.svg?style=flat-square)](https://www.gnu.org/licenses/gpl-3.0)

구형 iPhone 및 레트로 MP3 플레이어부터 최신 기기까지, 음원 추출부터 음반 메타데이터 기록을 한 번에 처리합니다.

[최신 릴리스 다운로드](https://github.com/82-nosty/MDP/releases/latest)

---

## 주요 기능

- **오디오 다운로드:** YouTube 및 SoundCloud 단일 트랙, 재생목록, 다중 URL 일괄 처리. 단일 영상 **챕터별 분할 저장**, 재생목록·다중 URL·다중 챕터 시 하위 폴더 생성 확인 및 파일명 기반 실시간 중복 제어(덮어쓰기 / 번호 붙여 다운로드 / 건너뛰기, 일괄 적용) 지원.
- **포맷 변환:** M4A(AAC), MP3, FLAC, OPUS 지원. FFmpeg 64-bit 내장.
- **커버 아트 처리:** 16:9 등 와이드 썸네일의 1:1 중앙 크롭, 레거시 기기 호환 베이스라인 JPEG 인코딩 및 기기별 해상도 다운샘플링 지원.
- **공식 음반 DB 및 AI 매칭:** MusicBrainz·다지역(KR, US, JP) Apple Music API 연동(장르명 Apple Music Korea 표준 자동 변환), 플레이리스트 통합 매칭, 설정 탭 Groq API Key 기반 검색어 정제·설명란 타임스탬프 챕터 파싱·단일/챕터 자동 태깅 및 AI 매칭 실패 시 후보 선택 팝업 지원.
- **안전한 태그 편집:** 가변 스플리터 뷰, 하위 폴더 트리 표시 및 폴더 단위 일괄 태그/커버 편집, 한 줄 미니 플레이어·파일명 변경, 수정사항 변경 감지 및 미저장 상태 전환 시 확인 팝업, `Delete` 키 파일 삭제 지원.
- **기기별 프리셋:** 세대별 하드웨어 버퍼 한계, 베이스라인 JPEG 엄수, ID3v2.3 UTF-16 규격을 반영한 맞춤형 하드웨어 프로필 탑재.

---

## 빠른 시작

### 방법 1. 바이너리 실행
[Releases](https://github.com/82-nosty/MDP/releases/latest)에서 `MDP.exe`를 다운로드하여 실행합니다. FFmpeg와 파이썬 런타임이 바이너리 내에 완전히 내장되어 있어 별도의 파이썬 환경이나 FFmpeg 설치 없이 즉시 실행됩니다.

### 방법 2. 소스코드 실행
```bash
git clone https://github.com/82-nosty/MDP.git
cd MDP

python -m venv venv
venv\Scripts\activate

pip install -r requirements.txt
python main.py
```
`requirements.txt`에 크로스플랫폼 FFmpeg 바이너리 자동 공급 패키지(`imageio-ffmpeg`)가 포함되어 있어, `pip install` 완료 즉시 시스템 FFmpeg 설치나 환경 변수(PATH) 설정 없이 바로 동작합니다. Windows 환경에서는 `run_gui.bat`을 더블 클릭하여 실행할 수도 있습니다.

---

## 기기별 최적화 프로필

[설정] 탭에서 대상 기기 프로필을 선택하면 포맷, 품질, ID3 규격, 커버 해상도가 자동 적용됩니다.

| 프로필 | 포맷 | 음질 | ID3 규격 | 커버 해상도 | 비고 및 기기별 특이사항 |
| :--- | :---: | :---: | :---: | :---: | :--- |
| **Apple iPhone / iPad** | M4A | VBR 0 | ID3v2.3 | 600 x 600 | 기본값. iPhone 5S(iOS 12)부터 최신 iOS까지 호환 |
| **iPod Classic / Video / Nano** | M4A | 256k | ID3v2.3 | 500 x 500 | 컬러 화면 기종. 500px 이하 베이스라인 JPEG (ithmb 캐시 프리징 방지) |
| **iPod 초기형 / Mini (흑백)** | MP3 | 256k | ID3v2.3 | 미포함 | 1G~4G 흑백 기종. 앨범아트 제외로 구형 펌웨어 DB 오류 방지 |
| **iRiver 컬러 / 멀티미디어** | MP3 | 320k | ID3v2.3 | 300 x 300 | Clix, U10, H300 등 QVGA(320x240) 화면 및 50KB 이하 베이스라인 JPEG |
| **iRiver 초기 흑백 플래시** | MP3 | 192k | ID3v2.3 | 미포함 | iFP 전 시리즈, T-시리즈. 앨범아트 삽입 시 램 버퍼 오버플로우/프리징 원천 차단 |
| **Samsung YEPP 컬러 / DNSe** | MP3 | 320k | ID3v2.3 | 500 x 500 | P2, P3, Q2, T9/T10 등 DNSe 음장 및 500px 이하 베이스라인 JPEG |
| **Samsung YEPP 초기 흑백 플래시** | MP3 | 192k | ID3v2.3 | 미포함 | YP-55, T5/T6, U-시리즈. 3줄 흑백 LCD, 앨범아트 미포함 |
| **Sony Walkman 컬러 / NWZ** | MP3 | 320k | ID3v2.3 | 500 x 500 | NWZ-A/S/E, NW-A 기종. 프로그레시브 JPEG 미지원(베이스라인 필수), ID3v2.4 미지원 대응 |
| **Sony Walkman 초기 스틱 / OLED** | MP3 | 192k | ID3v2.3 | 미포함 | NW-E 시리즈, 향수병, 콩나물 등 텍스트 OLED 기종. 커버 제외 |
| **Cowon BBE 미디어** | MP3 | 320k | ID3v2.3 | 500 x 500 | D2/D2+, S9, J3, C2 등. D2 펌웨어 500px 초과 시 재부팅 버그 방지 |
| **Cowon 초기 흑백 플래시** | MP3 | 192k | ID3v2.3 | 미포함 | iAUDIO U2, G3, 4, 5 기종. 소형 LCD, 커버 제외 |
| **구형 카오디오 / 효도라디오 / 레트로** | MP3 | 192k | ID3v2.3 | 미포함 | 구형 차량 헤드유닛 및 저가형 칩셋. VBR 재생시간 오류 방지(CBR 고정), 헤더 오버플로우 방지 |
| **표준 고음질 MP3** | MP3 | 320k | ID3v2.3 | 600 x 600 | 범용 고음질 재생 환경 전용 |
| **최신 스마트폰 / PC** | M4A | VBR 0 | ID3v2.4 | 1000 x 1000 | 고해상도 모바일/PC 전용 |
| **무손실 음원 보관 (FLAC)** | FLAC | 무손실 | ID3v2.4 | 원본 | 무손실 보관용 |
| **사용자 지정** | - | - | - | - | 수동 설정 |

---

## 빌드 방법

단일 실행 파일(`MDP.exe`) 빌드는 `PyInstaller`를 사용합니다.

```bash
build_exe.bat
```
또는 CLI에서 직접 실행:
```bash
python -m PyInstaller --noconfirm app.spec
```
빌드 산출물은 `dist/MDP.exe`에 생성됩니다.

---

## 디렉터리 구조

```text
MDP/
├── bin/
│   └── ffmpeg.exe           # 64-bit FFmpeg 바이너리
├── downloads/               # 기본 다운로드 경로
├── src/
│   ├── config.py            # 전역 상수
│   ├── core/
│   │   ├── apple_genres.py  # Apple Music Korea 공식 장르 정규화 매핑
│   │   ├── downloader.py    # yt-dlp 다운로드 및 챕터 분할 파이프라인
│   │   ├── ffmpeg.py        # FFmpeg 감지 유틸
│   │   ├── groq_helper.py   # Groq AI 검색어 정제 및 후보 매칭
│   │   ├── image_utils.py   # Pillow 1:1 크롭 및 리사이즈
│   │   ├── logger.py        # 파일 로깅 및 전역 예외 처리
│   │   ├── music_db.py      # MusicBrainz & Apple Music API
│   │   ├── settings.py      # 설정 관리자
│   │   └── tagger.py        # Mutagen 오디오 태그 입출력
│   └── ui/
│       ├── dialogs.py       # 후보 음반 선택 다이얼로그
│       ├── downloader_tab.py# 다운로더 탭
│       ├── editor_tab.py    # 태그 편집기 탭
│       ├── elided_label.py  # 텍스트 오버플로 방지 라벨
│       ├── main_window.py   # 메인 윈도우
│       ├── settings_tab.py  # 설정 탭
│       └── styles.py        # 다크 테마 스타일시트
├── app.spec                 # PyInstaller 빌드 명세서
├── build_exe.bat            # 빌드 스크립트
├── main.py                  # 진입점
├── requirements.txt         # 의존성 목록
└── run_gui.bat              # 실행 스크립트
```

---

## 면책 조항 및 저작권

- **사적 복제 한정:** 본 프로그램은 저작권법상 허용되는 사적 이용(Personal Fair Use) 및 소유권이 있는 콘텐츠의 개인 보관 목적으로만 사용되어야 합니다.
- **약관 준수 책임:** 플랫폼(YouTube, SoundCloud 등)의 서비스 약관 및 저작권법 위반으로 발생하는 모든 법적 책임은 사용자 본인에게 있습니다.
- **상표권 고지:** 본 문서 및 프로그램에 언급된 상표(`Apple`, `iPhone`, `iPod`, `Sony`, `Walkman`, `iRiver` 등)는 각 권리자의 등록 상표이며, 호환성 식별을 위한 설명 목적으로만 사용되었습니다.

---

## 라이선스

본 프로젝트는 [GNU General Public License v3.0 (GPL-3.0)](https://www.gnu.org/licenses/gpl-3.0)에 따라 배포됩니다.

의존 라이브러리 라이선스:
- **PyQt5:** GPL-3.0
- **Mutagen:** GPL-2.0-or-later
- **yt-dlp:** The Unlicense
- **Pillow:** HPND
- **FFmpeg:** LGPL-2.1+ / GPL-2.0+ ([ffmpeg.org](https://ffmpeg.org/))
