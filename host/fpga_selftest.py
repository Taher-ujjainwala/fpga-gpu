#!/usr/bin/env python3
"""
Monitor-free self-test for the FPGA GPU.

Uses the 4 board LEDs + UART readback:
  LED0 = clock locked (D4)  LED1 = command busy (D5)
  LED2 = dumper active     LED3 = front buffer select (toggles on page flip)

Usage:  python3 fpga_selftest.py [/dev/ttyUSB1]
Needs:  pip install pyserial pillow
"""
import sys
import time
import serial

PORT = sys.argv[1] if len(sys.argv) > 1 else "/dev/ttyUSB1"
BAUD = 115200
W, H = 320, 240
TOTAL = W * H

OP_RECT, OP_LINE, OP_FLIP = 0x01, 0x02, 0x04


def rgb332(r, g, b):
    return ((r & 7) << 5) | ((g & 7) << 2) | (b & 3)


def cmd(ser, op, x0=0, y0=0, x1w=0, y1h=0, color=0):
    b0 = (op & 0x3F) | (((x0 >> 8) & 1) << 6) | (((x1w >> 8) & 1) << 7)
    ser.write(bytes([b0, x0 & 255, y0 & 255, x1w & 255, y1h & 255, color & 255]))


def ask(q):
    return input(q + " [y/n]: ").strip().lower().startswith("y")


def main():
    print(f"Opening {PORT} @ {BAUD} ...")
    try:
        ser = serial.Serial(PORT, BAUD, timeout=1)
    except Exception as e:
        print(f"[ERROR] cannot open {PORT}: {e}")
        print("Try another port (ls /dev/ttyUSB*) or: sudo chmod 666 /dev/ttyUSB*")
        sys.exit(1)
    time.sleep(0.5)
    results = {}

    # ---------------- Test 1: LED0 ----------------
    print("\n[1] Clock / bitstream")
    results["LED0 (clock locked)"] = ask("Is LED0 lit?")

    # ---------------- Test 2: LED1 (UART RX + engines) ----------------
    print("\n[2] UART receive + drawing engines")
    print("    Sending full-screen fills for 5 s -> LED1 should stay lit.")
    t0 = time.time()
    while time.time() - t0 < 5:
        cmd(ser, OP_RECT, 0, 0, 320, 240, 0x03)   # ~1.5 ms of engine time each
        time.sleep(0.002)
    results["LED1 lit during fills"] = ask("Did LED1 stay lit while that ran?")
    time.sleep(0.3)
    results["LED1 off afterwards"] = ask("Is LED1 off now (idle)?")

    # ---------------- Test 3: LED3 (page flip / vsync) ----------------
    print("\n[3] Page flip (needs working VGA timing, even with no monitor)")
    for i in range(6):
        cmd(ser, OP_FLIP)
        print(f"    flip {i + 1}/6 -> LED3 should toggle")
        time.sleep(0.6)
    results["LED3 toggled on each flip"] = ask("Did LED3 toggle every time?")

    # Draw a known picture into the hidden buffer and show it
    print("\n[4] Drawing a test picture, then flipping to display it")
    cmd(ser, OP_RECT, 0, 0, 320, 240, rgb332(0, 0, 2))      # navy background
    cmd(ser, OP_RECT, 25, 25, 80, 50, rgb332(7, 0, 0))      # red box
    cmd(ser, OP_RECT, 160, 40, 70, 70, rgb332(0, 7, 0))     # green box
    cmd(ser, OP_LINE, 0, 0, 319, 239, rgb332(7, 7, 3))      # white diagonal
    cmd(ser, OP_LINE, 319, 0, 0, 239, rgb332(7, 7, 0))      # yellow diagonal
    cmd(ser, OP_LINE, 160, 0, 160, 239, rgb332(0, 7, 3))    # cyan vertical
    cmd(ser, OP_FLIP)
    ser.flush()
    time.sleep(0.5)                                         # let the flip happen

    # ---------------- Test 5: UART readback ----------------
    print("\n[5] Frame readback (end-to-end check, no monitor needed)")
    print("    LED2 should light for ~7 s while the frame is sent.")
    ser.reset_input_buffer()
    input("    Press Enter, then immediately HOLD button SW7 for ~1 s... ")

    data = bytearray()
    deadline = time.time() + 40
    first = None
    while len(data) < TOTAL and time.time() < deadline:
        chunk = ser.read(4096)
        if chunk:
            if first is None:
                first = time.time()
                print("    first bytes arrived!")
            data += chunk
    print(f"    received {len(data)} / {TOTAL} bytes")
    results["LED2 lit during dump"] = ask("Did LED2 light while the dump ran (or when you pressed SW7)?")
    results["Readback complete"] = (len(data) == TOTAL)

    if len(data) == TOTAL:
        check_pixels(data, results)
        save_png(data)

    # ---------------- Summary ----------------
    print("\n================ SUMMARY ================")
    for k, v in results.items():
        print(f"  {'PASS' if v else 'FAIL'} : {k}")
    print("=========================================")
    if not all(results.values()):
        print_hints(results)
    ser.close()


