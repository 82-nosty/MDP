from PyQt5 import QtCore, QtWidgets

DARK_STYLESHEET = """
QWidget {
    background-color: #242424;
    color: #e0e0e0;
    font-family: 'Malgun Gothic', 'Segoe UI', sans-serif;
    font-size: 10pt;
}

QMainWindow, QDialog {
    background-color: #242424;
}

QTabWidget::pane {
    border: 1px solid #3c3c3c;
    background-color: #242424;
    top: -1px;
}

QTabBar::tab {
    background-color: #2e2e2e;
    color: #aaaaaa;
    padding: 5px 14px;
    border: 1px solid #3c3c3c;
    border-bottom: none;
    margin-right: 2px;
}

QTabBar::tab:selected {
    background-color: #242424;
    color: #ffffff;
    font-weight: bold;
}

QGroupBox {
    border: 1px solid #3c3c3c;
    margin-top: 8px;
    padding-top: 8px;
    font-weight: bold;
}

QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    padding: 0 4px;
}

QLineEdit, QPlainTextEdit, QComboBox {
    background-color: #1a1a1a;
    color: #ffffff;
    border: 1px solid #484848;
    padding: 3px 6px;
    selection-background-color: #007acc;
}

QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus {
    border: 1px solid #007acc;
}

QPushButton {
    background-color: #383838;
    color: #ffffff;
    border: 1px solid #4e4e4e;
    padding: 4px 10px;
    min-height: 18px;
}

QPushButton:hover {
    background-color: #484848;
}

QPushButton:pressed {
    background-color: #222222;
}

QPushButton:disabled {
    background-color: #262626;
    color: #666666;
    border-color: #383838;
}

QProgressBar {
    background-color: #1a1a1a;
    border: 1px solid #484848;
    text-align: center;
    color: #ffffff;
    font-size: 9pt;
    font-weight: bold;
}

QProgressBar::chunk {
    background-color: #007acc;
}

QListWidget, QTableWidget {
    background-color: #1a1a1a;
    color: #ffffff;
    border: 1px solid #3c3c3c;
}

QListWidget::item:selected, QTableWidget::item:selected {
    background-color: #007acc;
    color: #ffffff;
}

QHeaderView::section {
    background-color: #2e2e2e;
    color: #ffffff;
    padding: 3px;
    border: 1px solid #3c3c3c;
}
"""

def setup_app_dpi():
    """고해상도(Hi-DPI) 모니터 환경 폰트 및 배율 최적화"""
    if hasattr(QtCore.Qt, 'AA_EnableHighDpiScaling'):
        QtWidgets.QApplication.setAttribute(QtCore.Qt.AA_EnableHighDpiScaling, True)
    if hasattr(QtCore.Qt, 'AA_UseHighDpiPixmaps'):
        QtWidgets.QApplication.setAttribute(QtCore.Qt.AA_UseHighDpiPixmaps, True)
