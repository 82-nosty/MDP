import os
from PyQt5 import QtWidgets

from src.config import APP_NAME
from src.core.ffmpeg import find_ffmpeg_dir
from src.core.settings import SettingsManager
from src.ui.styles import DARK_STYLESHEET
from src.ui.downloader_tab import DownloaderTab
from src.ui.editor_tab import EditorTab
from src.ui.settings_tab import SettingsTab

class MainWindow(QtWidgets.QMainWindow):
    def __init__(self):
        super().__init__()
        self.settings = SettingsManager.get_instance()
        self.ffmpeg_dir = find_ffmpeg_dir()
        self._active_tab_index: int = 0
        self.init_ui()
        self.check_environment()

    def init_ui(self):
        self.setWindowTitle(APP_NAME)
        # Rufus 스타일 컴팩트 고정 크기 (설정 탭 및 로그창 여유 공간 확보)
        self.setFixedSize(660, 535)
        self.setStyleSheet(DARK_STYLESHEET)

        central_widget = QtWidgets.QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QtWidgets.QVBoxLayout(central_widget)
        main_layout.setContentsMargins(6, 6, 6, 6)
        main_layout.setSpacing(4)

        # 상단 컴팩트 헤더
        header_layout = QtWidgets.QHBoxLayout()
        header_layout.setContentsMargins(2, 0, 2, 0)
        title_label = QtWidgets.QLabel(APP_NAME)
        title_label.setStyleSheet("font-size: 11pt; font-weight: bold;")
        header_layout.addWidget(title_label)
        header_layout.addStretch()

        self.ffmpeg_badge = QtWidgets.QLabel("FFmpeg: 확인 중")
        self.ffmpeg_badge.setStyleSheet("font-size: 9pt; color: #cccccc; border: 1px solid #555555; padding: 2px 6px;")
        header_layout.addWidget(self.ffmpeg_badge)
        main_layout.addLayout(header_layout)

        # 탭 위젯 생성
        self.tab_widget = QtWidgets.QTabWidget()
        main_layout.addWidget(self.tab_widget)

        # 1. 다운로더 탭
        self.downloader_tab = DownloaderTab(ffmpeg_dir=self.ffmpeg_dir)
        self.tab_widget.addTab(self.downloader_tab, "다운로더")

        # 2. 태그 편집기 탭
        self.editor_tab = EditorTab(initial_folder=self.downloader_tab.get_save_dir())
        self.tab_widget.addTab(self.editor_tab, "태그 편집기")

        # 3. 설정 탭
        self.settings_tab = SettingsTab()
        self.tab_widget.addTab(self.settings_tab, "설정")

        # 상호 연동 시그널
        self.downloader_tab.download_finished.connect(self.on_download_completed)
        self.settings_tab.settings_saved.connect(self.on_settings_updated)
        self.tab_widget.currentChanged.connect(self.on_tab_changed)

    def check_environment(self):
        self.ffmpeg_dir = find_ffmpeg_dir()
        if not self.ffmpeg_dir:
            self.ffmpeg_badge.setText("FFmpeg: 미감지")
            self.ffmpeg_badge.setStyleSheet("font-size: 9pt; color: #ff6666; border: 1px solid #ff4444; padding: 2px 6px;")
            self.downloader_tab.append_log("[경고] FFmpeg를 찾을 수 없습니다. bin 폴더를 확인하세요.", "WARNING")
        else:
            self.ffmpeg_badge.setText("FFmpeg: 정상")
            self.ffmpeg_badge.setStyleSheet("font-size: 9pt; color: #66cc66; border: 1px solid #44aa44; padding: 2px 6px;")

    def on_download_completed(self):
        save_dir = self.downloader_tab.get_save_dir()
        self.editor_tab.set_current_folder(save_dir)

    def on_settings_updated(self):
        self.check_environment()
        self.downloader_tab.set_ffmpeg_dir(self.ffmpeg_dir)
        self.downloader_tab.apply_settings()

    def on_tab_changed(self, new_index: int):
        if self._active_tab_index == 1 and new_index != 1:
            self.editor_tab.stop_player()
            if self.editor_tab.has_unsaved_changes():
                decision = self.editor_tab.confirm_save_if_modified()
                if decision == 'cancelled':
                    # 취소 시 탭 이동을 취소하고 태그 편집기로 복귀
                    self.tab_widget.blockSignals(True)
                    self.tab_widget.setCurrentIndex(1)
                    self.tab_widget.blockSignals(False)
                    return

        self._active_tab_index = new_index

        if new_index == 1:
            save_dir = self.downloader_tab.get_save_dir()
            self.editor_tab.set_current_folder(save_dir)

    def closeEvent(self, event):
        worker = getattr(self.downloader_tab, 'worker', None)
        if worker and worker.isRunning():
            ans = QtWidgets.QMessageBox.question(
                self,
                "종료 확인",
                "다운로드 작업이 진행 중입니다.\n작업을 중단하고 프로그램을 종료하시겠습니까?",
                QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No,
                QtWidgets.QMessageBox.No,
            )
            if ans != QtWidgets.QMessageBox.Yes:
                event.ignore()
                return
            worker.cancel()
            worker.wait(3000)

        if self.editor_tab.has_unsaved_changes():
            decision = self.editor_tab.confirm_save_if_modified()
            if decision == 'cancelled':
                event.ignore()
                return
        self.editor_tab.stop_player()
        event.accept()
