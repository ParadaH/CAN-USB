import serial.tools.list_ports

def find_arduino_port():
    for port in serial.tools.list_ports.comports():
        if "Arduino" in port.description:
            return port.device
    return None
