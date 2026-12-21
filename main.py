"""DSP4x4 Studio — lanceur."""
import sys

from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication

from studio import crash
from studio.mainwindow import MainWindow
from studio.theme import load_fonts


def main():
    crash.setup()
    app = QApplication(sys.argv)
    app.setApplicationName("DSP4x4 Studio")
    app.setOrganizationName("AAMI")
    app.setFont(QFont("Segoe UI", 10))
    load_fonts()
    w = MainWindow()
    w.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
