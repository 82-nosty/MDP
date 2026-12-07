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


class MarqueeLabel(QtWidgets.QLabel):
    """텍스트가 위젯 너비보다 길 경우 전광판처럼 자동으로 가로 스크롤되는 라벨"""
    def __init__(self, text: str = "", parent=None):
        super().__init__(text, parent)
        self._full_text = text or ""
        self._offset = 0
        self._gap = 36
        self._paused = False
        self._text_width = 0
        self.setSizePolicy(QtWidgets.QSizePolicy.Ignored, QtWidgets.QSizePolicy.Fixed)
        self.setMinimumWidth(10)

        self._timer = QtCore.QTimer(self)
        self._timer.setInterval(35)
        self._timer.timeout.connect(self._on_tick)
        self._recalc()

    def minimumSizeHint(self) -> QtCore.QSize:
        sh = super().minimumSizeHint()
        return QtCore.QSize(10, sh.height())

    def sizeHint(self) -> QtCore.QSize:
        sh = super().sizeHint()
        return QtCore.QSize(50, sh.height())

    def setText(self, text: str):
        self._full_text = text or ""
        self._offset = 0
        self.setToolTip(self._full_text)
        self._recalc()
        self.update()

    def text(self) -> str:
        return self._full_text

    def enterEvent(self, event):
        self._paused = True
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._paused = False
        super().leaveEvent(event)

    def resizeEvent(self, event: QtGui.QResizeEvent):
        super().resizeEvent(event)
        self._recalc()

    def _recalc(self):
        fm = QtGui.QFontMetrics(self.font())
        self._text_width = fm.horizontalAdvance(self._full_text)
        if self._full_text and self._text_width > max(self.width() - 4, 10):
            if not self._timer.isActive():
                self._timer.start()
        else:
            self._timer.stop()
            self._offset = 0

    def _on_tick(self):
        if self._paused:
            return
        span = self._text_width + self._gap
        if span > 0:
            self._offset = (self._offset + 1) % span
            self.update()

    def paintEvent(self, event: QtGui.QPaintEvent):
        painter = QtGui.QPainter(self)
        painter.setFont(self.font())
        painter.setPen(self.palette().color(QtGui.QPalette.WindowText))
        rect = self.rect()
        fm = QtGui.QFontMetrics(self.font())
        baseline_y = (rect.height() + fm.ascent() - fm.descent()) // 2

        if self._text_width <= max(rect.width() - 4, 10):
            painter.drawText(2, baseline_y, self._full_text)
            return

        span = self._text_width + self._gap
        x = 2 - self._offset
        painter.drawText(x, baseline_y, self._full_text)
        painter.drawText(x + span, baseline_y, self._full_text)
