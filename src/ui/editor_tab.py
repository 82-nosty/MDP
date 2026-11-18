import os
from typing import Optional, List, Dict, Any

from PyQt5 import QtCore, QtGui, QtWidgets
from PyQt5.QtCore import Qt

from src.config import DEFAULT_DOWNLOAD_DIR, SUPPORTED_EXTENSIONS
from src.core.settings import SettingsManager
from src.core.tagger import AudioTagManager
from src.core.music_db import MusicDBSearcher
from src.core.image_utils import fetch_url_bytes, process_image_to_jpeg_bytes
from src.ui.dialogs import CandidateSelectionDialog
from src.ui.elided_label import ElidedLabel

class EditorTab(QtWidgets.QWidget):
    def __init__(self, initial_folder: str = DEFAULT_DOWNLOAD_DIR, parent=None):
        super().__init__(parent)
        self.current_folder = initial_folder
        self.current_tag_file: Optional[str] = None
        self.current_cover_bytes: Optional[bytes] = None

        # 변경사항 감지 및 초기화 기준점(Baseline)
        self.baseline_tags: Dict[str, str] = {}
        self.baseline_cover_bytes: Optional[bytes] = None
        self._is_switching_item: bool = False

        self.settings = SettingsManager.get_instance()
        self.init_ui()
        self.refresh_file_list()

    def init_ui(self):
        tab_layout = QtWidgets.QHBoxLayout(self)
        tab_layout.setContentsMargins(4, 4, 4, 4)
        tab_layout.setSpacing(0)

        # QSplitter 핸들을 잡기 쉽게 8px로 설정 및 호버 스타일 적용
        self.splitter = QtWidgets.QSplitter(Qt.Horizontal)
        self.splitter.setHandleWidth(8)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.setStyleSheet("""
            QSplitter::handle:horizontal {
                background-color: #383838;
                border-left: 2px solid #242424;
                border-right: 2px solid #242424;
            }
            QSplitter::handle:horizontal:hover {
                background-color: #007acc;
            }
        """)
        tab_layout.addWidget(self.splitter)

        # -------------------------------------------------------------------
        # [좌측 영역]: 파일 목록
        # -------------------------------------------------------------------
        left_widget = QtWidgets.QWidget()
        left_widget.setMinimumWidth(100)
        left_layout = QtWidgets.QVBoxLayout(left_widget)
        left_layout.setContentsMargins(2, 2, 4, 2)
        left_layout.setSpacing(4)

        folder_bar = QtWidgets.QHBoxLayout()
        folder_bar.setSpacing(4)
        self.editor_folder_label = ElidedLabel("downloads")
        self.editor_folder_label.setStyleSheet("font-weight: bold; font-size: 9pt;")
        folder_bar.addWidget(self.editor_folder_label, 1)

        self.change_folder_btn = QtWidgets.QPushButton("변경")
        self.change_folder_btn.clicked.connect(self.change_editor_folder)
        folder_bar.addWidget(self.change_folder_btn)

        self.refresh_list_btn = QtWidgets.QPushButton("새로고침")
        self.refresh_list_btn.clicked.connect(self.refresh_file_list)
        folder_bar.addWidget(self.refresh_list_btn)
        left_layout.addLayout(folder_bar)

        self.file_list_widget = QtWidgets.QListWidget()
        self.file_list_widget.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.file_list_widget.setTextElideMode(Qt.ElideRight)
        self.file_list_widget.setSizePolicy(QtWidgets.QSizePolicy.Ignored, QtWidgets.QSizePolicy.Expanding)
        self.file_list_widget.setMinimumWidth(80)
        self.file_list_widget.currentItemChanged.connect(self.on_current_item_changed)
        left_layout.addWidget(self.file_list_widget, 1)

        self.file_count_label = QtWidgets.QLabel("0개 파일")
        self.file_count_label.setStyleSheet("color: #888888; font-size: 8pt;")
        left_layout.addWidget(self.file_count_label)

        self.splitter.addWidget(left_widget)

        # -------------------------------------------------------------------
        # [우측 영역]: 상단 커버/버튼 + 중단 메타데이터 + 하단 액션
        # -------------------------------------------------------------------
        right_widget = QtWidgets.QWidget()
        right_widget.setMinimumWidth(260)
        right_layout = QtWidgets.QVBoxLayout(right_widget)
        right_layout.setContentsMargins(4, 2, 2, 2)
        right_layout.setSpacing(6)

        # 1. 상단: 확대된 [앨범 커버 (140x140)] + [1줄 변경/삭제, 2줄 음반정보검색]
        top_box = QtWidgets.QGroupBox("앨범 커버 및 음반 정보")
        top_layout = QtWidgets.QHBoxLayout(top_box)
        top_layout.setContentsMargins(6, 6, 6, 6)
        top_layout.setSpacing(10)

        # 확대된 앨범 커버 (140x140)
        self.cover_preview = QtWidgets.QLabel("커버 없음")
        self.cover_preview.setFixedSize(140, 140)
        self.cover_preview.setAlignment(Qt.AlignCenter)
        self.cover_preview.setStyleSheet("border: 1px solid #484848; background-color: #1a1a1a; color: #777777; font-size: 9pt;")
        top_layout.addWidget(self.cover_preview)

        # 우측: 상단 기술 정보 (포맷, 비트레이트, 길이, 용량, 수정일) + 하단 버튼들
        top_controls = QtWidgets.QVBoxLayout()
        top_controls.setContentsMargins(2, 2, 2, 2)
        top_controls.setSpacing(4)

        # 1. 파일 상세 정보 표시 그리드
        info_grid = QtWidgets.QGridLayout()
        info_grid.setContentsMargins(2, 0, 2, 0)
        info_grid.setHorizontalSpacing(8)
        info_grid.setVerticalSpacing(3)

        lbl_style = "color: #888888; font-size: 8pt;"
        val_style = "color: #dddddd; font-size: 8pt; font-weight: bold;"

        lbl_fmt = QtWidgets.QLabel("포맷:")
        lbl_fmt.setStyleSheet(lbl_style)
        info_grid.addWidget(lbl_fmt, 0, 0)
        self.info_format = QtWidgets.QLabel("-")
        self.info_format.setStyleSheet(val_style)
        info_grid.addWidget(self.info_format, 0, 1)

        lbl_bit = QtWidgets.QLabel("비트레이트:")
        lbl_bit.setStyleSheet(lbl_style)
        info_grid.addWidget(lbl_bit, 0, 2)
        self.info_bitrate = QtWidgets.QLabel("-")
        self.info_bitrate.setStyleSheet(val_style)
        info_grid.addWidget(self.info_bitrate, 0, 3)

        lbl_dur = QtWidgets.QLabel("길이:")
        lbl_dur.setStyleSheet(lbl_style)
        info_grid.addWidget(lbl_dur, 1, 0)
        self.info_duration = QtWidgets.QLabel("-")
        self.info_duration.setStyleSheet(val_style)
        info_grid.addWidget(self.info_duration, 1, 1)

        lbl_sz = QtWidgets.QLabel("용량:")
        lbl_sz.setStyleSheet(lbl_style)
        info_grid.addWidget(lbl_sz, 1, 2)
        self.info_size = QtWidgets.QLabel("-")
        self.info_size.setStyleSheet(val_style)
        info_grid.addWidget(self.info_size, 1, 3)

        lbl_mt = QtWidgets.QLabel("수정 일시:")
        lbl_mt.setStyleSheet(lbl_style)
        info_grid.addWidget(lbl_mt, 2, 0)
        self.info_mtime = QtWidgets.QLabel("-")
        self.info_mtime.setStyleSheet("color: #aaaaaa; font-size: 8pt;")
        info_grid.addWidget(self.info_mtime, 2, 1, 1, 3)

        top_controls.addLayout(info_grid)
        top_controls.addStretch()

        # 2. 하단 컨트롤 버튼 배치
        # 1행: [음반 정보 검색]
        search_btn_row = QtWidgets.QHBoxLayout()
        self.search_db_btn = QtWidgets.QPushButton("음반 정보 검색")
        self.search_db_btn.setFixedHeight(26)
        self.search_db_btn.clicked.connect(self.query_musicbrainz_db)
        search_btn_row.addWidget(self.search_db_btn)
        top_controls.addLayout(search_btn_row)

        # 2행: [커버 변경] [삭제]
        cover_btn_row = QtWidgets.QHBoxLayout()
        cover_btn_row.setSpacing(6)
        self.load_cover_btn = QtWidgets.QPushButton("커버 변경")
        self.load_cover_btn.setFixedHeight(26)
        self.load_cover_btn.clicked.connect(self.browse_local_cover_image)
        cover_btn_row.addWidget(self.load_cover_btn)

        self.remove_cover_btn = QtWidgets.QPushButton("삭제")
        self.remove_cover_btn.setFixedHeight(26)
        self.remove_cover_btn.clicked.connect(self.remove_cover_image)
        cover_btn_row.addWidget(self.remove_cover_btn)
        top_controls.addLayout(cover_btn_row)
        top_layout.addLayout(top_controls, 1)
        right_layout.addWidget(top_box)

        # 2. 중단: [메타데이터] 전폭 입력 폼
        fields_group = QtWidgets.QGroupBox("메타데이터")
        fields_layout = QtWidgets.QGridLayout(fields_group)
        fields_layout.setContentsMargins(6, 6, 6, 6)
        fields_layout.setVerticalSpacing(4)
        fields_layout.setHorizontalSpacing(6)

        fields_layout.addWidget(QtWidgets.QLabel("제목:"), 0, 0)
        self.edit_title = QtWidgets.QLineEdit()
        self.edit_title.textChanged.connect(self.on_field_changed)
        fields_layout.addWidget(self.edit_title, 0, 1)

        fields_layout.addWidget(QtWidgets.QLabel("아티스트:"), 1, 0)
        self.edit_artist = QtWidgets.QLineEdit()
        self.edit_artist.textChanged.connect(self.on_field_changed)
        fields_layout.addWidget(self.edit_artist, 1, 1)

        fields_layout.addWidget(QtWidgets.QLabel("앨범:"), 2, 0)
        self.edit_album = QtWidgets.QLineEdit()
        self.edit_album.textChanged.connect(self.on_field_changed)
        fields_layout.addWidget(self.edit_album, 2, 1)

        fields_layout.addWidget(QtWidgets.QLabel("트랙 번호:"), 3, 0)
        self.edit_track = QtWidgets.QLineEdit()
        self.edit_track.textChanged.connect(self.on_field_changed)
        fields_layout.addWidget(self.edit_track, 3, 1)

        fields_layout.addWidget(QtWidgets.QLabel("연도:"), 4, 0)
        self.edit_year = QtWidgets.QLineEdit()
        self.edit_year.textChanged.connect(self.on_field_changed)
        fields_layout.addWidget(self.edit_year, 4, 1)

        fields_layout.addWidget(QtWidgets.QLabel("장르:"), 5, 0)
        self.edit_genre = QtWidgets.QLineEdit()
        self.edit_genre.textChanged.connect(self.on_field_changed)
        fields_layout.addWidget(self.edit_genre, 5, 1)

        for field in [self.edit_title, self.edit_artist, self.edit_album, self.edit_track, self.edit_year, self.edit_genre]:
            field.setSizePolicy(QtWidgets.QSizePolicy.Ignored, QtWidgets.QSizePolicy.Fixed)
            field.setMinimumWidth(50)

        right_layout.addWidget(fields_group)

        # 3. 하단: [선택 상태] 및 [초기화], [저장]
        action_layout = QtWidgets.QHBoxLayout()
        action_layout.setContentsMargins(2, 2, 2, 2)
        self.editor_status_msg = ElidedLabel("편집할 곡을 선택하세요.")
        self.editor_status_msg.setStyleSheet("color: #88cc88; font-size: 8pt;")
        action_layout.addWidget(self.editor_status_msg, 1)

        self.reset_btn = QtWidgets.QPushButton("초기화")
        self.reset_btn.setFixedSize(65, 26)
        self.reset_btn.setEnabled(False)
        self.reset_btn.clicked.connect(self.reset_current_changes)
        action_layout.addWidget(self.reset_btn)

        self.save_tags_btn = QtWidgets.QPushButton("저장")
        self.save_tags_btn.setFixedSize(65, 26)
        self.save_tags_btn.setEnabled(False)
        self.save_tags_btn.clicked.connect(self.save_current_tags)
        action_layout.addWidget(self.save_tags_btn)

        right_layout.addLayout(action_layout)

        self.splitter.addWidget(right_widget)

        # 스플리터 드래그 영역 잠금 방지 및 초기 비율 설정 (좌: 230px, 우: 400px)
        self.splitter.setCollapsible(0, False)
        self.splitter.setCollapsible(1, False)
        self.splitter.setSizes([230, 400])

    def has_unsaved_changes(self) -> bool:
        """현재 편집 중인 파일에 저장되지 않은 수정사항이 있는지 검사"""
        if not self.current_tag_file:
            return False
        current_tags = {
            'title': self.edit_title.text().strip(),
            'artist': self.edit_artist.text().strip(),
            'album': self.edit_album.text().strip(),
            'track_number': self.edit_track.text().strip(),
            'year': self.edit_year.text().strip(),
            'genre': self.edit_genre.text().strip(),
        }
        tags_changed = (current_tags != self.baseline_tags)
        cover_changed = (self.current_cover_bytes != self.baseline_cover_bytes)
        return tags_changed or cover_changed

    def confirm_save_if_modified(self) -> str:
        """
        저장되지 않은 변경사항이 있을 때 사용자에게 저장 여부를 묻는 팝업.
        반환값:
            'saved': 사용자가 저장을 선택하여 정상 저장됨.
            'discarded': 사용자가 저장 안 함을 선택하여 변경사항이 폐기됨.
            'cancelled': 사용자가 취소를 선택하거나 저장 실패 시 전환 취소.
            'no_changes': 변경사항이 없어 바로 진행 가능.
        """
        if not self.has_unsaved_changes():
            return 'no_changes'

        file_name = os.path.basename(self.current_tag_file or '')
        msg_box = QtWidgets.QMessageBox(self)
        msg_box.setWindowTitle("저장 확인")
        msg_box.setText(f"'{file_name}' 파일에 저장되지 않은 변경사항이 있습니다.\n변경사항을 저장하시겠습니까?")

        save_btn = msg_box.addButton("저장", QtWidgets.QMessageBox.AcceptRole)
        discard_btn = msg_box.addButton("저장 안 함", QtWidgets.QMessageBox.DestructiveRole)
        cancel_btn = msg_box.addButton("취소", QtWidgets.QMessageBox.RejectRole)
        msg_box.setDefaultButton(save_btn)

        msg_box.exec_()
        clicked = msg_box.clickedButton()

        if clicked == save_btn:
            success = self.save_current_tags(show_success_dialog=False)
            return 'saved' if success else 'cancelled'
        elif clicked == discard_btn:
            self.reset_current_changes()
            return 'discarded'
        else:
            return 'cancelled'

    def set_current_folder(self, folder: str):
        self.current_folder = folder
        self.refresh_file_list()

    def change_editor_folder(self):
        if self.has_unsaved_changes():
            decision = self.confirm_save_if_modified()
            if decision == 'cancelled':
                return
        directory = QtWidgets.QFileDialog.getExistingDirectory(self, "음원 폴더 선택", self.current_folder)
        if directory:
            self.set_current_folder(directory)

    def refresh_file_list(self):
        if self.has_unsaved_changes():
            decision = self.confirm_save_if_modified()
            if decision == 'cancelled':
                return
        folder = self.current_folder
        self.editor_folder_label.setText(os.path.basename(folder) or folder)
        self.file_list_widget.clear()

        if not os.path.isdir(folder):
            self.file_count_label.setText("폴더 없음")
            return

        files = [f for f in sorted(os.listdir(folder)) if f.lower().endswith(SUPPORTED_EXTENSIONS)]
        self.file_count_label.setText(f"{len(files)}개 파일")

        for f in files:
            full_path = os.path.join(folder, f)
            ext = os.path.splitext(f)[1].upper()
            item = QtWidgets.QListWidgetItem(f"[{ext[1:]}] {f}")
            item.setData(Qt.UserRole, full_path)
            self.file_list_widget.addItem(item)

        if files:
            self.file_list_widget.setCurrentRow(0)

    def on_current_item_changed(self, current: Optional[QtWidgets.QListWidgetItem], previous: Optional[QtWidgets.QListWidgetItem]):
        if self._is_switching_item:
            return

        if previous is not None and self.has_unsaved_changes():
            decision = self.confirm_save_if_modified()
            if decision == 'cancelled':
                # 취소 선택 시 이전 항목으로 선택을 원복하고 전환 취소
                self._is_switching_item = True
                self.file_list_widget.setCurrentItem(previous)
                self._is_switching_item = False
                return

        if not current:
            self.current_tag_file = None
            self.info_format.setText("-")
            self.info_bitrate.setText("-")
            self.info_duration.setText("-")
            self.info_size.setText("-")
            self.info_mtime.setText("-")
            self.update_action_buttons_state(has_changes=False)
            return

        filepath = current.data(Qt.UserRole)
        self.load_file_to_form(filepath)

    def load_file_to_form(self, filepath: str):
        self.current_tag_file = filepath
        info = AudioTagManager.read_tags(filepath)

        # 상단 파일 기술 정보 갱신
        self.info_format.setText(info.get('format_str', '-'))
        self.info_bitrate.setText(info.get('bitrate_str', '-'))
        self.info_duration.setText(info.get('duration_str', '-'))
        self.info_size.setText(info.get('filesize_str', '-'))
        self.info_mtime.setText(info.get('mtime_str', '-'))

        self.edit_title.blockSignals(True)
        self.edit_artist.blockSignals(True)
        self.edit_album.blockSignals(True)
        self.edit_track.blockSignals(True)
        self.edit_year.blockSignals(True)
        self.edit_genre.blockSignals(True)

        self.edit_title.setText(info.get('title', ''))
        self.edit_artist.setText(info.get('artist', ''))
        self.edit_album.setText(info.get('album', ''))
        self.edit_track.setText(info.get('track_number', ''))
        self.edit_year.setText(info.get('year', ''))
        self.edit_genre.setText(info.get('genre', ''))

        self.edit_title.blockSignals(False)
        self.edit_artist.blockSignals(False)
        self.edit_album.blockSignals(False)
        self.edit_track.blockSignals(False)
        self.edit_year.blockSignals(False)
        self.edit_genre.blockSignals(False)

        self.set_cover_preview(info.get('cover_bytes'))

        # 기준점 갱신 (저장 및 초기화 기준)
        self.set_baseline()
        self.editor_status_msg.setText(f"선택: {os.path.basename(filepath)}")
        self.editor_status_msg.setStyleSheet("color: #cccccc;")

    def set_baseline(self):
        """현재 폼 값들을 기준점(Baseline)으로 설정하고 버튼 비활성화"""
        self.baseline_tags = {
            'title': self.edit_title.text().strip(),
            'artist': self.edit_artist.text().strip(),
            'album': self.edit_album.text().strip(),
            'track_number': self.edit_track.text().strip(),
            'year': self.edit_year.text().strip(),
            'genre': self.edit_genre.text().strip(),
        }
        self.baseline_cover_bytes = self.current_cover_bytes
        self.update_action_buttons_state(has_changes=False)

    def on_field_changed(self):
        """입력 필드 수정 시 변경사항 여부 검사"""
        current_tags = {
            'title': self.edit_title.text().strip(),
            'artist': self.edit_artist.text().strip(),
            'album': self.edit_album.text().strip(),
            'track_number': self.edit_track.text().strip(),
            'year': self.edit_year.text().strip(),
            'genre': self.edit_genre.text().strip(),
        }
        tags_changed = (current_tags != self.baseline_tags)
        cover_changed = (self.current_cover_bytes != self.baseline_cover_bytes)
        has_changes = tags_changed or cover_changed
        self.update_action_buttons_state(has_changes)

    def update_action_buttons_state(self, has_changes: bool):
        """수정사항 존재 시에만 [저장]과 [초기화] 활성화"""
        can_act = has_changes and bool(self.current_tag_file)
        self.save_tags_btn.setEnabled(can_act)
        self.reset_btn.setEnabled(can_act)
        if can_act:
            self.editor_status_msg.setText("수정사항 있음")
            self.editor_status_msg.setStyleSheet("color: #cccc66;")

    def reset_current_changes(self):
        """수정사항을 기준점(최초 로드 또는 마지막 저장 상태)으로 되돌리기"""
        if not self.baseline_tags:
            return

        self.edit_title.setText(self.baseline_tags.get('title', ''))
        self.edit_artist.setText(self.baseline_tags.get('artist', ''))
        self.edit_album.setText(self.baseline_tags.get('album', ''))
        self.edit_track.setText(self.baseline_tags.get('track_number', ''))
        self.edit_year.setText(self.baseline_tags.get('year', ''))
        self.edit_genre.setText(self.baseline_tags.get('genre', ''))

        self.set_cover_preview(self.baseline_cover_bytes)
        self.update_action_buttons_state(has_changes=False)
        self.editor_status_msg.setText("초기화 완료")
        self.editor_status_msg.setStyleSheet("color: #88cc88;")

    def set_cover_preview(self, img_bytes: Optional[bytes]):
        self.current_cover_bytes = img_bytes
        if not img_bytes:
            self.cover_preview.setText("커버 없음")
            self.cover_preview.setPixmap(QtGui.QPixmap())
            return

        try:
            pixmap = QtGui.QPixmap()
            pixmap.loadFromData(img_bytes)
            if not pixmap.isNull():
                scaled = pixmap.scaled(140, 140, Qt.KeepAspectRatio, Qt.SmoothTransformation)
                self.cover_preview.setPixmap(scaled)
            else:
                self.cover_preview.setText("디코딩 실패")
        except Exception:
            self.cover_preview.setText("오류")

    def browse_local_cover_image(self):
        file_path, _ = QtWidgets.QFileDialog.getOpenFileName(
            self,
            "커버 이미지 선택",
            "",
            "이미지 파일 (*.jpg *.jpeg *.png *.webp);;모든 파일 (*.*)"
        )
        if not file_path:
            return

        try:
            with open(file_path, 'rb') as f:
                raw_bytes = f.read()

            crop_square = self.settings.get('crop_square', True)
            max_size = int(self.settings.get('cover_max_size', 600))
            jpeg_bytes = process_image_to_jpeg_bytes(raw_bytes, crop_square=crop_square, max_size=max_size)
            if jpeg_bytes:
                self.set_cover_preview(jpeg_bytes)
                self.on_field_changed()
            else:
                QtWidgets.QMessageBox.warning(self, "경고", "이미지 파일을 처리할 수 없습니다.")
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "오류", f"이미지 로드 오류: {e}")

    def remove_cover_image(self):
        self.set_cover_preview(None)
        self.on_field_changed()

    def query_musicbrainz_db(self):
        if not self.current_tag_file:
            QtWidgets.QMessageBox.information(self, "안내", "목록에서 편집할 곡을 선택하세요.")
            return

        title = self.edit_title.text().strip()
        artist = self.edit_artist.text().strip()

        if not title:
            QtWidgets.QMessageBox.information(self, "안내", "검색할 제목을 입력하세요.")
            return

        self.search_db_btn.setEnabled(False)
        QtWidgets.QApplication.processEvents()

        try:
            provider = self.settings.get('db_provider', 'all')
            candidates = MusicDBSearcher.search(title=title, artist=artist, limit=5, provider=provider)
            if not candidates:
                QtWidgets.QMessageBox.information(self, "안내", f"'{artist} - {title}'에 대한 일치하는 음반 정보를 찾을 수 없습니다.")
                return

            dialog = CandidateSelectionDialog(candidates, parent=self)
            if dialog.exec_() != QtWidgets.QDialog.Accepted or not dialog.selected_candidate:
                return

            chosen_candidate = dialog.selected_candidate

            if chosen_candidate.get('title'):
                self.edit_title.setText(chosen_candidate['title'])
            if chosen_candidate.get('artist'):
                self.edit_artist.setText(chosen_candidate['artist'])
            if chosen_candidate.get('album'):
                self.edit_album.setText(chosen_candidate['album'])
            if chosen_candidate.get('track_number'):
                self.edit_track.setText(chosen_candidate['track_number'])
            if chosen_candidate.get('year'):
                self.edit_year.setText(chosen_candidate['year'])
            if chosen_candidate.get('genre'):
                self.edit_genre.setText(chosen_candidate['genre'])

            cover_url = chosen_candidate.get('cover_url')
            if cover_url:
                QtWidgets.QApplication.processEvents()
                cover_data = fetch_url_bytes(cover_url)
                if cover_data:
                    crop_square = self.settings.get('crop_square', True)
                    max_size = int(self.settings.get('cover_max_size', 600))
                    jpeg_cover = process_image_to_jpeg_bytes(cover_data, crop_square=crop_square, max_size=max_size)
                    if jpeg_cover:
                        self.set_cover_preview(jpeg_cover)

            self.on_field_changed()
            self.editor_status_msg.setText("정보 반영됨 (저장 필요)")
            self.editor_status_msg.setStyleSheet("color: #88cc88; font-weight: bold;")
        finally:
            self.search_db_btn.setEnabled(True)

    def save_current_tags(self, show_success_dialog: bool = True) -> bool:
        if not self.current_tag_file or not os.path.isfile(self.current_tag_file):
            QtWidgets.QMessageBox.warning(self, "경고", "저장할 파일이 없습니다.")
            return False

        tags = {
            'title': self.edit_title.text().strip(),
            'artist': self.edit_artist.text().strip(),
            'album': self.edit_album.text().strip(),
            'track_number': self.edit_track.text().strip(),
            'year': self.edit_year.text().strip(),
            'genre': self.edit_genre.text().strip(),
        }

        id3_ver = self.settings.get('id3_version', '2.3')
        success = AudioTagManager.write_tags(self.current_tag_file, tags, self.current_cover_bytes, id3_version=id3_ver)
        if success:
            self.set_baseline()
            self.editor_status_msg.setText(f"저장 완료: {os.path.basename(self.current_tag_file)}")
            self.editor_status_msg.setStyleSheet("color: #88cc88; font-weight: bold;")
            if show_success_dialog:
                QtWidgets.QMessageBox.information(self, "완료", "저장되었습니다.")
            return True
        else:
            self.editor_status_msg.setText("저장 실패")
            self.editor_status_msg.setStyleSheet("color: #cc6666; font-weight: bold;")
            QtWidgets.QMessageBox.critical(self, "오류", "태그 저장 중 오류가 발생했습니다.")
            return False
