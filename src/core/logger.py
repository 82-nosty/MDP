import os
import sys
import logging
import traceback
from datetime import datetime
from PyQt5 import QtWidgets

from src.config import BASE_DIR

LOG_DIR = os.path.join(BASE_DIR, 'logs')
os.makedirs(LOG_DIR, exist_ok=True)
LOG_FILE = os.path.join(LOG_DIR, 'mdp.log')
ERROR_FILE = os.path.join(BASE_DIR, 'error.log')

# 기본 로거 설정
logger = logging.getLogger('MDP')
logger.setLevel(logging.DEBUG)

if not logger.handlers:
    try:
        file_handler = logging.FileHandler(LOG_FILE, encoding='utf-8')
        file_handler.setLevel(logging.DEBUG)
        formatter = logging.Formatter('[%(asctime)s] [%(levelname)s] %(message)s', datefmt='%Y-%m-%d %H:%M:%S')
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)
    except Exception as e:
        print(f"[Warning] Failed to initialize file logger: {e}")

def log_msg(msg: str, level: str = 'INFO'):
    """콘솔 및 파일에 동시 기록"""
    level_upper = level.upper()
    if level_upper in ('ERROR', 'CRITICAL'):
        logger.error(msg)
    elif level_upper == 'WARNING':
        logger.warning(msg)
    else:
        logger.info(msg)

def setup_global_exception_handler():
    """예기치 않은 오류 발생 시 창이 그냥 꺼지지 않고 error.log에 상세 기록 후 팝업 안내"""
    def handle_exception(exc_type, exc_value, exc_traceback):
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, exc_value, exc_traceback)
            return

        err_msg = "".join(traceback.format_exception(exc_type, exc_value, exc_traceback))
        logger.error(f"Unhandled Exception:\n{err_msg}")

        try:
            with open(ERROR_FILE, 'a', encoding='utf-8') as f:
                f.write(f"\n[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Unhandled Exception:\n")
                f.write(err_msg + "\n" + ("=" * 60) + "\n")
        except Exception:
            pass

        app = QtWidgets.QApplication.instance()
        if app:
            QtWidgets.QMessageBox.critical(
                None,
                "오류 발생",
                f"예기치 않은 오류가 발생했습니다:\n\n{exc_value}\n\n자세한 원인은 error.log 파일을 확인하세요."
            )

    sys.excepthook = handle_exception

