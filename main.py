# Copyright (C) 2026 MDP contributors.
# Licensed under the GNU General Public License v3.0 (GPL-3.0).
# See LICENSE for details.

import os
import sys

# M4A/FLAC 등 재생을 위해 구형 DirectShow 대신 Windows Media Foundation 백엔드 우선 사용
os.environ.setdefault('QT_MULTIMEDIA_PREFERRED_PLUGINS', 'windowsmediafoundation')

from PyQt5 import QtWidgets

from src.core.logger import setup_global_exception_handler
from src.ui.styles import setup_app_dpi
from src.ui.main_window import MainWindow

def main():
    # 전역 예외 처리기 활성화 (비정상 종료 방지 및 error.log 자동 기록)
    setup_global_exception_handler()

    # 고해상도(Hi-DPI) 최적화
    setup_app_dpi()

    app = QtWidgets.QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec_())

if __name__ == '__main__':
    main()

