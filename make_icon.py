import sys
from PySide6.QtWidgets import QApplication
app = QApplication(sys.argv)
from studio.mainwindow import app_icon
app_icon().pixmap(256, 256).save("icon.ico")
print("ico ok")
