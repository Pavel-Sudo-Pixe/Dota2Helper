import sys
from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import QTimer
import main

app = QApplication(sys.argv)
window = main.MainWindow()
window.show()
print("SMOKE: window shown")
QTimer.singleShot(2000, app.quit)
rc = app.exec()
print("SMOKE: exited with", rc)
