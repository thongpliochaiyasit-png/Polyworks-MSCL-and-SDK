"""Show exactly what MarCom (Virtual Interface Box) or a Mahr gauge sends on a COM port.

Use it BEFORE the plug-in, to confirm the port and the text format:

    pip install pyserial
    python tools\\mahr_serial_probe.py --list
    python tools\\mahr_serial_probe.py COM12             # 9600 8N1 by default
    python tools\\mahr_serial_probe.py COM12 --baud 4800 --parity E --bits 7 --stop 2

Press DATA on the caliper a few times. Every received line is printed raw (repr) and as the plug-in's
parser would read it, and saved to tools\\mahr_serial_probe.log. Send that log back if a value is not
recognised. Ctrl+C to stop.
"""
from __future__ import annotations

import argparse
import datetime as dt
import pathlib
import re
import sys

# Same rules as mahr_plugin/src/MahrGauge.Core/MarComLineParser.cs
_PATTERN = re.compile(
    r"^\s*(?:[A-Za-z]{0,3}\s*(?:(?P<c1>\d{1,3})\s*[:;=\t]\s*|(?P<c2>\d{1,3})\s+(?=[+-]?\s*\d)|(?P<c3>\d{1,3})(?=[+-])))?"
    r"(?P<sign>[+-])?\s*(?P<num>\d+(?:[.,]\d+)?|[.,]\d+)\s*(?P<unit>mm|inch|in|\")?\s*$",
    re.IGNORECASE,
)


def parse(line: str):
    m = _PATTERN.match(line.strip().strip("\x00\x02\x03"))
    if not m:
        return None
    v = float(m["num"].replace(",", "."))
    if m["sign"] == "-":
        v = -v
    ch = m["c1"] or m["c2"] or m["c3"]
    return v, (int(ch) if ch else None), (m["unit"] or "").lower()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("port", nargs="?")
    ap.add_argument("--list", action="store_true", help="list COM ports and exit")
    ap.add_argument("--baud", type=int, default=9600)
    ap.add_argument("--bits", type=int, default=8, choices=[5, 6, 7, 8])
    ap.add_argument("--parity", default="N", choices=list("NEOMS"))
    ap.add_argument("--stop", type=float, default=1, choices=[1, 1.5, 2])
    ap.add_argument("--request", default="", help=r"text to send every --every seconds, e.g. '?\r'")
    ap.add_argument("--every", type=float, default=0)
    a = ap.parse_args()

    try:
        import serial
        from serial.tools import list_ports
    except ImportError:
        print("pyserial is missing: pip install pyserial")
        return 2

    if a.list or not a.port:
        for p in list_ports.comports():
            print(f"{p.device:8} {p.description}")
        return 0

    log = pathlib.Path(__file__).with_name("mahr_serial_probe.log")
    req = a.request.encode().decode("unicode_escape").encode("latin-1") if a.request else b""
    s = serial.Serial(a.port, a.baud, bytesize=a.bits, parity=a.parity, stopbits=a.stop, timeout=0.2)
    s.dtr = True
    s.rts = True
    print(f"Listening on {a.port} {a.baud} {a.bits}{a.parity}{a.stop:g} ... press DATA on the gauge (Ctrl+C to stop)")
    buf = b""
    last_req = 0.0
    with log.open("a", encoding="utf-8") as f:
        f.write(f"\n# {dt.datetime.now():%Y-%m-%d %H:%M:%S} {a.port} {a.baud} {a.bits}{a.parity}{a.stop:g}\n")
        try:
            while True:
                now = dt.datetime.now().timestamp()
                if req and a.every > 0 and now - last_req >= a.every:
                    s.write(req)
                    last_req = now
                chunk = s.read(256)
                if not chunk:
                    continue
                f.write(f"bytes {chunk!r}\n")
                buf += chunk
                while True:
                    m = re.search(rb"[\r\n]", buf)
                    if not m:
                        break
                    raw, buf = buf[: m.start()], buf[m.end():]
                    if not raw:
                        continue
                    text = raw.decode("latin-1")
                    res = parse(text)
                    msg = f"{dt.datetime.now():%H:%M:%S.%f}"[:-3] + f"  raw={raw!r}  ->  " + (
                        f"value={res[0]} channel={res[1]} unit={res[2] or '-'}" if res else "NOT RECOGNISED")
                    print(msg)
                    f.write(msg + "\n")
                    f.flush()
        except KeyboardInterrupt:
            pass
    print(f"Saved to {log}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
