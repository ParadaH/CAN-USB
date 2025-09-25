import serial
import serial.tools.list_ports
import threading
from utils import find_arduino_port


class SerialHandler:
    def __init__(self, message_callback):
        self.ser = None
        self.message_callback = message_callback
        self.connect_serial()

    def connect_serial(self):
        port = find_arduino_port()
        if port:
            try:
                self.ser = serial.Serial(port, 115200, timeout=1)
                threading.Thread(target=self.read_serial, daemon=True).start()
            except Exception as e:
                print(f"Serial error: {e}")

    def read_serial(self):
        while True:
            if self.ser and self.ser.is_open:
                line = self.ser.readline().decode(errors='ignore').strip()
                if line.startswith("Received: ID 0x"):
                    self.message_callback(line)

    def send(self, message):
        if self.ser and self.ser.is_open:
            self.ser.write((message + "\n").encode())

    def is_connected(self):
        return self.ser is not None and self.ser.is_open
