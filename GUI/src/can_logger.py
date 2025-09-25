from PyQt5.QtCore import QDateTime

class CANLogger:
    def __init__(self, filename="can_log.txt"):
        self.filename = filename

    def log(self, can_id, number):
        timestamp = QDateTime.currentDateTime().toString("HH:mm:ss")
        with open(self.filename, "a") as f:
            f.write(f"{timestamp} | ID: {can_id} | {number}\n")
