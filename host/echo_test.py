#!/usr/bin/env python3
"""
Echo test for fpga_top_debug.v (UART loopback inside the FPGA).

Usage:  python3 echo_test.py [/dev/ttyUSB1]
Needs:  pip install pyserial

Expected: the bytes you send come straight back, and LED D5 flashes.
"""
import sys
import time
import serial

port = sys.argv[1] if len(sys.argv) > 1 else "/dev/ttyUSB1"

try:
    s = serial.Serial(port, 115200, timeout=1)
except Exception as e:
    print(f"[ERROR] cannot open {port}: {e}")
    print("Try: ls /dev/ttyUSB*   and pass the right port, or: sudo chmod 666 /dev/ttyUSB*")
    sys.exit(1)

time.sleep(0.3)
s.reset_input_buffer()

msg = b"hello fpga 0123456789"
s.write(msg)
time.sleep(0.3)
got = s.read(64)

print("port:", port)
print("sent:", msg)
print("got :", got)

if got == msg:
    print("PASS: both wires work (D5 should have flashed)")
elif got == b"":
    print("FAIL: nothing came back.")
    print(" - D5 flashed?  yes -> check wire 2 (J13 pin 6 -> J18 'TX' pin)")
    print("                no  -> check wire 1 (J18 'RX' pin -> J13 pin 5), the port, and J2 on JTAG")
else:
    print("FAIL: data came back but it is wrong. Tell me before changing any wires.")

s.close()
