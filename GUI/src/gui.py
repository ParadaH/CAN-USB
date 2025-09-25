from PyQt5.QtWidgets import (
    QMainWindow, QWidget, QTableWidget, QTableWidgetItem, QLineEdit, QLabel,
    QGridLayout, QPushButton, QGroupBox, QDesktopWidget, QMessageBox, QSpinBox, QHeaderView
)
from PyQt5.QtCore import QTimer, Qt, QDateTime
from PyQt5.QtGui import QIcon

from serial_handler import SerialHandler
from can_logger import CANLogger


class CANMonitor(QMainWindow):
    def __init__(self):
        super().__init__()

        self.id_input = None
        self.central_widget = None
        self.table_width = None
        self.can_rx_table = None
        self.can_tx_table = None
        self.byte_inputs = []
        self.can_tx_data = []
        self.can_rx_data = {}
        self.connection_status_label = QLabel()
        self.ser_handler = SerialHandler(self.process_can_message)
        self.update_connection_status(self.ser_handler.is_connected())

        self.status_timer = QTimer()
        self.status_timer.timeout.connect(lambda: self.update_connection_status(self.ser_handler.is_connected()))
        self.status_timer.start(1000)

        self.logger = CANLogger()
        self.init_gui()

        self.timer = QTimer()
        self.timer.timeout.connect(self.update_table)
        self.timer.start(500)

    def init_gui(self):
        self.setWindowTitle("CAN-USB")
        self.setWindowIcon(QIcon("resources/icon.png"))
        self.central_widget = QWidget()
        self.setCentralWidget(self.central_widget)

        screen = QDesktopWidget().screenGeometry()
        window_width = 1100
        window_height = 600
        self.setGeometry(
            (screen.width() - window_width) // 2,
            (screen.height() - window_height) // 2,
            window_width,
            window_height
        )

        layout = QGridLayout()
        self.central_widget.setLayout(layout)

        layout.addWidget(self.create_can_rx_groupbox(), 0, 0, 10, 1)
        layout.addWidget(self.create_can_tx_groupbox(), 0, 1, 3, 1)
        layout.addWidget(self.create_can_tx_table_groupbox(), 3, 1, 7, 1)
        layout.addWidget(self.connection_status_label, 10, 1, alignment=Qt.AlignRight | Qt.AlignBottom)

    def create_can_rx_groupbox(self):
        box = QGroupBox("CAN monitor")
        layout = QGridLayout()
        box.setLayout(layout)

        self.can_rx_table = QTableWidget()
        self.can_rx_table.setColumnCount(10)
        self.can_rx_table.setHorizontalHeaderLabels(["ID"] + [f"Byte {i + 1}" for i in range(8)] + ["Count"])

        for i in range(9):
            self.can_rx_table.setColumnWidth(i, 30)
        self.can_rx_table.setColumnWidth(9, 80)
        self.can_rx_table.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.can_rx_table.horizontalHeader().setSectionResizeMode(QHeaderView.Fixed)

        layout.addWidget(self.can_rx_table)
        return box

    def create_can_tx_groupbox(self):
        box = QGroupBox("Frame setup")
        layout = QGridLayout()
        box.setLayout(layout)

        self.id_input = QLineEdit()
        self.id_input.setFixedWidth(50)

        self.byte_inputs = []
        for _ in range(8):
            byte_input = QLineEdit()
            byte_input.setFixedWidth(35)
            self.byte_inputs.append(byte_input)

        self.freq_input = QSpinBox()
        self.freq_input.setRange(100, 10000)
        self.freq_input.setValue(1000)
        self.freq_input.setSuffix(" ms")
        self.freq_input.setFixedWidth(80)

        add_button = QPushButton("Dodaj ramkę")
        add_button.clicked.connect(self.add_frame_to_list)

        layout.addWidget(QLabel("ID"), 0, 0)
        layout.addWidget(self.id_input, 1, 0)

        for i, byte_input in enumerate(self.byte_inputs):
            layout.addWidget(QLabel(f"Byte {i + 1}"), 0, i + 1)
            layout.addWidget(byte_input, 1, i + 1)

        layout.addWidget(QLabel("Interwał"), 0, 9)
        layout.addWidget(self.freq_input, 1, 9)
        layout.addWidget(add_button, 2, 0, 1, 10)

        self.frame_list_table = QTableWidget()
        self.frame_list_table.setColumnCount(14)
        self.frame_list_table.setHorizontalHeaderLabels(
            ["✔", "ID"] + [f"Byte {i + 1}" for i in range(8)] +
            ["Interwał (ms)", "Status", "Start/Pause", "Usuń"]
        )

        self.frame_list_table.horizontalHeader().setSectionResizeMode(QHeaderView.Fixed)

        # Ustalone, kompaktowe szerokości
        self.frame_list_table.setColumnWidth(0, 25)  # ✔
        self.frame_list_table.setColumnWidth(1, 50)  # ID
        for i in range(8):  # B1-B8
            self.frame_list_table.setColumnWidth(i + 2, 35)
        self.frame_list_table.setColumnWidth(10, 80)  # Interwał
        self.frame_list_table.setColumnWidth(11, 60)  # Status
        self.frame_list_table.setColumnWidth(12, 80)  # Start/Pause
        self.frame_list_table.setColumnWidth(13, 50)  # Usuń

        self.frame_list_table.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)

        layout.addWidget(self.frame_list_table, 3, 0, 1, 13)

        self.send_selected_button = QPushButton("Wyślij zaznaczone")
        self.send_selected_button.clicked.connect(self.send_selected_frames)
        layout.addWidget(self.send_selected_button, 4, 0, 1, 13, alignment=Qt.AlignRight)

        self.frame_tasks = []

        return box

    def create_can_tx_table_groupbox(self):
        box = QGroupBox("CAN frames sent")
        layout = QGridLayout()
        box.setLayout(layout)

        self.can_tx_table = QTableWidget()
        self.can_tx_table.setColumnCount(10)
        self.can_tx_table.setHorizontalHeaderLabels(
            ["ID"] + [f"Byte {i + 1}" for i in range(8)] + ["Timestamp"]
        )

        self.can_tx_table.horizontalHeader().setSectionResizeMode(QHeaderView.Fixed)

        self.can_tx_table.setColumnWidth(0, 50)  # ID
        for i in range(8):
            self.can_tx_table.setColumnWidth(i + 1, 35)  # Byte 1–8
        self.can_tx_table.setColumnWidth(9, 100)  # Timestamp

        self.can_tx_table.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)

        layout.addWidget(self.can_tx_table)
        return box

    def send_can_message(self, can_id, data_bytes):
        if not self.ser_handler.is_connected():
            return

        message = f"{can_id} " + " ".join(data_bytes)
        self.ser_handler.send(message)

        timestamp = QDateTime.currentDateTime().toString("HH:mm:ss:ms")
        self.can_tx_data.append([can_id] + data_bytes + [timestamp])
        self.update_sent_messages_table()

    def add_frame_to_list(self):
        can_id = self.id_input.text().strip()
        if not can_id:
            QMessageBox.warning(self, "Błąd", "Wprowadź ID.")
            return

        if not can_id.startswith("0x"):
            can_id = "0x" + can_id

        data = [b.text().strip() or "00" for b in self.byte_inputs]
        data.extend(["00"] * (8 - len(data)))
        freq = self.freq_input.value()

        row = self.frame_list_table.rowCount()
        self.frame_list_table.insertRow(row)

        tick = QTableWidgetItem()
        tick.setCheckState(Qt.Unchecked)
        self.frame_list_table.setItem(row, 0, tick)
        self.frame_list_table.setItem(row, 1, QTableWidgetItem(can_id))
        for i, byte in enumerate(data):
            self.frame_list_table.setItem(row, i + 2, QTableWidgetItem(byte))

        freq_editor = QSpinBox()
        freq_editor.setRange(100, 10000)
        freq_editor.setValue(freq)
        self.frame_list_table.setCellWidget(row, 10, freq_editor)

        status_item = QTableWidgetItem("Zatrzymane")
        self.frame_list_table.setItem(row, 11, status_item)

        toggle_btn = QPushButton("Start")
        delete_btn = QPushButton("Usuń")
        self.frame_list_table.setCellWidget(row, 12, toggle_btn)
        self.frame_list_table.setCellWidget(row, 13, delete_btn)

        timer = QTimer()
        timer.setInterval(freq)
        timer.timeout.connect(lambda cid=can_id, d=data: self.send_can_message(cid, d))

        task = {
            'row': row,
            'id': can_id,
            'data': data,
            'timer': timer,
            'toggle_btn': toggle_btn,
            'delete_btn': delete_btn,
            'status_item': status_item,
            'freq_input': freq_editor
        }

        toggle_btn.clicked.connect(lambda _, t=task: self.toggle_frame(t))
        delete_btn.clicked.connect(lambda _, t=task: self.remove_frame(t))
        freq_editor.valueChanged.connect(lambda val, t=task: self.update_frame_frequency(t, val))

        self.frame_tasks.append(task)

        self.id_input.clear()
        for b in self.byte_inputs:
            b.clear()

    def toggle_frame(self, task):
        if task['timer'].isActive():
            task['timer'].stop()
            task['status_item'].setText("Zatrzymane")
            task['toggle_btn'].setText("Start")
        else:
            task['timer'].start()
            task['status_item'].setText("Wysyła")
            task['toggle_btn'].setText("Pause")

    def remove_frame(self, task):
        task['timer'].stop()
        self.frame_list_table.removeRow(task['row'])
        self.frame_tasks.remove(task)
        for i, t in enumerate(self.frame_tasks):
            t['row'] = i

    def update_frame_frequency(self, task, new_freq):
        task['timer'].setInterval(new_freq)

    def send_selected_frames(self):
        for row in range(self.frame_list_table.rowCount()):
            checkbox = self.frame_list_table.item(row, 0)
            if checkbox.checkState() == Qt.Checked:
                can_id = self.frame_list_table.item(row, 1).text()
                data = [self.frame_list_table.item(row, i + 2).text() for i in range(8)]
                self.send_can_message(can_id, data)

    def update_sent_messages_table(self):
        self.can_tx_table.setRowCount(0)
        for row_data in self.can_tx_data:
            row = self.can_tx_table.rowCount()
            self.can_tx_table.insertRow(row)
            for col, val in enumerate(row_data):
                self.can_tx_table.setItem(row, col, QTableWidgetItem(val))
        self.can_tx_table.scrollToBottom()

    def process_can_message(self, message):
        parts = message.split()
        can_id = parts[2]
        data = parts[4:]

        if can_id not in self.can_rx_data:
            row = self.can_rx_table.rowCount()
            self.can_rx_table.insertRow(row)
            self.can_rx_data[can_id] = {'row': row, 'count': 1}
            self.can_rx_table.setItem(row, 0, QTableWidgetItem(can_id))
        else:
            row = self.can_rx_data[can_id]['row']
            self.can_rx_data[can_id]['count'] += 1

        for i in range(min(len(data), 8)):
            self.can_rx_table.setItem(row, i + 1, QTableWidgetItem(data[i]))

        try:
            combined = (int(data[1], 16) << 8) | int(data[0], 16)
            self.logger.log(can_id, combined)
        except Exception as e:
            print(f"Decode error: {e}")

        self.can_rx_table.setItem(row, 9, QTableWidgetItem(str(self.can_rx_data[can_id]['count'])))

    def update_table(self):
        self.can_rx_table.viewport().update()

    def update_connection_status(self, connected):
        if connected:
            self.connection_status_label.setText("✅ Connected")
        else:
            self.connection_status_label.setText("❌ No connection!")
        self.connection_status_label.setStyleSheet("font-size: 12px;")
