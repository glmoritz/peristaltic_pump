#!/usr/bin/env python3
"""Check the soldered board over USB, WITHOUT a motor (about 45 s).

    python3 scripts/board_check.py [/dev/ttyACM0]

Opening the port resets the pump. Power for the full check: JP1 pulled, USB
plugged in, 19 V on J1. Without the 19 V only the UART echo is checked.
Needs firmware with the `tmc` shell command. Never plug or unplug a motor
while the 19 V is on.
"""

import re
import sys
import time

import serial

ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
USTEPS_PER_TABLE = 32  # 1/8 steps in the driver's 1024-entry sine table
MSCNT_PER_USTEP = 32

results = []


def check(name, ok, detail=""):
    results.append(ok)
    print(f"{'PASS' if ok else 'FAIL'}  {name}{': ' + detail if detail else ''}")
    return ok


def info(name, detail):
    print(f"info  {name}: {detail}")


class Pump:
    def __init__(self, port):
        self.s = serial.Serial()
        self.s.port = port
        self.s.baudrate = 115200
        self.s.timeout = 0.05
        self.s.dtr = False
        self.s.rts = False
        self.s.open()

    def read_until(self, pattern, timeout):
        end = time.monotonic() + timeout
        text = ""
        while time.monotonic() < end:
            text = text + self.s.read(4096).decode("latin1")
            clean = ANSI.sub("", text)
            if re.search(pattern, clean):
                return clean, True
        return ANSI.sub("", text), False

    def cmd(self, line, pattern, timeout=3):
        self.s.reset_input_buffer()
        self.s.write(line.encode() + b"\r\n")
        return self.read_until(pattern, timeout)

    def tmc(self, sub="status"):
        """-> (result code or None, {key: int}, raw text)"""
        text, _ = self.cmd(f"tmc {sub}", r"tmc result=-?\d+[^\n]*\n")
        regs = {}
        for line in re.findall(r"^tmc (.*)$", text, re.M):
            for key, val in re.findall(r"(\w+)=(-?\w+)", line):
                try:
                    regs[key] = int(val, 0)
                except ValueError:
                    pass
        return regs.pop("result", None), regs, text

    def wait_flow(self, want, timeout):
        """Poll `tmc status` until want(flow) holds."""
        end = time.monotonic() + timeout
        regs = {}
        while time.monotonic() < end:
            res, regs, _ = self.tmc()
            if res == 0 and want(regs["flow"]):
                return regs, True
            time.sleep(0.3)
        return regs, False


def main():
    p = Pump(sys.argv[1] if len(sys.argv) > 1 else "/dev/ttyACM0")

    # The reset on opening is not guaranteed: probe the shell either way.
    p.read_until(r"ctl_task: state", 5)
    text, up = p.cmd("pump status", r"firmware +\d")
    if not check("ESP32 runs the pump firmware", up):
        return 1
    m = re.search(r"L \w+ \(raw (\w+)\)  H \w+ \(raw (\w+)\)", text)
    if m:
        info("level inputs", f"L {m[1]}, H {m[2]} (open terminal = wet, 5 V on it = dry)")

    try:
        p.cmd("cmnd Manual 0 100", r"\}")
        res, regs, text = p.tmc()
        if res is None:
            check("firmware has the tmc command", False, "flash the current firmware")
            return 1
        if res != 0:
            echo_ok = res == -11
            check("UART echo (IO5, R1, IO10)", echo_ok)
            check("TMC2209 answers", False,
                  "normal if the 19 V is off; else the L6-Q6 link, S6 or the driver" if echo_ok else "")
            print(text.strip())
            return 1
        check("UART echo (IO5, R1, IO10)", True)
        check("TMC2209 answers", regs["version"] == 0x21, f"version 0x{regs['version']:02x}")
        res, _, _ = p.tmc("write-test")
        check("TMC2209 accepts a write", res == 0)

        good = 0
        for _ in range(20):
            res, _, _ = p.tmc()
            good += res == 0
        check("UART is reliable", good == 20, f"{good}/20 status reads")

        stop, ok = p.wait_flow(lambda f: f == 0, 20)
        if not check("firmware stops the motor", ok):
            return 1
        time.sleep(0.5)
        _, stop, _ = p.tmc()
        check("EN high when stopped (IO21, R2)", stop.get("enn") == 1)
        check("DIR strapped low", stop.get("dir") == 0)
        check("MS1, MS2 low (8 microsteps)", stop.get("ms1") == 0 and stop.get("ms2") == 0)
        check("charge pump and driver error flags clear", stop.get("gstat", 7) & 0b110 == 0,
              f"gstat 0x{stop.get('gstat', 0):x}")

        p.cmd("cmnd Manual 1500 60", r"\}")
        run, ok = p.wait_flow(lambda f: f > 300, 20)
        check("EN low when running", ok and run["enn"] == 0)
        time.sleep(2)
        _, run, _ = p.tmc()
        drv = run.get("drv_status", 0)
        check("no short on the motor outputs", drv & 0x3C == 0, f"DRV_STATUS 0x{drv:08x}")
        check("no overtemperature", drv & 0x3 == 0)
        info("open load A/B", f"{drv >> 6 & 1}/{drv >> 7 & 1} (1 is normal without a motor)")

        p.cmd("cmnd Manual 0 60", r"\}")
        _, ok = p.wait_flow(lambda f: f == 0, 20)
        time.sleep(0.5)
        _, end, _ = p.tmc()
        sent = end.get("usteps", 0) - stop.get("usteps", 0)
        moved = (end.get("mscnt", 0) - stop.get("mscnt", 0)) % 1024
        # The table may be walked up or down; 1 step of slack for the snapshot.
        diffs = [(moved - sign * sent * MSCNT_PER_USTEP) % 1024 for sign in (1, -1)]
        off = min(min(d, 1024 - d) for d in diffs) // MSCNT_PER_USTEP
        check("STEP pulses all counted by the driver", ok and sent > 100 and off <= 1,
              f"{sent} sent, off by {off} (modulo {USTEPS_PER_TABLE})")
    finally:
        p.cmd("cmnd Auto", r"\}")
    return 0


if __name__ == "__main__":
    rc = main()
    print(f"\n{sum(results)} of {len(results)} checks passed")
    sys.exit(rc or (0 if all(results) else 1))
