# MDP (Mp3 Downloader Plus)

MDP는 YouTube와 SoundCloud에서 음악을 내려받고, MP3·M4A 파일의 곡 정보와 앨범 표지를 편집하는 Windows 프로그램입니다.

[![Python Version](https://img.shields.io/badge/Python-3.9+-3776AB?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![UI Framework](https://img.shields.io/badge/GUI-PyQt5-41CD52?style=flat-square&logo=qt&logoColor=white)](https://riverbankcomputing.com/software/pyqt/)
[![License](https://img.shields.io/badge/License-GPL--3.0-blue.svg?style=flat-square)](https://www.gnu.org/licenses/gpl-3.0)

[최신 릴리스 다운로드](https://github.com/82-nosty/MDP/releases/latest)

---

## 주요 기능

- **오디오 다운로드** — 곡이나 재생목록 주소를 입력합니다. 주소가 여러 개면 한 줄에 하나씩 붙여 넣으세요. 한 영상에 여러 곡이 들어 있으면 챕터나 설명란의 타임스탬프를 기준으로 나눌 수 있습니다. 같은 이름의 파일이 있으면 처리 방법을 묻습니다.
- **저장 형식** — 배포판에 포함된 64비트 FFmpeg로 오디오를 M4A(AAC), MP3, FLAC 또는 Opus로 저장합니다.
- **앨범 표지** — 가로로 긴 썸네일은 가운데를 기준으로 정사각형으로 자를 수 있습니다. 표지는 설정한 크기에 맞춰 베이스라인 JPEG로 저장합니다.
- **음반 검색** — MusicBrainz와 Apple Music의 한국·미국·일본 카탈로그에서 곡 정보와 표지를 찾습니다. Groq API 키를 입력하면 검색어를 다듬고 검색 결과에서 곡을 고르는 데 AI를 사용할 수 있습니다.
- **태그 편집** — 파일 하나를 열거나 폴더에서 여러 곡을 불러와 태그와 표지를 수정합니다. 편집 중에 곡을 미리 들을 수 있고, 저장하지 않은 변경 사항이 있으면 알려 줍니다.
- **기기별 설정** — 프로필을 고르면 파일 형식, 음질, MP3 태그 버전, 앨범 표지 크기가 함께 바뀝니다. 구형 플레이어용 MP3에는 ID3v2.3 태그를 쓸 수 있습니다.

---

## 빠른 시작

### Windows 실행 파일

[릴리스 페이지](https://github.com/82-nosty/MDP/releases/latest)에서 `MDP.exe`를 받아 실행합니다. 배포 파일에는 Python과 FFmpeg가 들어 있습니다.

### 소스에서 실행

```bat
git clone https://github.com/82-nosty/MDP.git
cd MDP

python -m venv venv
venv\Scripts\activate

pip install -r requirements.txt
python main.py
```
프로그램은 프로젝트의 `bin` 폴더와 시스템 경로에서 FFmpeg를 찾습니다. 설치한 FFmpeg가 없으면 `imageio-ffmpeg`에 포함된 실행 파일을 사용합니다. 가상환경을 활성화한 상태에서는 `run_gui.bat`로도 실행할 수 있습니다.

---

## 기기별 최적화 프로필

**설정 → 최적화 프로필**에서 사용할 기기를 선택합니다. 표지 크기는 픽셀 기준이며, ID3 버전은 MP3를 저장할 때 적용됩니다.

| 프로필 | 포맷 | 음질 | ID3 규격 | 커버 해상도 | 대상 기기 및 참고 사항 |
| :--- | :---: | :---: | :---: | :---: | :--- |
| **Apple iPhone / iPad** | M4A | VBR 0 | ID3v2.3 | 600 x 600 | 기본 프로필 |
| **iPod Classic / Video / Nano** | M4A | 256k | ID3v2.3 | 500 x 500 | 컬러 화면 iPod용 정사각형 JPEG 표지 |
| **iPod 초기형 / Mini (흑백)** | MP3 | 256k | ID3v2.3 | 미포함 | 1~4세대 흑백 모델과 iPod Mini |
| **iRiver 컬러 / 멀티미디어** | MP3 | 320k | ID3v2.3 | 300 x 300 | Clix, U10, H300 등 |
| **iRiver 초기 흑백 플래시** | MP3 | 192k | ID3v2.3 | 미포함 | iFP 시리즈와 초기 T 시리즈 |
| **Samsung YEPP 컬러 / DNSe** | MP3 | 320k | ID3v2.3 | 500 x 500 | YP-P2/P3, Q2, T9/T10 등 |
| **Samsung YEPP 초기 흑백 플래시** | MP3 | 192k | ID3v2.3 | 미포함 | YP-55, T5/T6, 초기 U 시리즈 |
| **Sony Walkman 컬러 / NWZ** | MP3 | 320k | ID3v2.3 | 500 x 500 | NWZ-A/S/E, NW-A 등 |
| **Sony Walkman 초기 스틱 / OLED** | MP3 | 192k | ID3v2.3 | 미포함 | NW-E 등 스틱형 모델 |
| **Cowon BBE 미디어** | MP3 | 320k | ID3v2.3 | 500 x 500 | D2/D2+, S9, J3, C2 등 |
| **Cowon 초기 흑백 플래시** | MP3 | 192k | ID3v2.3 | 미포함 | iAUDIO U2, G3, 4, 5 등 |
| **구형 카오디오 / 효도라디오 / 레트로** | MP3 | 192k | ID3v2.3 | 미포함 | 고정 비트레이트 MP3, 표지 제외 |
| **표준 고음질 MP3** | MP3 | 320k | ID3v2.3 | 600 x 600 | 320 kbps 고정 비트레이트 |
| **최신 스마트폰 / PC** | M4A | VBR 0 | ID3v2.4 | 1000 x 1000 | 표지의 가로세로 비율 유지 |
| **무손실 음원 보관 (FLAC)** | FLAC | 무손실 | ID3v2.4 | 원본 | 표지 크기 제한 없음 |
| **사용자 지정** | - | - | - | - | 형식과 품질을 직접 선택 |

---

## 빌드 방법

소스 실행에 사용한 가상환경에서 `python -m pip install pyinstaller`로 PyInstaller를 설치합니다. `bin/ffmpeg.exe`를 준비한 뒤 프로젝트 폴더에서 빌드합니다.

```bat
build_exe.bat
```
배치 파일과 같은 빌드를 명령줄에서 실행할 수도 있습니다.
```bat
python -m PyInstaller --noconfirm app.spec
```
빌드가 끝나면 `dist/MDP.exe`가 생성됩니다.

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
│   │   ├── apple_genres.py  # Apple Music 장르 이름과 코드
│   │   ├── downloader.py    # yt-dlp 다운로드와 챕터 분할
│   │   ├── ffmpeg.py        # FFmpeg 실행 파일 찾기
│   │   ├── groq_helper.py   # Groq AI 검색어 정제 및 후보 매칭
│   │   ├── image_utils.py   # Pillow 1:1 크롭 및 리사이즈
│   │   ├── logger.py        # 파일 로깅 및 전역 예외 처리
│   │   ├── music_db.py      # MusicBrainz & Apple Music API
│   │   ├── settings.py      # 설정 관리자
│   │   └── tagger.py        # Mutagen 오디오 태그 입출력
│   └── ui/
│       ├── dialogs.py       # 음반 선택 및 중복 파일 처리 창
│       ├── downloader_tab.py # 다운로더 탭
│       ├── editor_tab.py    # 태그 편집기 탭
│       ├── elided_label.py  # 긴 텍스트의 말줄임 및 스크롤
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

- 직접 만든 콘텐츠나 개인 보관을 위해 복제할 권한이 있는 콘텐츠에 사용하세요.
- YouTube나 SoundCloud에서 음원을 받을 때는 해당 서비스의 이용약관과 저작권을 지켜 주세요.
- Apple, iPhone, iPod, Sony, Walkman, iRiver 등의 상표는 각 권리자에게 속합니다. 기기 이름은 프로필의 대상을 구분하기 위해 표기했습니다.

---

## 라이선스

본 프로젝트는 [GNU General Public License v3.0 (GPL-3.0)](https://www.gnu.org/licenses/gpl-3.0)에 따라 배포됩니다.

함께 사용하는 라이브러리와 도구의 라이선스는 다음과 같습니다.

- **PyQt5:** GPL-3.0
- **Mutagen:** GPL-2.0-or-later
- **yt-dlp:** The Unlicense
- **Pillow:** HPND
- **FFmpeg:** LGPL-2.1+ / GPL-2.0+ ([ffmpeg.org](https://ffmpeg.org/))
