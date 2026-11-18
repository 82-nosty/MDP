import os
from PyQt5 import QtWidgets
from PyQt5.QtCore import pyqtSignal

from src.core.settings import SettingsManager, PROFILES

class SettingsTab(QtWidgets.QWidget):
    settings_saved = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.settings = SettingsManager.get_instance()
        self.init_ui()
        self.load_values()

    def init_ui(self):
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)

        # 1. 프로필
        profile_group = QtWidgets.QGroupBox("최적화 프로필")
        profile_layout = QtWidgets.QHBoxLayout(profile_group)
        profile_layout.setContentsMargins(8, 6, 8, 6)

        profile_layout.addWidget(QtWidgets.QLabel("프로필:"))
        self.profile_combo = QtWidgets.QComboBox()
        for key, p in PROFILES.items():
            self.profile_combo.addItem(p['name'], key)
        self.profile_combo.addItem("사용자 지정", "custom")
        self.profile_combo.currentIndexChanged.connect(self.on_profile_changed)
        profile_layout.addWidget(self.profile_combo, 1)

        layout.addWidget(profile_group)

        # 2. 오디오 및 태그 설정
        audio_group = QtWidgets.QGroupBox("오디오 및 메타데이터 설정")
        audio_layout = QtWidgets.QGridLayout(audio_group)
        audio_layout.setVerticalSpacing(6)
        audio_layout.setHorizontalSpacing(8)

        # 기본 포맷
        audio_layout.addWidget(QtWidgets.QLabel("기본 포맷:"), 0, 0)
        self.format_combo = QtWidgets.QComboBox()
        self.format_combo.addItem("M4A", "m4a")
        self.format_combo.addItem("MP3", "mp3")
        self.format_combo.addItem("FLAC", "flac")
        self.format_combo.addItem("OPUS", "opus")
        audio_layout.addWidget(self.format_combo, 0, 1)

        # 오디오 품질
        audio_layout.addWidget(QtWidgets.QLabel("음질:"), 1, 0)
        self.quality_combo = QtWidgets.QComboBox()
        self.quality_combo.addItem("최고 품질 (VBR 0)", "0")
        self.quality_combo.addItem("320 kbps (CBR 고정)", "320")
        self.quality_combo.addItem("256 kbps (CBR 고정)", "256")
        self.quality_combo.addItem("192 kbps (CBR 고정 - 구형 기기 권장)", "192")
        self.quality_combo.addItem("128 kbps (CBR 고정)", "128")
        audio_layout.addWidget(self.quality_combo, 1, 1)

        # ID3 버전
        audio_layout.addWidget(QtWidgets.QLabel("ID3 태그 규격:"), 2, 0)
        self.id3_combo = QtWidgets.QComboBox()
        self.id3_combo.addItem("ID3v2.3", "2.3")
        self.id3_combo.addItem("ID3v2.4", "2.4")
        audio_layout.addWidget(self.id3_combo, 2, 1)

        # 커버 크롭
        audio_layout.addWidget(QtWidgets.QLabel("커버 비율:"), 3, 0)
        self.crop_combo = QtWidgets.QComboBox()
        self.crop_combo.addItem("1:1 정사각형", True)
        self.crop_combo.addItem("원본 비율", False)
        audio_layout.addWidget(self.crop_combo, 3, 1)

        # 커버 해상도
        audio_layout.addWidget(QtWidgets.QLabel("커버 최대 크기:"), 4, 0)
        self.cover_size_combo = QtWidgets.QComboBox()
        self.cover_size_combo.addItem("300 x 300 (소형/QVGA 화면)", 300)
        self.cover_size_combo.addItem("500 x 500 (아이팟/컬러 MP3)", 500)
        self.cover_size_combo.addItem("600 x 600", 600)
        self.cover_size_combo.addItem("1000 x 1000 (스마트폰)", 1000)
        self.cover_size_combo.addItem("원본 해상도", 0)
        self.cover_size_combo.addItem("앨범 커버 미포함 (흑백/저사양 기기)", -1)
        audio_layout.addWidget(self.cover_size_combo, 4, 1)

        layout.addWidget(audio_group)

        # 3. 외부 도구 및 DB 설정
        ext_group = QtWidgets.QGroupBox("외부 서비스 및 도구")
        ext_layout = QtWidgets.QGridLayout(ext_group)
        ext_layout.setVerticalSpacing(6)
        ext_layout.setHorizontalSpacing(8)

        # DB 검색 엔진
        ext_layout.addWidget(QtWidgets.QLabel("음반 DB 검색:"), 0, 0)
        self.db_combo = QtWidgets.QComboBox()
        self.db_combo.addItem("MusicBrainz + Apple Music", "all")
        self.db_combo.addItem("MusicBrainz", "musicbrainz")
        self.db_combo.addItem("Apple Music", "itunes")
        ext_layout.addWidget(self.db_combo, 0, 1)

        # 커스텀 FFmpeg 경로
        ext_layout.addWidget(QtWidgets.QLabel("FFmpeg 경로:"), 1, 0)
        ffmpeg_box = QtWidgets.QHBoxLayout()
        self.ffmpeg_edit = QtWidgets.QLineEdit()
        self.ffmpeg_edit.setPlaceholderText("비워두면 자동 감지")
        ffmpeg_box.addWidget(self.ffmpeg_edit)
        self.ffmpeg_browse_btn = QtWidgets.QPushButton("찾아보기")
        self.ffmpeg_browse_btn.clicked.connect(self.browse_ffmpeg)
        ffmpeg_box.addWidget(self.ffmpeg_browse_btn)
        ext_layout.addLayout(ffmpeg_box, 1, 1)

        layout.addWidget(ext_group)

        # 하단 액션 버튼
        btn_layout = QtWidgets.QHBoxLayout()
        self.reset_btn = QtWidgets.QPushButton("기본값 복원")
        self.reset_btn.clicked.connect(self.reset_defaults)
        btn_layout.addWidget(self.reset_btn)

        btn_layout.addStretch()

        self.save_btn = QtWidgets.QPushButton("설정 저장")
        self.save_btn.clicked.connect(self.save_values)
        btn_layout.addWidget(self.save_btn)

        layout.addLayout(btn_layout)
        layout.addStretch()

    def browse_ffmpeg(self):
        dir_path = QtWidgets.QFileDialog.getExistingDirectory(self, "FFmpeg 폴더 선택", self.ffmpeg_edit.text())
        if dir_path:
            self.ffmpeg_edit.setText(dir_path)

    def load_values(self):
        data = self.settings.load()

        # 프로필
        prof = data.get('profile', 'ios12')
        idx = self.profile_combo.findData(prof)
        if idx >= 0:
            self.profile_combo.setCurrentIndex(idx)

        # 포맷
        fmt = data.get('format', 'm4a')
        idx = self.format_combo.findData(fmt)
        if idx >= 0:
            self.format_combo.setCurrentIndex(idx)

        # 품질
        q = str(data.get('quality', '0')).rstrip('kK')
        idx = self.quality_combo.findData(q)
        if idx >= 0:
            self.quality_combo.setCurrentIndex(idx)

        # ID3
        id3 = str(data.get('id3_version', '2.3'))
        idx = self.id3_combo.findData(id3)
        if idx >= 0:
            self.id3_combo.setCurrentIndex(idx)

        # 크롭
        crop = data.get('crop_square', True)
        idx = self.crop_combo.findData(crop)
        if idx >= 0:
            self.crop_combo.setCurrentIndex(idx)

        # 커버 크기
        c_size = int(data.get('cover_max_size', 600))
        idx = self.cover_size_combo.findData(c_size)
        if idx >= 0:
            self.cover_size_combo.setCurrentIndex(idx)

        # DB
        db = data.get('db_provider', 'all')
        idx = self.db_combo.findData(db)
        if idx >= 0:
            self.db_combo.setCurrentIndex(idx)

        # 커스텀 FFmpeg
        self.ffmpeg_edit.setText(data.get('custom_ffmpeg', ''))

    def on_profile_changed(self, index):
        prof_key = self.profile_combo.currentData()
        if prof_key in PROFILES:
            prof = PROFILES[prof_key]
            # 포맷
            idx = self.format_combo.findData(prof['format'])
            if idx >= 0: self.format_combo.setCurrentIndex(idx)
            # 품질
            idx = self.quality_combo.findData(prof['quality'])
            if idx >= 0: self.quality_combo.setCurrentIndex(idx)
            # ID3
            idx = self.id3_combo.findData(prof['id3_version'])
            if idx >= 0: self.id3_combo.setCurrentIndex(idx)
            # 크롭
            idx = self.crop_combo.findData(prof['crop_square'])
            if idx >= 0: self.crop_combo.setCurrentIndex(idx)
            # 커버 크기
            idx = self.cover_size_combo.findData(prof['cover_max_size'])
            if idx >= 0: self.cover_size_combo.setCurrentIndex(idx)

    def save_values(self):
        new_data = {
            'profile': self.profile_combo.currentData(),
            'format': self.format_combo.currentData(),
            'quality': self.quality_combo.currentData(),
            'id3_version': self.id3_combo.currentData(),
            'crop_square': self.crop_combo.currentData(),
            'cover_max_size': self.cover_size_combo.currentData(),
            'db_provider': self.db_combo.currentData(),
            'custom_ffmpeg': self.ffmpeg_edit.text().strip(),
        }
        self.settings.save(new_data)
        self.settings_saved.emit()
        QtWidgets.QMessageBox.information(self, "설정", "설정이 저장되었습니다.")

    def reset_defaults(self):
        self.settings.reset_to_default()
        self.load_values()
        self.settings_saved.emit()
        QtWidgets.QMessageBox.information(self, "설정", "기본 설정으로 초기화되었습니다.")

