import html
from typing import List, Dict, Any, Optional
from PyQt5 import QtCore, QtWidgets

class CandidateSelectionDialog(QtWidgets.QDialog):
    def __init__(self, candidates: List[Dict[str, Any]], parent=None, prompt_text: Optional[str] = None):
        super().__init__(parent)
        self.candidates = candidates
        self.prompt_text = prompt_text
        self.selected_candidate: Optional[Dict[str, Any]] = None
        self.init_ui()

    def init_ui(self):
        self.setWindowTitle("음반 검색 결과")
        self.resize(660, 310)
        self.setMinimumSize(580, 260)

        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)

        header_text = self.prompt_text if self.prompt_text else f"검색 결과 {len(self.candidates)}개:"
        label = QtWidgets.QLabel(header_text)
        label.setWordWrap(True)
        label.setStyleSheet("color: #cccccc; font-size: 9pt;")
        layout.addWidget(label)

        self.table = QtWidgets.QTableWidget(len(self.candidates), 6)
        self.table.setHorizontalHeaderLabels(["출처", "제목", "아티스트", "앨범", "연도", "트랙"])
        self.table.verticalHeader().setVisible(False)
        self.table.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        self.table.setTextElideMode(QtCore.Qt.ElideRight)

        # 6개 컬럼이 가로 스크롤 없이 창 안에 100% 한눈에 들어오도록 분배
        self.table.horizontalHeader().setSectionResizeMode(0, QtWidgets.QHeaderView.Fixed)
        self.table.setColumnWidth(0, 110)
        self.table.horizontalHeader().setSectionResizeMode(1, QtWidgets.QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(2, QtWidgets.QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(3, QtWidgets.QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(4, QtWidgets.QHeaderView.Fixed)
        self.table.setColumnWidth(4, 45)
        self.table.horizontalHeader().setSectionResizeMode(5, QtWidgets.QHeaderView.Fixed)
        self.table.setColumnWidth(5, 40)

        self.table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QtWidgets.QAbstractItemView.SingleSelection)
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)

        def _truncate(text: str, max_chars: int = 35) -> str:
            if not text:
                return ""
            text = str(text).strip()
            if len(text) > max_chars:
                return text[:max_chars - 3] + "..."
            return text

        for row, cand in enumerate(self.candidates):
            full_title = cand.get('title', '') or ''
            full_artist = cand.get('artist', '') or ''
            full_album = cand.get('album', '') or ''

            item_src = QtWidgets.QTableWidgetItem(cand.get('source', ''))

            # 과도하게 긴 제목/아티스트/앨범 문자열 자르기 및 툴팁 제공
            item_title = QtWidgets.QTableWidgetItem(_truncate(full_title, 35))
            item_title.setToolTip(full_title)

            item_artist = QtWidgets.QTableWidgetItem(_truncate(full_artist, 30))
            item_artist.setToolTip(full_artist)

            item_album = QtWidgets.QTableWidgetItem(_truncate(full_album, 35))
            item_album.setToolTip(full_album)

            item_year = QtWidgets.QTableWidgetItem(str(cand.get('year', '') or ''))
            item_year.setTextAlignment(QtCore.Qt.AlignCenter)

            item_track = QtWidgets.QTableWidgetItem(str(cand.get('track_number', '') or ''))
            item_track.setTextAlignment(QtCore.Qt.AlignCenter)

            self.table.setItem(row, 0, item_src)
            self.table.setItem(row, 1, item_title)
            self.table.setItem(row, 2, item_artist)
            self.table.setItem(row, 3, item_album)
            self.table.setItem(row, 4, item_year)
            self.table.setItem(row, 5, item_track)

        self.table.selectRow(0)
        self.table.doubleClicked.connect(self.accept_selection)
        layout.addWidget(self.table)

        btn_box = QtWidgets.QHBoxLayout()
        btn_box.addStretch()

        cancel_btn = QtWidgets.QPushButton("취소")
        cancel_btn.setFixedSize(65, 26)
        cancel_btn.clicked.connect(self.reject)
        btn_box.addWidget(cancel_btn)

        select_btn = QtWidgets.QPushButton("선택")
        select_btn.setFixedSize(65, 26)
        select_btn.clicked.connect(self.accept_selection)
        btn_box.addWidget(select_btn)

        layout.addLayout(btn_box)

    def accept_selection(self):
        row = self.table.currentRow()
        if 0 <= row < len(self.candidates):
            self.selected_candidate = self.candidates[row]
            self.accept()
        else:
            self.reject()


class DuplicateResolutionDialog(QtWidgets.QDialog):
    """동일 파일명 발견 시 덮어쓰기 / 번호 붙여 다운로드 / 건너뛰기 및 일괄 적용 선택 팝업"""
    def __init__(self, filename: str, parent=None):
        super().__init__(parent)
        self.filename = filename
        self.action = 'skip'  # 'overwrite', 'rename', 'skip'
        self.apply_to_all = False
        self.init_ui()

    def init_ui(self):
        self.setWindowTitle("중복 파일 발견")
        self.setFixedWidth(480)

        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)

        safe_name = html.escape(self.filename)
        msg_label = QtWidgets.QLabel(
            f"동일한 이름의 파일이 이미 저장 폴더에 존재합니다:<br><br>"
            f"<b>{safe_name}</b><br><br>"
            f"처리 방식을 선택하세요. ('다운로드' 선택 시 파일명 뒤에 번호가 추가됩니다)"
        )
        msg_label.setTextFormat(QtCore.Qt.RichText)
        msg_label.setWordWrap(True)
        msg_label.setStyleSheet("font-size: 9pt; color: #ffffff;")
        layout.addWidget(msg_label)

        # 일괄 적용 체크박스
        self.apply_all_check = QtWidgets.QCheckBox("이 작업 동안 남은 모든 중복 파일에 동일하게 적용")
        self.apply_all_check.setStyleSheet("font-size: 9pt; color: #4da3ff; font-weight: bold;")
        layout.addWidget(self.apply_all_check)

        # 버튼 영역: [덮어쓰기] [다운로드] [건너뛰기]
        btn_layout = QtWidgets.QHBoxLayout()
        btn_layout.setSpacing(8)
        btn_layout.addStretch()

        self.overwrite_btn = QtWidgets.QPushButton("덮어쓰기")
        self.overwrite_btn.setFixedHeight(28)
        self.overwrite_btn.clicked.connect(self.on_overwrite)
        btn_layout.addWidget(self.overwrite_btn)

        self.rename_btn = QtWidgets.QPushButton("다운로드")
        self.rename_btn.setFixedHeight(28)
        self.rename_btn.setToolTip("기존 파일을 유지하고 파일명 뒤에 (2), (3) 등 번호를 붙여 새로 저장합니다.")
        self.rename_btn.setStyleSheet("font-weight: bold;")
        self.rename_btn.clicked.connect(self.on_rename)
        btn_layout.addWidget(self.rename_btn)

        self.skip_btn = QtWidgets.QPushButton("건너뛰기")
        self.skip_btn.setFixedHeight(28)
        self.skip_btn.setDefault(True)
        self.skip_btn.clicked.connect(self.on_skip)
        btn_layout.addWidget(self.skip_btn)

        layout.addLayout(btn_layout)

    def on_overwrite(self):
        self.action = 'overwrite'
        self.apply_to_all = self.apply_all_check.isChecked()
        self.accept()

    def on_rename(self):
        self.action = 'rename'
        self.apply_to_all = self.apply_all_check.isChecked()
        self.accept()

    def on_skip(self):
        self.action = 'skip'
        self.apply_to_all = self.apply_all_check.isChecked()
        self.accept()

