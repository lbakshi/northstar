"""Select the Pi Waveshare adapter for passive SO-101 observations."""
import os


def open_adapter(path):
    import serial
    from serial.tools import list_ports
    devices = [p for p in list_ports.comports()
               if (p.vid, p.pid) == (0x1a86, 0x55d3) and p.serial_number]
    if not any(path == f"/dev/serial/by-id/usb-1a86_USB_Single_Serial_{p.serial_number}-if00"
               and os.path.realpath(path) == p.device for p in devices):
        raise ValueError("Expected the specified Waveshare USB serial adapter")
    port = serial.Serial(None, 1_000_000, timeout=.010, write_timeout=.010, exclusive=True)
    port.dtr = port.rts = False
    port.port = path
    return port
