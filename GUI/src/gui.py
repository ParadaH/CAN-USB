# gui.py
from PyQt5.QtWidgets import (
    QMainWindow, QWidget, QTableWidget, QTableWidgetItem, QLineEdit, QLabel,
    QVBoxLayout, QGridLayout, QHBoxLayout, QPushButton, QGroupBox,
    QDesktopWidget, QMessageBox, QSpinBox, QHeaderView, QDialog, QTextEdit, QAbstractItemView, QListWidget, QListWidgetItem, QAction
)
from PyQt5.QtCore import Qt, QDateTime, pyqtSignal, QTimer
from PyQt5.QtGui import QIcon

from serial_handler import SerialHandler
from can_logger import CANLogger


class AddFrameDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Dodaj ramkę CAN")
        self.setModal(True)

        main = QVBoxLayout(self)
        grid = QGridLayout()
        main.addLayout(grid)

        self.id_input = QLineEdit()
        self.id_input.setPlaceholderText("np. 123 lub 0x123")
        self.id_input.setFixedWidth(140)

        grid.addWidget(QLabel("ID"), 0, 0)
        grid.addWidget(self.id_input, 0, 1)

        self.byte_inputs = []
        for i in range(8):
            le = QLineEdit()
            le.setFixedWidth(45)
            le.setPlaceholderText("00")
            self.byte_inputs.append(le)
            grid.addWidget(QLabel(f"Byte {i + 1}"), 1, i)
            grid.addWidget(le, 2, i)

        self.freq_input = QSpinBox()
        self.freq_input.setRange(100, 10000)
        self.freq_input.setValue(1000)
        self.freq_input.setSuffix(" ms")
        self.freq_input.setFixedWidth(140)

        grid.addWidget(QLabel("Interwał"), 3, 0)
        grid.addWidget(self.freq_input, 3, 1, alignment=Qt.AlignLeft)

        btns = QHBoxLayout()
        main.addLayout(btns)

        self.ok_btn = QPushButton("OK")
        self.cancel_btn = QPushButton("Anuluj")
        btns.addStretch(1)
        btns.addWidget(self.ok_btn)
        btns.addWidget(self.cancel_btn)

        self.ok_btn.clicked.connect(self._on_ok)
        self.cancel_btn.clicked.connect(self.reject)

        self.result_data = None

    def _normalize_byte(self, s: str) -> str:
        s = s.strip()
        if s == "":
            return "00"
        s = s.replace("0x", "").replace("0X", "")
        try:
            v = int(s, 16)
        except ValueError:
            raise ValueError(f"Nieprawidłowy bajt: {s}")
        if not (0 <= v <= 255):
            raise ValueError(f"Bajt poza zakresem 00-FF: {s}")
        return f"{v:02X}"

    def _on_ok(self):
        can_id = self.id_input.text().strip()
        if not can_id:
            QMessageBox.warning(self, "Błąd", "Wprowadź ID.")
            return

        if not can_id.lower().startswith("0x"):
            can_id = "0x" + can_id

        try:
            int(can_id, 16)
        except ValueError:
            QMessageBox.warning(self, "Błąd", f"Nieprawidłowe ID: {can_id}")
            return

        try:
            data = [self._normalize_byte(le.text()) for le in self.byte_inputs]
        except ValueError as e:
            QMessageBox.warning(self, "Błąd", str(e))
            return

        freq = self.freq_input.value()

        self.result_data = (can_id, data, freq)
        self.accept()

    def get_result(self):
        return self.result_data


