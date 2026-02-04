import sys
from PyQt5.QtWidgets import QApplication
from gui import CANMonitor

if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = CANMonitor()
    window.show()
    sys.exit(app.exec_())