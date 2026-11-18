import os
import re
from typing import Optional
from PyQt5 import QtWidgets
from PyQt5.QtCore import Qt, pyqtSignal

from src.config import DEFAULT_DOWNLOAD_DIR
from src.core.settings import SettingsManager
from src.core.downloader import DownloadWorker
from src.ui.elided_label import ElidedLabel
from src.ui.dialogs import DuplicateResolutionDialog

class DownloaderTab(QtWidgets.QWidget):
    download_finished = pyqtSignal()

    def __init__(self, ffmpeg_dir: Optional[str], parent=None):
        super().__init__(parent)
        self.ffmpeg_dir = ffmpeg_dir
        self.worker: Optional[DownloadWorker] = None
        self.settings = SettingsManager.get_instance()
        self.current_track_title: str = "대기 중"
        self.init_ui()
        self.apply_settings()

    def init_ui(self):
        tab_layout = QtWidgets.QVBoxLayout(self)
        tab_layout.setContentsMargins(6, 4, 6, 4)
        tab_layout.setSpacing(4)

        # 1. URL 입력
        url_group = QtWidgets.QGroupBox("URL 입력")
        url_group.setSizePolicy(QtWidgets.QSizePolicy.Preferred, QtWidgets.QSizePolicy.Fixed)
        url_layout = QtWidgets.QVBoxLayout(url_group)
        url_layout.setContentsMargins(4, 4, 4, 4)
        url_layout.setSpacing(0)
        self.url_edit = QtWidgets.QPlainTextEdit()
        self.url_edit.setPlaceholderText("다운로드할 YouTube 또는 SoundCloud URL을 입력하세요 (줄바꿈 구분)")
        self.url_edit.setFixedHeight(55)
        url_layout.addWidget(self.url_edit)
        tab_layout.addWidget(url_group)

        # 2. 다운로드 설정
        opt_group = QtWidgets.QGroupBox("다운로드 설정")
        opt_group.setSizePolicy(QtWidgets.QSizePolicy.Preferred, QtWidgets.QSizePolicy.Fixed)
        opt_layout = QtWidgets.QGridLayout(opt_group)
        opt_layout.setContentsMargins(6, 4, 6, 4)
        opt_layout.setVerticalSpacing(3)
        opt_layout.setHorizontalSpacing(6)

        opt_layout.addWidget(QtWidgets.QLabel("저장 위치:"), 0, 0)
        saved_dir = self.settings.get('download_dir') or DEFAULT_DOWNLOAD_DIR
        self.save_edit = QtWidgets.QLineEdit(saved_dir)
        opt_layout.addWidget(self.save_edit, 0, 1)
        self.browse_btn = QtWidgets.QPushButton("찾아보기")
        self.browse_btn.clicked.connect(self.browse_save_path)
        opt_layout.addWidget(self.browse_btn, 0, 2)

        opt_layout.addWidget(QtWidgets.QLabel("포맷:"), 1, 0)
        self.format_combo = QtWidgets.QComboBox()
        self.format_combo.addItem("M4A", "m4a")
        self.format_combo.addItem("MP3", "mp3")
        self.format_combo.addItem("FLAC", "flac")
        self.format_combo.addItem("OPUS", "opus")
        opt_layout.addWidget(self.format_combo, 1, 1, 1, 2)

        chk_layout = QtWidgets.QHBoxLayout()
        chk_layout.setContentsMargins(0, 0, 0, 0)
        self.crop_checkbox = QtWidgets.QCheckBox("1:1 커버 자동 크롭")
        chk_layout.addWidget(self.crop_checkbox)
        chk_layout.addStretch()
        opt_layout.addLayout(chk_layout, 2, 0, 1, 3)

        tab_layout.addWidget(opt_group)

        # 3. 진행 상태 (듀얼 프로그레스 바: 바 내부에 정보 텍스트 및 % 통합)
        prog_group = QtWidgets.QGroupBox("진행 상태")
        prog_layout = QtWidgets.QVBoxLayout(prog_group)
        prog_layout.setContentsMargins(6, 4, 6, 4)
        prog_layout.setSpacing(4)

        # 3-A. 전체 진행률 프로그레스 바 (상단, 26px)
        self.total_progress_bar = QtWidgets.QProgressBar()
        self.total_progress_bar.setFixedHeight(26)
        self.total_progress_bar.setAlignment(Qt.AlignCenter)
        self.total_progress_bar.setValue(0)
        self.total_progress_bar.setFormat("전체: 0 / 0 곡 (%p%)")
        prog_layout.addWidget(self.total_progress_bar)

        # 3-B. 현재 개별 곡 진행률 프로그레스 바 (하단, 26px)
        self.current_progress_bar = QtWidgets.QProgressBar()
        self.current_progress_bar.setFixedHeight(26)
        self.current_progress_bar.setAlignment(Qt.AlignCenter)
        self.current_progress_bar.setValue(0)
        self.current_progress_bar.setFormat("개별 곡: 대기 중 (%p%)")
        prog_layout.addWidget(self.current_progress_bar)

        # 3-C. 콘솔 로그창 (높이 125px로 확장 확보)
        self.log_text = QtWidgets.QPlainTextEdit()
        self.log_text.setReadOnly(True)
        self.log_text.setStyleSheet("background-color: #1a1a1a; font-family: 'Consolas', monospace; font-size: 8pt;")
        self.log_text.setFixedHeight(125)
        prog_layout.addWidget(self.log_text)
        tab_layout.addWidget(prog_group)

        # 4. 액션 버튼
        btn_layout = QtWidgets.QHBoxLayout()
        btn_layout.setContentsMargins(0, 2, 0, 2)
        self.open_folder_btn = QtWidgets.QPushButton("폴더 열기")
        self.open_folder_btn.clicked.connect(self.open_save_folder)
        btn_layout.addWidget(self.open_folder_btn)

        self.clear_log_btn = QtWidgets.QPushButton("로그 지우기")
        self.clear_log_btn.clicked.connect(self.log_text.clear)
        btn_layout.addWidget(self.clear_log_btn)

        btn_layout.addStretch()

        self.cancel_btn = QtWidgets.QPushButton("중단")
        self.cancel_btn.setEnabled(False)
        self.cancel_btn.clicked.connect(self.cancel_download)
        btn_layout.addWidget(self.cancel_btn)

        self.download_btn = QtWidgets.QPushButton("다운로드 시작")
        self.download_btn.clicked.connect(self.start_download)
        btn_layout.addWidget(self.download_btn)
        tab_layout.addLayout(btn_layout)

    def apply_settings(self):
        fmt = self.settings.get('format', 'm4a')
        idx = self.format_combo.findData(fmt)
        if idx >= 0:
            self.format_combo.setCurrentIndex(idx)

        crop = self.settings.get('crop_square', True)
        self.crop_checkbox.setChecked(bool(crop))

    def set_ffmpeg_dir(self, ffmpeg_dir: Optional[str]):
        self.ffmpeg_dir = ffmpeg_dir

    def get_save_dir(self) -> str:
        return self.save_edit.text().strip()

    def browse_save_path(self):
        directory = QtWidgets.QFileDialog.getExistingDirectory(self, "저장 폴더 선택", self.save_edit.text())
        if directory:
            self.save_edit.setText(directory)

    def open_save_folder(self):
        path = self.get_save_dir()
        if not os.path.exists(path):
            os.makedirs(path, exist_ok=True)
        os.startfile(path)

    def append_log(self, text: str, level: str = "INFO"):
        color_map = {
            "INFO": "#cccccc",
            "SUCCESS": "#88cc88",
            "WARNING": "#cccc66",
            "ERROR": "#cc6666"
        }
        color = color_map.get(level, "#cccccc")
        self.log_text.appendHtml(f"<span style='color: {color};'>[{level}] {text}</span>")
        sb = self.log_text.verticalScrollBar()
        sb.setValue(sb.maximum())

    def start_download(self):
        raw_text = self.url_edit.toPlainText().strip()
        if not raw_text:
            QtWidgets.QMessageBox.information(self, "안내", "다운로드할 URL을 입력하세요.")
            return

        urls = [line.strip() for line in raw_text.splitlines() if line.strip() and not line.strip().startswith('#')]
        if not urls:
            QtWidgets.QMessageBox.information(self, "안내", "유효한 URL이 없습니다.")
            return

        if not self.ffmpeg_dir:
            QtWidgets.QMessageBox.critical(self, "오류", "FFmpeg가 설정되지 않아 작업을 진행할 수 없습니다.")
            return

        save_dir = self.get_save_dir()
        output_format = self.format_combo.currentData()
        crop_square = self.crop_checkbox.isChecked()

        self.download_btn.setEnabled(False)
        self.cancel_btn.setEnabled(True)
        self.total_progress_bar.setValue(0)
        self.total_progress_bar.setFormat(f"전체: 0 / {len(urls)} 곡 (%p%)")
        self.current_progress_bar.setValue(0)
        self.current_progress_bar.setFormat("대기 중 (%p%)")
        self.current_track_title = "대기 중"

        self.append_log(f"다운로드 시작 (총 {len(urls)}개 항목)", "INFO")

        self.worker = DownloadWorker(
            urls=urls,
            save_dir=save_dir,
            output_format=output_format,
            crop_square=crop_square,
            ffmpeg_dir=self.ffmpeg_dir
        )
        self.worker.total_progress_changed.connect(self.on_total_progress)
        self.worker.track_progress_changed.connect(self.on_track_progress)
        self.worker.status_changed.connect(self.on_status)
        self.worker.log_message.connect(self.append_log)
        self.worker.finished_summary.connect(self.on_finished)
        self.worker.duplicate_prompt_requested.connect(self.on_duplicate_prompt)
        self.worker.start()

    def on_duplicate_prompt(self, filename: str, response: dict, evt: object):
        dialog = DuplicateResolutionDialog(filename, self)
        dialog.exec_()
        response['action'] = dialog.action
        response['apply_to_all'] = dialog.apply_to_all
        evt.set()

    def cancel_download(self):
        if self.worker and self.worker.isRunning():
            self.cancel_btn.setEnabled(False)
            self.current_progress_bar.setFormat("중단 요청 중 (%p%)")
            self.append_log("다운로드 취소 요청 중...", "WARNING")
            self.worker.cancel()

    def on_total_progress(self, percent: int, detail: str):
        self.total_progress_bar.setValue(percent)
        clean_detail = re.sub(r'\s*\(\d+%\)', '', detail).strip()
        if clean_detail:
            self.total_progress_bar.setFormat(f"전체: {clean_detail} (%p%)")
        else:
            self.total_progress_bar.setFormat("전체 진행: (%p%)")

    def on_track_progress(self, percent: int, detail: str):
        self.current_progress_bar.setValue(percent)
        clean_speed = re.sub(r'^\d+%\s*', '', detail).strip(' ()')
        status = self.current_track_title
        if status and status != "대기 중":
            if clean_speed:
                self.current_progress_bar.setFormat(f"{status} [{clean_speed}] (%p%)")
            else:
                self.current_progress_bar.setFormat(f"{status} (%p%)")
        elif clean_speed:
            self.current_progress_bar.setFormat(f"{clean_speed} (%p%)")
        else:
            self.current_progress_bar.setFormat("다운로드 중 (%p%)")

    def on_status(self, title: str):
        cleaned = re.sub(r'^(분석 중:\s*|다운로드 중:\s*)', '', title).strip()
        if len(cleaned) > 28:
            cleaned = cleaned[:25] + "..."
        self.current_track_title = cleaned
        self.current_progress_bar.setFormat(f"{self.current_track_title} (%p%)")

    def on_finished(self, summary: dict):
        self.download_btn.setEnabled(True)
        self.cancel_btn.setEnabled(False)
        self.total_progress_bar.setValue(100)
        self.total_progress_bar.setFormat("전체 완료: 100%")
        self.current_progress_bar.setValue(100)
        self.current_progress_bar.setFormat("작업 완료: 100%")
        self.current_track_title = "작업 완료"

        summary_msg = (
            f"=== 다운로드 요약 ===\n"
            f"- 요청 수: {summary['total_urls']}\n"
            f"- 성공: {summary['success']}개\n"
            f"- 건너뜀: {summary.get('skipped', 0)}개\n"
            f"- 실패: {summary['failed']}개\n"
            f"- 저장 위치: {self.get_save_dir()}\n"
            f"===================="
        )
        self.append_log(summary_msg, "SUCCESS")
        self.download_finished.emit()

        QtWidgets.QMessageBox.information(
            self,
            "완료",
            f"다운로드 완료\n\n성공: {summary['success']}건\n건너뜀: {summary.get('skipped', 0)}건\n실패: {summary['failed']}건"
        )
