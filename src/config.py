import os
import sys

def get_base_dir() -> str:
    """실행 파일(.exe) 또는 소스 코드 실행 환경에 맞는 기준 루트 디렉터리 반환"""
    if getattr(sys, 'frozen', False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

APP_NAME = "MDP (Mp3 Downloader Plus)"
BASE_DIR = get_base_dir()
DEFAULT_DOWNLOAD_DIR = os.path.join(BASE_DIR, 'downloads')
USER_AGENT = 'MDP/1.0.0 ( contact@iosdownloader.org )'
SUPPORTED_EXTENSIONS = ('.m4a', '.mp3')