def px(data, x, y):
    return data[y * W + x]


def check_pixels(data, results):
    """Expected values from the picture drawn above (flipped to the front buffer)."""
    expect = {
        "navy background (5,120)":   ((5, 120), rgb332(0, 0, 2)),
        "red box (30,30)":           ((30, 30), rgb332(7, 0, 0)),
        "green box (200,60)":        ((200, 60), rgb332(0, 7, 0)),
        "white diagonal start (0,0)": ((0, 0), rgb332(7, 7, 3)),
        "yellow diagonal start (319,0)": ((319, 0), rgb332(7, 7, 0)),
        "cyan center line (160,200)": ((160, 200), rgb332(0, 7, 3)),
    }
    print("\n    Pixel checks on the captured frame:")
    ok = True
    for name, ((x, y), exp) in expect.items():
        got = px(data, x, y)
        good = (got == exp)
        ok &= good
        print(f"      {'PASS' if good else 'FAIL'} {name}: got 0x{got:02X}, expected 0x{exp:02X}")
    results["Captured pixels match drawing"] = ok


def save_png(data):
    try:
        from PIL import Image
    except ImportError:
        print("    (pip install pillow to save a PNG)")
        return
    img = Image.new("RGB", (W, H))
    p = img.load()
    for y in range(H):
        for x in range(W):
            v = data[y * W + x]
            p[x, y] = (((v >> 5) & 7) * 255 // 7,
                       ((v >> 2) & 7) * 255 // 7,
                       (v & 3) * 255 // 3)
    img.save("fpga_board_capture.png")
    print("    saved fpga_board_capture.png")


def print_hints(r):
    print("\nHints:")
    if not r.get("LED0 (clock locked)", True):
        print(" - LED0 off: board clock pin/frequency or clk_wiz_0 input setting is wrong.")
    if not r.get("LED1 lit during fills", True):
        print(" - LED1 never lit: UART RX not reaching the FPGA. Try the other /dev/ttyUSB*,")
        print("   and check the uart_rx/uart_tx pins (J13 pins 5/6) and the adapter wiring.")
    if not r.get("LED3 toggled on each flip", True):
        print(" - LED3 not toggling: flip/vsync path issue, or commands not arriving.")
    if not r.get("LED2 lit during dump", True):
        print(" - LED2 never lit: dump button SW7 not seen. Check the constraints and that")
        print("   you hold SW7 for ~1 s (the design debounces for 20 ms).")
    if r.get("LED2 lit during dump", False) and not r.get("Readback complete", True):
        print(" - LED2 lit but no/partial data: uart_tx pin or wrong USB port.")


if __name__ == "__main__":
    main()
