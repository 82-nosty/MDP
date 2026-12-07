import os
from typing import Optional, List, Dict, Any

from PyQt5 import QtCore, QtGui, QtWidgets
from PyQt5.QtCore import Qt, QUrl
from PyQt5.QtMultimedia import QMediaPlayer, QMediaContent

from src.config import DEFAULT_DOWNLOAD_DIR, SUPPORTED_EXTENSIONS
from src.core.settings import SettingsManager
from src.core.tagger import AudioTagManager
from src.core.music_db import MusicDBSearcher
from src.core.image_utils import fetch_url_bytes, process_image_to_jpeg_bytes, sanitize_filename
from src.ui.dialogs import CandidateSelectionDialog
from src.ui.elided_label import ElidedLabel, MarqueeLabel

class EditorTab(QtWidgets.QWidget):
    def __init__(self, initial_folder: str = DEFAULT_DOWNLOAD_DIR, parent=None):
        super().__init__(parent)
        self.current_folder = initial_folder
        self.current_tag_file: Optional[str] = None
        self.current_playlist_folder: Optional[str] = None
        self.current_playlist_files: List[str] = []
        self.current_cover_bytes: Optional[bytes] = None

        # 변경사항 감지 및 초기화 기준점(Baseline)
        self.baseline_tags: Dict[str, str] = {}
        self.baseline_cover_bytes: Optional[bytes] = None
        self._is_switching_item: bool = False
        self._is_seeking: bool = False

        self.player = QMediaPlayer(self)
        self.player.positionChanged.connect(self.on_player_position_changed)
        self.player.durationChanged.connect(self.on_player_duration_changed)
        self.player.stateChanged.connect(self.on_player_state_changed)
        self.player.error.connect(self.on_player_error)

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
        self.file_list_widget.setToolTip("곡을 선택한 뒤 Delete 키를 눌러 삭제할 수 있습니다.")
        self.file_list_widget.currentItemChanged.connect(self.on_current_item_changed)
        self.file_list_widget.installEventFilter(self)
        left_layout.addWidget(self.file_list_widget, 1)

        self.file_count_label = QtWidgets.QLabel("0개 파일 (Del: 삭제)")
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

        # 우측: 상단 기술 정보 (포맷, 비트레이트, 길이, 용량, 수정일) + 파일명/미니플레이어 + 하단 버튼들
        top_controls = QtWidgets.QVBoxLayout()
        top_controls.setContentsMargins(2, 0, 2, 0)
        top_controls.setSpacing(3)

        # 1. 파일 상세 정보 표시 그리드
        info_grid = QtWidgets.QGridLayout()
        info_grid.setContentsMargins(2, 0, 2, 0)
        info_grid.setHorizontalSpacing(8)
        info_grid.setVerticalSpacing(2)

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

        # 1-B. 현재 파일 이름 (전광판) + [변경] 버튼
        file_row = QtWidgets.QHBoxLayout()
        file_row.setContentsMargins(2, 1, 0, 1)
        file_row.setSpacing(4)
        self.filename_marquee = MarqueeLabel("-")
        self.filename_marquee.setFixedHeight(20)
        self.filename_marquee.setStyleSheet("color: #ffffff; font-size: 8.5pt; font-weight: bold;")
        file_row.addWidget(self.filename_marquee, 1)

        self.rename_file_btn = QtWidgets.QPushButton("변경")
        self.rename_file_btn.setFixedSize(44, 21)
        self.rename_file_btn.setEnabled(False)
        self.rename_file_btn.setToolTip("현재 선택된 음원 파일의 이름을 변경합니다.")
        self.rename_file_btn.clicked.connect(self.rename_current_file)
        file_row.addWidget(self.rename_file_btn)
        top_controls.addLayout(file_row)

        # 1-C. 한 줄 초 미니 플레이어: [▶/⏸] [타임라인] [시간]
        player_row = QtWidgets.QHBoxLayout()
        player_row.setContentsMargins(0, 0, 0, 1)
        player_row.setSpacing(5)
        self.play_btn = QtWidgets.QPushButton("▶")
        self.play_btn.setFixedSize(26, 20)
        self.play_btn.setEnabled(False)
        self.play_btn.setStyleSheet("font-size: 8pt; padding: 0px;")
        self.play_btn.clicked.connect(self.toggle_playback)
        player_row.addWidget(self.play_btn)

        self.seek_slider = QtWidgets.QSlider(Qt.Horizontal)
        self.seek_slider.setFixedHeight(16)
        self.seek_slider.setEnabled(False)
        self.seek_slider.setRange(0, 0)
        self.seek_slider.setStyleSheet("""
            QSlider::groove:horizontal { height: 4px; background: #3a3a3a; border-radius: 2px; }
            QSlider::sub-page:horizontal { background: #007acc; border-radius: 2px; }
            QSlider::handle:horizontal { background: #e0e0e0; width: 10px; height: 10px; margin: -3px 0; border-radius: 5px; }
        """)
        self.seek_slider.sliderPressed.connect(self.on_slider_pressed)
        self.seek_slider.sliderReleased.connect(self.on_slider_released)
        self.seek_slider.sliderMoved.connect(self.on_slider_moved)
        player_row.addWidget(self.seek_slider, 1)

        self.player_time_label = QtWidgets.QLabel("0:00")
        self.player_time_label.setStyleSheet("color: #999999; font-size: 8pt;")
        player_row.addWidget(self.player_time_label)
        top_controls.addLayout(player_row)

        # 2. 하단 컨트롤 버튼 배치
        # 1행: [음반 정보 검색]
        search_btn_row = QtWidgets.QHBoxLayout()
        self.search_db_btn = QtWidgets.QPushButton("음반 정보 검색")
        self.search_db_btn.setFixedHeight(23)
        self.search_db_btn.clicked.connect(self.query_musicbrainz_db)
        search_btn_row.addWidget(self.search_db_btn)
        top_controls.addLayout(search_btn_row)

        # 2행: [커버 변경] [삭제]
        cover_btn_row = QtWidgets.QHBoxLayout()
        cover_btn_row.setSpacing(6)
        self.load_cover_btn = QtWidgets.QPushButton("커버 변경")
        self.load_cover_btn.setFixedHeight(23)
        self.load_cover_btn.clicked.connect(self.browse_local_cover_image)
        cover_btn_row.addWidget(self.load_cover_btn)

        self.remove_cover_btn = QtWidgets.QPushButton("삭제")
        self.remove_cover_btn.setFixedHeight(23)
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
        """현재 편집 중인 파일 또는 폴더에 저장되지 않은 수정사항이 있는지 검사"""
        if not self.current_tag_file and not self.current_playlist_folder:
            return False
        if self.current_playlist_folder:
            current_tags = {
                'artist': self.edit_artist.text().strip(),
                'album': self.edit_album.text().strip(),
                'year': self.edit_year.text().strip(),
                'genre': self.edit_genre.text().strip(),
            }
        else:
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

        target_name = os.path.basename(self.current_tag_file or self.current_playlist_folder or '')
        msg_box = QtWidgets.QMessageBox(self)
        msg_box.setWindowTitle("저장 확인")
        msg_box.setText(f"'{target_name}'에 저장되지 않은 변경사항이 있습니다.\n변경사항을 저장하시겠습니까?")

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

        root_files = []
        subfolders: Dict[str, List[tuple]] = {}
        total_files = 0

        for root, dirs, filenames in os.walk(folder):
            dirs.sort(key=str.lower)
            rel_dir = os.path.relpath(root, folder)
            matched = [fname for fname in sorted(filenames, key=str.lower) if fname.lower().endswith(SUPPORTED_EXTENSIONS)]
            if not matched:
                continue
            total_files += len(matched)
            if rel_dir == '.':
                for fname in matched:
                    root_files.append((fname, os.path.join(root, fname)))
            else:
                rel_prefix = rel_dir.replace('\\', '/')
                subfolders[rel_prefix] = [(fname, os.path.join(root, fname), root) for fname in matched]

        self.file_count_label.setText(f"{total_files}개 파일 (Del: 삭제)")

        for fname, full_path in root_files:
            ext = os.path.splitext(fname)[1].upper()
            item = QtWidgets.QListWidgetItem(f"[{ext[1:]}] {fname}")
            item.setData(Qt.UserRole, full_path)
            item.setData(Qt.UserRole + 1, 'file')
            item.setToolTip(full_path)
            self.file_list_widget.addItem(item)

        bold_font = QtGui.QFont()
        bold_font.setBold(True)
        for rel_prefix in sorted(subfolders.keys(), key=str.lower):
            items_in_sub = subfolders[rel_prefix]
            sub_dir_path = items_in_sub[0][2]
            sub_paths = [p for _, p, _ in items_in_sub]

            folder_item = QtWidgets.QListWidgetItem(f"[폴더] {rel_prefix} ({len(items_in_sub)}곡)")
            folder_item.setFont(bold_font)
            folder_item.setForeground(QtGui.QColor("#7ec8ff"))
            folder_item.setBackground(QtGui.QColor("#2a2f36"))
            folder_item.setData(Qt.UserRole, sub_dir_path)
            folder_item.setData(Qt.UserRole + 1, 'folder')
            folder_item.setData(Qt.UserRole + 2, sub_paths)
            folder_item.setToolTip(f"폴더 일괄 편집: {sub_dir_path}")
            self.file_list_widget.addItem(folder_item)

            for fname, full_path, _ in items_in_sub:
                item = QtWidgets.QListWidgetItem(f" └ {fname}")
                item.setData(Qt.UserRole, full_path)
                item.setData(Qt.UserRole + 1, 'file')
                item.setToolTip(full_path)
                self.file_list_widget.addItem(item)

        if self.file_list_widget.count() > 0:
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
            self.clear_editor_form()
            return

        item_type = current.data(Qt.UserRole + 1) or 'file'
        if item_type == 'folder':
            self.load_folder_to_form(current.data(Qt.UserRole), current.data(Qt.UserRole + 2) or [])
        else:
            self.load_file_to_form(current.data(Qt.UserRole))

    def stop_player(self):
        """미니 플레이어 정지 및 파일 핸들 해제 (삭제/이름변경/저장 시 잠금 방지)"""
        try:
            self.player.stop()
            self.player.setMedia(QMediaContent())
        except Exception:
            pass
        self.play_btn.setText("▶")
        self.seek_slider.setValue(0)
        self.seek_slider.setRange(0, 0)
        self.player_time_label.setText("0:00")

    def toggle_playback(self):
        if not self.current_tag_file or not os.path.isfile(self.current_tag_file):
            return
        if self.player.state() == QMediaPlayer.PlayingState:
            self.player.pause()
        else:
            if self.player.media().isNull():
                self.player.setMedia(QMediaContent(QUrl.fromLocalFile(self.current_tag_file)))
            self.player.play()

    def on_player_state_changed(self, state):
        if state == QMediaPlayer.PlayingState:
            self.play_btn.setText("⏸")
        else:
            self.play_btn.setText("▶")

    def on_player_error(self, error):
        if error != QMediaPlayer.NoError:
            self.play_btn.setText("▶")
            self.editor_status_msg.setText(f"재생 오류: {self.player.errorString() or '지원되지 않는 오디오 형식'}")
            self.editor_status_msg.setStyleSheet("color: #cc6666;")

    def on_player_duration_changed(self, duration_ms: int):
        self.seek_slider.setRange(0, max(0, duration_ms))
        self.seek_slider.setEnabled(duration_ms > 0)

    def on_player_position_changed(self, pos_ms: int):
        if not self._is_seeking:
            self.seek_slider.setValue(pos_ms)
        sec = max(0, pos_ms // 1000)
        self.player_time_label.setText(f"{sec // 60}:{sec % 60:02d}")

    def on_slider_pressed(self):
        self._is_seeking = True

    def on_slider_released(self):
        self._is_seeking = False
        self.player.setPosition(self.seek_slider.value())

    def on_slider_moved(self, pos_ms: int):
        sec = max(0, pos_ms // 1000)
        self.player_time_label.setText(f"{sec // 60}:{sec % 60:02d}")

    def rename_current_file(self):
        """현재 선택된 음원 파일 또는 폴더의 이름을 변경하고 리스트/UI 동기화"""
        current = self.file_list_widget.currentItem()
        if not current:
            return

        if self.current_playlist_folder and not self.current_tag_file:
            old_dir = self.current_playlist_folder
            parent_dir = os.path.dirname(old_dir)
            old_name = os.path.basename(old_dir)
            new_name, ok = QtWidgets.QInputDialog.getText(
                self, "폴더 이름 변경", "새 폴더 이름:", QtWidgets.QLineEdit.Normal, old_name
            )
            if not ok:
                return
            cleaned = sanitize_filename(new_name.strip())
            if not cleaned or cleaned == old_name:
                return
            new_dir = os.path.join(parent_dir, cleaned)
            if os.path.exists(new_dir):
                QtWidgets.QMessageBox.warning(self, "경고", f"동일한 이름의 폴더가 이미 존재합니다:\n{cleaned}")
                return
            self.stop_player()
            try:
                os.rename(old_dir, new_dir)
            except Exception as e:
                QtWidgets.QMessageBox.critical(self, "오류", f"폴더 이름을 변경할 수 없습니다:\n{e}")
                return
            self.current_playlist_folder = new_dir
            self.refresh_file_list()
            self.editor_status_msg.setText(f"폴더명 변경: {cleaned}")
            self.editor_status_msg.setStyleSheet("color: #88cc88;")
            return

        if not self.current_tag_file or not os.path.isfile(self.current_tag_file):
            return

        old_path = self.current_tag_file
        folder = os.path.dirname(old_path)
        old_name = os.path.basename(old_path)
        old_stem, ext = os.path.splitext(old_name)

        new_stem, ok = QtWidgets.QInputDialog.getText(
            self, "파일 이름 변경", "새 파일 이름 (확장자 제외):", QtWidgets.QLineEdit.Normal, old_stem
        )
        if not ok:
            return

        cleaned_stem = sanitize_filename(new_stem.strip())
        if not cleaned_stem or cleaned_stem == old_stem:
            return

        new_name = f"{cleaned_stem}{ext}"
        new_path = os.path.join(folder, new_name)
        if os.path.exists(new_path):
            QtWidgets.QMessageBox.warning(self, "경고", f"동일한 이름의 파일이 이미 존재합니다:\n{new_name}")
            return

        self.stop_player()
        try:
            os.rename(old_path, new_path)
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "오류", f"파일 이름을 변경할 수 없습니다:\n{e}")
            return

        self.current_tag_file = new_path
        is_sub = os.path.normpath(folder) != os.path.normpath(self.current_folder)
        current.setText(f" └ {new_name}" if is_sub else f"[{ext[1:].upper()}] {new_name}")
        current.setData(Qt.UserRole, new_path)
        current.setToolTip(new_path)
        self.filename_marquee.setText(new_name)
        self.editor_status_msg.setText(f"파일명 변경: {new_name}")
        self.editor_status_msg.setStyleSheet("color: #88cc88;")

    def clear_editor_form(self):
        """선택된 파일이 없을 때 기술 정보, 입력 필드, 커버 미리보기를 초기 상태로 비움"""
        self.stop_player()
        self.current_tag_file = None
        self.current_playlist_folder = None
        self.current_playlist_files = []
        self.filename_marquee.setText("-")
        self.rename_file_btn.setEnabled(False)
        self.play_btn.setEnabled(False)
        self.seek_slider.setEnabled(False)
        self.info_format.setText("-")
        self.info_bitrate.setText("-")
        self.info_duration.setText("-")
        self.info_size.setText("-")
        self.info_mtime.setText("-")

        self.edit_title.setEnabled(True)
        self.edit_track.setEnabled(True)
        for field in (self.edit_title, self.edit_artist, self.edit_album,
                      self.edit_track, self.edit_year, self.edit_genre):
            field.blockSignals(True)
            field.clear()
            field.setPlaceholderText("")
            field.blockSignals(False)

        self.set_cover_preview(None)
        self.baseline_tags = {}
        self.baseline_cover_bytes = None
        self.update_action_buttons_state(has_changes=False)
        self.editor_status_msg.setText("편집할 곡을 선택하세요.")
        self.editor_status_msg.setStyleSheet("color: #88cc88;")

    def eventFilter(self, obj, event):
        if obj is self.file_list_widget and event.type() == QtCore.QEvent.KeyPress:
            if event.key() == Qt.Key_Delete:
                self.delete_selected_file()
                return True
        return super().eventFilter(obj, event)

    def delete_selected_file(self):
        """리스트에서 현재 선택된 음원 파일(또는 폴더)을 사용자 확인 후 디스크에서 삭제"""
        current = self.file_list_widget.currentItem()
        if not current:
            return

        item_type = current.data(Qt.UserRole + 1) or 'file'
        if item_type == 'folder':
            folder_path = current.data(Qt.UserRole)
            file_paths = current.data(Qt.UserRole + 2) or []
            if not folder_path:
                return
            folder_name = os.path.basename(folder_path)
            msg_box = QtWidgets.QMessageBox(self)
            msg_box.setWindowTitle("폴더 삭제 확인")
            msg_box.setIcon(QtWidgets.QMessageBox.Question)
            msg_box.setText(
                f"'{folder_name}' 폴더와 내부 음원 {len(file_paths)}곡을 삭제하시겠습니까?\n"
                f"삭제된 파일은 복구할 수 없습니다."
            )
            delete_btn = msg_box.addButton("삭제", QtWidgets.QMessageBox.DestructiveRole)
            cancel_btn = msg_box.addButton("취소", QtWidgets.QMessageBox.RejectRole)
            msg_box.setDefaultButton(cancel_btn)
            msg_box.exec_()
            if msg_box.clickedButton() != delete_btn:
                return
            self.stop_player()
            import shutil
            try:
                if os.path.isdir(folder_path):
                    shutil.rmtree(folder_path)
            except Exception as e:
                QtWidgets.QMessageBox.critical(self, "삭제 오류", f"폴더를 삭제할 수 없습니다:\n{e}")
                return
            self.current_playlist_folder = None
            self.current_playlist_files = []
            self.refresh_file_list()
            self.editor_status_msg.setText(f"폴더 삭제 완료: {folder_name}")
            self.editor_status_msg.setStyleSheet("color: #cccc66;")
            return

        filepath = current.data(Qt.UserRole)
        if not filepath:
            return

        filename = os.path.basename(filepath)
        msg_box = QtWidgets.QMessageBox(self)
        msg_box.setWindowTitle("곡 삭제 확인")
        msg_box.setIcon(QtWidgets.QMessageBox.Question)
        msg_box.setText(f"'{filename}' 곡을 삭제하시겠습니까?\n삭제된 파일은 복구할 수 없습니다.")
        delete_btn = msg_box.addButton("삭제", QtWidgets.QMessageBox.DestructiveRole)
        cancel_btn = msg_box.addButton("취소", QtWidgets.QMessageBox.RejectRole)
        msg_box.setDefaultButton(cancel_btn)
        msg_box.exec_()

        if msg_box.clickedButton() != delete_btn:
            return

        self.stop_player()
        if os.path.exists(filepath):
            try:
                os.remove(filepath)
            except Exception as e:
                QtWidgets.QMessageBox.critical(self, "삭제 오류", f"파일을 삭제할 수 없습니다:\n{e}")
                return

        row = self.file_list_widget.row(current)
        self._is_switching_item = True
        try:
            self.file_list_widget.takeItem(row)
            remaining_files = sum(
                1 for i in range(self.file_list_widget.count())
                if (self.file_list_widget.item(i).data(Qt.UserRole + 1) or 'file') == 'file'
            )
            remaining = self.file_list_widget.count()
            self.file_count_label.setText(f"{remaining_files}개 파일 (Del: 삭제)")

            if remaining > 0:
                next_row = min(row, remaining - 1)
                self.file_list_widget.setCurrentRow(next_row)
                next_item = self.file_list_widget.item(next_row)
                if next_item:
                    if (next_item.data(Qt.UserRole + 1) or 'file') == 'folder':
                        self.load_folder_to_form(next_item.data(Qt.UserRole), next_item.data(Qt.UserRole + 2) or [])
                    else:
                        self.load_file_to_form(next_item.data(Qt.UserRole))
            else:
                self.clear_editor_form()
        finally:
            self._is_switching_item = False

        self.editor_status_msg.setText(f"삭제 완료: {filename}")
        self.editor_status_msg.setStyleSheet("color: #cccc66;")

    def load_folder_to_form(self, folder_path: str, file_paths: List[str]):
        """폴더 헤더 선택 시 우측 폼을 플레이리스트 일괄 정보/커버 편집 모드로 전환"""
        self.stop_player()
        self.current_tag_file = None
        self.current_playlist_folder = folder_path
        self.current_playlist_files = [p for p in file_paths if os.path.isfile(p)]

        folder_name = os.path.basename(folder_path) or folder_path
        self.filename_marquee.setText(f"[폴더] {folder_name} ({len(self.current_playlist_files)}곡)")
        self.rename_file_btn.setEnabled(True)
        self.play_btn.setEnabled(False)
        self.seek_slider.setEnabled(False)

        total_bytes = 0
        common_vals: Dict[str, Optional[str]] = {'artist': None, 'album': None, 'year': None, 'genre': None}
        first_cover: Optional[bytes] = None
        for idx, p in enumerate(self.current_playlist_files):
            try:
                total_bytes += os.path.getsize(p)
            except Exception:
                pass
            info = AudioTagManager.read_tags(p)
            if idx == 0:
                for k in common_vals:
                    common_vals[k] = info.get(k, '')
                first_cover = info.get('cover_bytes')
            else:
                for k in common_vals:
                    if common_vals[k] != info.get(k, ''):
                        common_vals[k] = None
                if first_cover is None and info.get('cover_bytes'):
                    first_cover = info.get('cover_bytes')

        size_mb = total_bytes / (1024 * 1024)
        self.info_format.setText("폴더 일괄")
        self.info_bitrate.setText("-")
        self.info_duration.setText(f"{len(self.current_playlist_files)}곡")
        self.info_size.setText(f"{size_mb:.1f} MB")
        self.info_mtime.setText("-")

        self.edit_title.setEnabled(False)
        self.edit_track.setEnabled(False)
        self.edit_title.blockSignals(True)
        self.edit_track.blockSignals(True)
        self.edit_title.clear()
        self.edit_track.clear()
        self.edit_title.setPlaceholderText("폴더 일괄 편집 시 개별 제목 유지")
        self.edit_track.setPlaceholderText("폴더 일괄 편집 시 트랙 번호 유지")
        self.edit_title.blockSignals(False)
        self.edit_track.blockSignals(False)

        for field, key in ((self.edit_artist, 'artist'), (self.edit_album, 'album'),
                           (self.edit_year, 'year'), (self.edit_genre, 'genre')):
            field.blockSignals(True)
            val = common_vals.get(key)
            if val is not None:
                field.setText(val)
                field.setPlaceholderText("")
            else:
                field.clear()
                field.setPlaceholderText("여러 값 (입력 시 일괄 적용)")
            field.blockSignals(False)

        self.set_cover_preview(first_cover)
        self.set_baseline()
        self.editor_status_msg.setText(f"폴더 일괄 편집: {folder_name} ({len(self.current_playlist_files)}곡)")
        self.editor_status_msg.setStyleSheet("color: #7ec8ff;")

    def load_file_to_form(self, filepath: str):
        self.stop_player()
        self.current_playlist_folder = None
        self.current_playlist_files = []
        self.current_tag_file = filepath
        info = AudioTagManager.read_tags(filepath)

        self.edit_title.setEnabled(True)
        self.edit_track.setEnabled(True)
        for field in (self.edit_title, self.edit_artist, self.edit_album,
                      self.edit_track, self.edit_year, self.edit_genre):
            field.setPlaceholderText("")

        self.filename_marquee.setText(os.path.basename(filepath))
        self.rename_file_btn.setEnabled(True)
        self.play_btn.setEnabled(True)
        self.seek_slider.setEnabled(False)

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
        if self.current_playlist_folder:
            self.baseline_tags = {
                'artist': self.edit_artist.text().strip(),
                'album': self.edit_album.text().strip(),
                'year': self.edit_year.text().strip(),
                'genre': self.edit_genre.text().strip(),
            }
        else:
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
        if self.current_playlist_folder:
            current_tags = {
                'artist': self.edit_artist.text().strip(),
                'album': self.edit_album.text().strip(),
                'year': self.edit_year.text().strip(),
                'genre': self.edit_genre.text().strip(),
            }
        else:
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
        can_act = has_changes and bool(self.current_tag_file or self.current_playlist_folder)
        self.save_tags_btn.setEnabled(can_act)
        self.reset_btn.setEnabled(can_act)
        if can_act:
            self.editor_status_msg.setText("수정사항 있음")
            self.editor_status_msg.setStyleSheet("color: #cccc66;")

    def reset_current_changes(self):
        """수정사항을 기준점(최초 로드 또는 마지막 저장 상태)으로 되돌리기"""
        if not self.baseline_tags:
            return

        if not self.current_playlist_folder:
            self.edit_title.setText(self.baseline_tags.get('title', ''))
            self.edit_track.setText(self.baseline_tags.get('track_number', ''))
        self.edit_artist.setText(self.baseline_tags.get('artist', ''))
        self.edit_album.setText(self.baseline_tags.get('album', ''))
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
        is_folder_mode = bool(self.current_playlist_folder and not self.current_tag_file)
        if not self.current_tag_file and not is_folder_mode:
            QtWidgets.QMessageBox.information(self, "안내", "목록에서 편집할 곡 또는 폴더를 선택하세요.")
            return

        if is_folder_mode:
            title = self.edit_album.text().strip() or os.path.basename(self.current_playlist_folder or '')
            artist = self.edit_artist.text().strip()
            if not title and self.current_playlist_files:
                first_info = AudioTagManager.read_tags(self.current_playlist_files[0])
                title = first_info.get('album') or first_info.get('title') or ''
                artist = artist or first_info.get('artist') or ''
        else:
            title = self.edit_title.text().strip()
            artist = self.edit_artist.text().strip()

        if not title:
            QtWidgets.QMessageBox.information(self, "안내", "검색할 제목을 입력하세요.")
            return

        self.search_db_btn.setEnabled(False)
        QtWidgets.QApplication.processEvents()

        try:
            provider = self.settings.get('db_provider', 'all')
            candidates = MusicDBSearcher.search_with_ai_fallback(title=title, artist=artist, limit=5, provider=provider)
            if not candidates:
                QtWidgets.QMessageBox.information(self, "안내", f"'{artist} - {title}'에 대한 일치하는 음반 정보를 찾을 수 없습니다.")
                return

            dialog = CandidateSelectionDialog(candidates, parent=self)
            if dialog.exec_() != QtWidgets.QDialog.Accepted or not dialog.selected_candidate:
                return

            chosen_candidate = dialog.selected_candidate

            if not is_folder_mode:
                if chosen_candidate.get('title'):
                    self.edit_title.setText(chosen_candidate['title'])
                if chosen_candidate.get('track_number'):
                    self.edit_track.setText(chosen_candidate['track_number'])
            if chosen_candidate.get('artist'):
                self.edit_artist.setText(chosen_candidate['artist'])
            if chosen_candidate.get('album'):
                self.edit_album.setText(chosen_candidate['album'])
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
        if self.current_playlist_folder and not self.current_tag_file:
            if not self.current_playlist_files:
                QtWidgets.QMessageBox.warning(self, "경고", "일괄 저장할 파일이 없습니다.")
                return False
            self.stop_player()
            id3_ver = self.settings.get('id3_version', '2.3')
            new_vals = {
                'artist': self.edit_artist.text().strip(),
                'album': self.edit_album.text().strip(),
                'year': self.edit_year.text().strip(),
                'genre': self.edit_genre.text().strip(),
            }
            changed_keys = [k for k, v in new_vals.items() if v != self.baseline_tags.get(k, '')]
            cover_changed = (self.current_cover_bytes != self.baseline_cover_bytes)

            ok_count = 0
            fail_count = 0
            for path in self.current_playlist_files:
                if not os.path.isfile(path):
                    continue
                cur_info = AudioTagManager.read_tags(path)
                merged_tags = {
                    'title': cur_info.get('title', ''),
                    'artist': new_vals['artist'] if 'artist' in changed_keys else cur_info.get('artist', ''),
                    'album': new_vals['album'] if 'album' in changed_keys else cur_info.get('album', ''),
                    'track_number': cur_info.get('track_number', ''),
                    'year': new_vals['year'] if 'year' in changed_keys else cur_info.get('year', ''),
                    'genre': new_vals['genre'] if 'genre' in changed_keys else cur_info.get('genre', ''),
                }
                cover_to_write = self.current_cover_bytes if cover_changed else cur_info.get('cover_bytes')
                if AudioTagManager.write_tags(path, merged_tags, cover_to_write, id3_version=id3_ver):
                    ok_count += 1
                else:
                    fail_count += 1

            self.set_baseline()
            if fail_count == 0:
                self.editor_status_msg.setText(f"폴더 일괄 저장 완료 ({ok_count}곡)")
                self.editor_status_msg.setStyleSheet("color: #88cc88; font-weight: bold;")
                if show_success_dialog:
                    QtWidgets.QMessageBox.information(self, "완료", f"폴더 내 {ok_count}곡에 일괄 저장되었습니다.")
                return True
            else:
                self.editor_status_msg.setText(f"일괄 저장 일부 실패 (성공 {ok_count}, 실패 {fail_count})")
                self.editor_status_msg.setStyleSheet("color: #cc6666; font-weight: bold;")
                QtWidgets.QMessageBox.warning(self, "주의", f"성공 {ok_count}곡, 실패 {fail_count}곡")
                return False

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

        self.stop_player()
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
