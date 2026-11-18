from PyQt5 import QtCore, QtGui, QtWidgets
from PyQt5.QtCore import Qt

class ElidedLabel(QtWidgets.QLabel):
    """긴 텍스트가 들어와도 부모 레이아웃을 밀어내지 않고 가용 너비에 맞춰 '...'으로 안전하게 줄여주는 라벨"""
    def __init__(self, text="", parent=None):
        super().__init__(text, parent)
        self._full_text = text or ""
        self.setSizePolicy(QtWidgets.QSizePolicy.Ignored, QtWidgets.QSizePolicy.Preferred)
        self.setMinimumWidth(10)

    def minimumSizeHint(self) -> QtCore.QSize:
        # 긴 텍스트로 인해 레이아웃 매니저가 부모 컨테이너 너비를 강제로 확장하지 못하도록 최소 힌트 고정
        sh = super().minimumSizeHint()
        return QtCore.QSize(10, sh.height())

    def sizeHint(self) -> QtCore.QSize:
        sh = super().sizeHint()
        return QtCore.QSize(50, sh.height())

    def setText(self, text: str):
        self._full_text = text or ""
        self.setToolTip(self._full_text)
        self._update_elided()

    def text(self) -> str:
        return self._full_text

    def resizeEvent(self, event: QtGui.QResizeEvent):
        super().resizeEvent(event)
        self._update_elided()

    def _update_elided(self):
        if not self._full_text:
            if super().text() != "":
                super().setText("")
            return
        metrics = QtGui.QFontMetrics(self.font())
        available_width = max(self.width() - 4, 10)
        elided = metrics.elidedText(self._full_text, Qt.ElideRight, available_width)
        if super().text() != elided:
            super().setText(elided)