class CANMonitor(QMainWindow):
    can_message_signal = pyqtSignal(str)
    def __init__(self):
        super().__init__()

        self.id_input = None
        self.central_widget = None
        self.can_rx_table = None
        self.can_tx_table = None
        self.byte_inputs = []
        self.freq_input = None
        self.rx_paused = False
        self.rx_autoscroll = True

        self.can_tx_data = []
        self.can_rx_data = {}

        self.filter_input = None
        self.filter_list = None
        self.can_rx_terminal = None
        self.send_selected_button = None
        self.frame_tasks = []
        self.create_menubar()
        
        self.frame_list = None


        self.connection_status_label = QLabel()

        self.can_message_signal.connect(self.process_can_message)  # to wykona się w GUI thread
        self.ser_handler = SerialHandler(self.can_message_signal.emit)  # emit może być z innego wątku
        self.update_connection_status(self.ser_handler.is_connected())

        self.logger = CANLogger()
        self.init_gui()



        # self.timer = QTimer()
        # self.timer.timeout.connect(self.update_table)
        # self.timer.start(500)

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

        # --- Pasek dodawania filtra ---
        self.filter_input = QLineEdit()
        self.filter_input.setPlaceholderText("Add filter ID, e.g. 0x123 or 123")

        add_filter_btn = QPushButton("Add")
        remove_filter_btn = QPushButton("Delete")

        add_filter_btn.clicked.connect(self.add_filter_item)
        remove_filter_btn.clicked.connect(self.remove_selected_filter_items)

        bar = QHBoxLayout()
        bar.addWidget(QLabel("Filter ID:"))
        bar.addWidget(self.filter_input, 1)
        bar.addWidget(add_filter_btn)
        bar.addWidget(remove_filter_btn)

        layout.addLayout(bar, 0, 0)

        self.filter_list = QListWidget()
        self.filter_list.setMaximumHeight(120)
        layout.addWidget(self.filter_list, 1, 0)

        # --- Terminal RX ---
        self.can_rx_terminal = QTextEdit()
        self.can_rx_terminal.setReadOnly(True)
        self.can_rx_terminal.setLineWrapMode(QTextEdit.NoWrap)

        layout.addWidget(self.can_rx_terminal, 2, 0)

        return box



    def create_can_tx_groupbox(self):
        box = QGroupBox("Frame setup")
        layout = QGridLayout()
        box.setLayout(layout)

        self.id_input = QLineEdit()
        self.id_input.setFixedWidth(70)
        self.id_input.setPlaceholderText("0x123")

        self.byte_inputs = []
        for _ in range(8):
            byte_input = QLineEdit()
            byte_input.setFixedWidth(35)
            byte_input.setPlaceholderText("00")
            self.byte_inputs.append(byte_input)

        self.freq_input = QSpinBox()
        self.freq_input.setRange(100, 10000)
        self.freq_input.setValue(1000)
        self.freq_input.setSuffix(" ms")
        self.freq_input.setFixedWidth(90)

        add_button = QPushButton("Dodaj ramkę")
        add_button.clicked.connect(self.add_frame_to_list)

        open_dialog_btn = QPushButton("Dodaj ramkę (okno)")
        open_dialog_btn.clicked.connect(self.open_add_frame_dialog)

        # --- input row ---
        layout.addWidget(QLabel("ID"), 0, 0)
        layout.addWidget(self.id_input, 1, 0)

        for i, byte_input in enumerate(self.byte_inputs):
            layout.addWidget(QLabel(f"B{i+1}"), 0, i + 1)
            layout.addWidget(byte_input, 1, i + 1)

        layout.addWidget(QLabel("Interwał"), 0, 9)
        layout.addWidget(self.freq_input, 1, 9)

        layout.addWidget(add_button, 2, 0, 1, 10)
        layout.addWidget(open_dialog_btn, 3, 0, 1, 10)

        # --- lista ramek (jak filtry) ---
        self.frame_list = QListWidget()
        self.frame_list.setMinimumHeight(160)
        layout.addWidget(self.frame_list, 4, 0, 1, 10)

        # --- przyciski listy ---
        btn_row = QHBoxLayout()
        self.send_selected_button = QPushButton("Wyślij zaznaczone")
        self.send_selected_button.clicked.connect(self.send_selected_frames)

        remove_selected_btn = QPushButton("Usuń zaznaczone z listy")
        remove_selected_btn.clicked.connect(self.remove_selected_frames_from_list)

        btn_row.addWidget(remove_selected_btn)
        btn_row.addStretch(1)
        btn_row.addWidget(self.send_selected_button)

        layout.addLayout(btn_row, 5, 0, 1, 10)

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

        self.can_tx_table.setColumnWidth(0, 50)
        for i in range(8):
            self.can_tx_table.setColumnWidth(i + 1, 35)
        self.can_tx_table.setColumnWidth(9, 100)
        self.can_tx_table.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)

        layout.addWidget(self.can_tx_table)
        return box

    def open_add_frame_dialog(self):
        dlg = AddFrameDialog(self)
        if dlg.exec_() == QDialog.Accepted:
            can_id, data, freq = dlg.get_result()
            self.add_frame_from_params(can_id, data, freq)

    def add_frame_from_params(self, can_id: str, data: list, freq: int):
        item = QListWidgetItem(self._frame_item_text(can_id, data, freq))
        item.setFlags(item.flags() | Qt.ItemIsUserCheckable | Qt.ItemIsSelectable | Qt.ItemIsEnabled)
        item.setCheckState(Qt.Unchecked)
        item.setData(Qt.UserRole, {"id": can_id, "data": data, "freq": freq})
        self.frame_list.addItem(item)


    def add_frame_to_list(self):
        can_id = self.id_input.text().strip()
        if not can_id:
            QMessageBox.warning(self, "Błąd", "Wprowadź ID.")
            return

        if not can_id.lower().startswith("0x"):
            can_id = "0x" + can_id

        # walidacja ID
        try:
            int(can_id, 16)
        except ValueError:
            QMessageBox.warning(self, "Błąd", f"Nieprawidłowe ID: {can_id}")
            return

        # bajty
        try:
            data = [self._normalize_byte(b.text()) for b in self.byte_inputs]
        except Exception:
            QMessageBox.warning(self, "Błąd", "Nieprawidłowy bajt (użyj 00–FF).")
            return

        freq = self.freq_input.value()

        # element listy z checkboxem
        item = QListWidgetItem(self._frame_item_text(can_id, data, freq))
        item.setFlags(item.flags() | Qt.ItemIsUserCheckable | Qt.ItemIsSelectable | Qt.ItemIsEnabled)
        item.setCheckState(Qt.Unchecked)

        # zapis danych ramki w itemie (UserRole)
        item.setData(Qt.UserRole, {"id": can_id, "data": data, "freq": freq})

        self.frame_list.addItem(item)

        # czyść inputy
        self.id_input.clear()
        for b in self.byte_inputs:
            b.clear()


    def send_can_message(self, can_id, data_bytes):
        if not self.ser_handler.is_connected():
            return

        message = f"{can_id} " + " ".join(data_bytes)
        self.ser_handler.send(message)

        timestamp = QDateTime.currentDateTime().toString("HH:mm:ss:ms")
        self.can_tx_data.append([can_id] + data_bytes + [timestamp])
        self.update_sent_messages_table()

    def toggle_frame(self, task):
        if task["timer"].isActive():
            task["timer"].stop()
            task["status_item"].setText("Zatrzymane")
            task["toggle_btn"].setText("Start")
        else:
            task["timer"].start()
            task["status_item"].setText("Wysyła")
            task["toggle_btn"].setText("Pause")

    def remove_frame(self, task):
        task["timer"].stop()
        self.frame_list_table.removeRow(task["row"])
        self.frame_tasks.remove(task)
        for i, t in enumerate(self.frame_tasks):
            t["row"] = i

    def update_frame_frequency(self, task, new_freq):
        task["timer"].setInterval(new_freq)

    def send_selected_frames(self):
        if self.frame_list is None:
            return

        for i in range(self.frame_list.count()):
            item = self.frame_list.item(i)
            if item.checkState() == Qt.Checked:
                payload = item.data(Qt.UserRole) or {}
                can_id = payload.get("id")
                data = payload.get("data", [])
                if can_id and data:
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
        if getattr(self, "rx_paused", False):
            return

        parts = message.split()
        if len(parts) < 5:
            return

        can_id = parts[2]
        data = parts[4:][:8]

        enabled_filters = self.get_enabled_filters()

        # Jeśli NIE ma żadnych zaznaczonych filtrów -> pokazuj wszystko
        # Jeśli są zaznaczone -> pokazuj tylko dopasowane ID
        norm_id = self.normalize_can_id(can_id) or can_id.lower()
        if enabled_filters and norm_id not in enabled_filters:
            return


        ts = QDateTime.currentDateTime().toString("HH:mm:ss")

        line = (
            f'<span style="color:red;">{ts}</span>: '
            f'<b>{can_id}</b> '
            f'{" ".join(data)}'
        )

        self.can_rx_terminal.append(line)
        if getattr(self, "rx_autoscroll", True):
            self.can_rx_terminal.moveCursor(self.can_rx_terminal.textCursor().End)
        self.can_rx_terminal.moveCursor(self.can_rx_terminal.textCursor().End)

        # logger jak wcześniej (opcjonalnie)
        try:
            if len(data) >= 2:
                combined = (int(data[1], 16) << 8) | int(data[0], 16)
                self.logger.log(can_id, combined)
        except Exception as e:
            print(f"Decode error: {e}")



    def update_connection_status(self, connected):
        self.connection_status_label.setText("✅ Connected" if connected else "❌ No connection!")
        self.connection_status_label.setStyleSheet("font-size: 12px;")

    def normalize_can_id(self, text: str) -> str:
        t = (text or "").strip()
        if not t:
            return ""
        if not t.lower().startswith("0x"):
            t = "0x" + t
        try:
            int(t, 16)
        except ValueError:
            return ""
        return t.lower()

    def add_filter_item(self):
        can_id = self.normalize_can_id(self.filter_input.text())
        if not can_id:
            QMessageBox.warning(self, "Błąd", "Nieprawidłowe ID filtra.")
            return

        # nie dodawaj duplikatów
        for i in range(self.filter_list.count()):
            if self.filter_list.item(i).text().lower() == can_id:
                self.filter_input.clear()
                return

        item = QListWidgetItem(can_id)
        item.setFlags(item.flags() | Qt.ItemIsUserCheckable | Qt.ItemIsSelectable | Qt.ItemIsEnabled)
        item.setCheckState(Qt.Unchecked)
        self.filter_list.addItem(item)
        self.filter_input.clear()

    def get_enabled_filters(self) -> set:
        enabled = set()
        for i in range(self.filter_list.count()):
            item = self.filter_list.item(i)
            if item.checkState() == Qt.Checked:
                enabled.add(item.text().lower())
        return enabled


    def remove_selected_filter_items(self):
        # usuwa zaznaczone wiersze (selection), niezależnie od check
        for item in self.filter_list.selectedItems():
            row = self.filter_list.row(item)
            self.filter_list.takeItem(row)

    def clear_filter_items(self):
        self.filter_list.clear()

    def create_menubar(self):
        menubar = self.menuBar()

        # -------- File --------
        file_menu = menubar.addMenu("File")

        act_clear_rx = QAction("Clear RX", self)
        act_clear_rx.triggered.connect(self.clear_terminal)
        file_menu.addAction(act_clear_rx)

        file_menu.addSeparator()

        act_exit = QAction("Exit", self)
        act_exit.triggered.connect(self.close)
        file_menu.addAction(act_exit)

        # -------- View --------
        view_menu = menubar.addMenu("View")

        self.act_autoscroll = QAction("Auto-scroll RX", self, checkable=True)
        self.act_autoscroll.setChecked(True)
        self.act_autoscroll.triggered.connect(self.toggle_autoscroll)
        view_menu.addAction(self.act_autoscroll)

        self.act_pause_rx = QAction("Pause RX", self, checkable=True)
        self.act_pause_rx.setChecked(False)
        self.act_pause_rx.triggered.connect(self.toggle_rx_pause)
        view_menu.addAction(self.act_pause_rx)

        # -------- Configure --------
        cfg_menu = menubar.addMenu("Configure")

        act_clear_filters = QAction("Clear filters", self)
        act_clear_filters.triggered.connect(self.clear_filter_items)
        cfg_menu.addAction(act_clear_filters)

        # -------- Connection --------
        conn_menu = menubar.addMenu("Connection")

        act_reconnect = QAction("Reconnect", self)
        act_reconnect.triggered.connect(self.reconnect_serial)
        conn_menu.addAction(act_reconnect)

        # -------- Window --------
        window_menu = menubar.addMenu("Window")

        self.act_always_on_top = QAction("Always on top", self, checkable=True)
        self.act_always_on_top.setChecked(False)
        self.act_always_on_top.triggered.connect(self.toggle_always_on_top)
        window_menu.addAction(self.act_always_on_top)

        # -------- About --------
        about_menu = menubar.addMenu("About")

        act_about = QAction("About", self)
        act_about.triggered.connect(self.show_about)
        about_menu.addAction(act_about)


    def clear_terminal(self):
        if getattr(self, "can_rx_terminal", None) is not None:
            self.can_rx_terminal.clear()

    def toggle_rx_pause(self, checked: bool):
        self.rx_paused = bool(checked)

    def toggle_autoscroll(self, checked: bool):
        self.rx_autoscroll = bool(checked)

    def reconnect_serial(self):
        try:
            self.ser_handler.connect_serial()
            self.update_connection_status(self.ser_handler.is_connected())
        except Exception as e:
            print("Reconnect error:", e)

    def toggle_always_on_top(self, checked: bool):
        flags = self.windowFlags()
        if checked:
            self.setWindowFlags(flags | Qt.WindowStaysOnTopHint)
        else:
            self.setWindowFlags(flags & ~Qt.WindowStaysOnTopHint)
        self.show()  # po zmianie flag trzeba odświeżyć okno

    def show_about(self):
        QMessageBox.information(
            self,
            "About",
            "CAN-USB Monitor\n\nPyQt5 aplikacja do monitorowania i wysyłania ramek CAN."
        )

    def _normalize_byte(self, s: str) -> str:
        s = (s or "").strip()
        if s == "":
            return "00"
        s = s.replace("0x", "").replace("0X", "")
        v = int(s, 16)  # rzuci ValueError jeśli źle
        if not (0 <= v <= 255):
            raise ValueError("Bajt poza zakresem 00-FF")
        return f"{v:02X}"

    def _frame_item_text(self, can_id: str, data: list, freq: int) -> str:
        return f"{can_id}  " + " ".join(data) + f"   (every {freq} ms)"

    def remove_selected_frames_from_list(self):
        if self.frame_list is None:
            return
        for item in self.frame_list.selectedItems():
            row = self.frame_list.row(item)
            self.frame_list.takeItem(row)
