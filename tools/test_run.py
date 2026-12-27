"""Test run: a script plays, VICE stops after a number of game frames (25 a second), saves
screenshots, reports how long frames took, and quits.

python tools/test_run.py OUT.png [--frames F[,F2...]] [--script "60:R 20:RF 30:-"] [--start N] [--dump FILE]

Script steps are frames:input, input from L R F B, '-' for nothing; the last one holds.
A is an auto-driver: flat out, down the middle.
--start N starts on piece N of the track. With several --frames, OUT-F.png for each.
Run build.bat first: this uses the data it leaves in gen/. Runs can go side by side.
A dump is $0000-$1FFF with no load address."""
import argparse
import os
import re
import socket
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ACME = r"C:\app\acme\acme.exe"
XVIC = r"C:\app\vice3.10\bin\xvic.exe"
BITS = {"B": 0x10, "L": 0x02, "F": 0x01, "R": 0x04, "-": 0, "A": 0x80}
PORT = 20000 + os.getpid() % 20000     # each run has its own port and files: they can go side by side
TAG = f"debug{os.getpid()}"


def script_bytes(text):
    out = []
    for step in text.split():
        k, keys = step.split(":")
        k, v = int(k), sum(BITS[c] for c in keys)
        while k > 0:
            out += [min(k, 254), v]
            k -= 254
    if len(out) > 250:
        sys.exit("script too long")
    return out + [0]


def build(script, start, defines):
    def go(*cmd):
        r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
        if r.returncode:
            sys.exit(r.stdout + r.stderr)
    go(ACME, "-f", "cbm", f"-DSTART={start}", *[f"-D{d}" for d in defines],
       "-o", f"gen/{TAG}.prg", "-l", f"gen/{TAG}.txt", f"-DDEBUG=1", "game.asm")
    lab = open(os.path.join(ROOT, "gen", TAG + ".txt")).read()
    return {m[0]: int(m[1], 16) for m in re.findall(r"^\s*(\w+)\s*=\s*\$([0-9a-fA-F]+)", lab, re.M)}


class Mon:
    def __init__(self):
        for _ in range(200):
            try:
                self.s = socket.create_connection(("127.0.0.1", PORT), timeout=1)
                self.s.settimeout(0.3)
                return
            except OSError:
                time.sleep(0.1)
        sys.exit("no remote monitor")

    def talk(self, cmd, wait=None, timeout=20):
        if cmd:
            self.s.sendall((cmd + "\n").encode())
        buf, end = "", time.time() + timeout
        while time.time() < end:
            try:
                buf += self.s.recv(4096).decode(errors="replace")
            except socket.timeout:
                pass
            if (wait in buf) if wait else re.search(r"\(C:\$[0-9a-f]{4}\) $", buf):
                break
        return buf

    def mem(self, a, b):
        t = self.talk(f"m {a:04x} {b:04x}")
        out = []
        for row in re.findall(r">C:[0-9a-f]{4}\s+((?:[0-9a-f]{2}\s+)+)", t):
            out += [int(x, 16) for x in row.split()]
        return out[:b - a + 1]


def run(out, frames, script="1:-", start=0, dump=None, defines=()):
    lab = build(script, start, defines)
    mon = os.path.join(ROOT, "gen", TAG + ".mon")
    with open(mon, "w") as f:
        f.write("break e5cf\n")
    proc = subprocess.Popen([XVIC, "-default", "-minimized", "-pal", "-memory", "8k", "-warp", "-silent", "+sound", "-remotemonitor", "-remotemonitoraddress", f"ip4://127.0.0.1:{PORT}",
                             "-moncommands", mon],
                            cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    res = []
    try:
        m = Mon()
        m.talk("")
        m.talk("delete")
        # straight into memory, unpacked. (With 8K, so that a build that's too big can still be tried.)
        m.talk(f'load "{ROOT}/gen/{TAG}.prg" 0'.replace("\\", "/"))
        m.talk("f 2f00 2fff 00")
        sc = script_bytes(script)
        for i in range(0, len(sc), 32):
            m.talk(f"> {lab['dbg_script'] + i:04x} " + " ".join(f"{b:02x}" for b in sc[i:i + 32]))
        m.talk(f"r pc = {lab['init']:04x}")
        for f in frames:
            # the frame counter's compare, patched for each stop
            m.talk(f"> {lab['dbg_cmp_lo'] + 1:04x} {f & 255:02x}")
            m.talk(f"> {lab['dbg_cmp_hi'] + 1:04x} {f >> 8:02x}")
            m.talk(f"break {lab['dbg_stop']:04x}")
            for _ in range(5):          # (now and then it stops early, before the breakpoint)
                m.s.sendall(b"x\n")
                m.talk(None, wait="(Stop on", timeout=30)
                m.talk("")
                z = m.mem(0x2FF2, 0x2FFA)
                if len(z) == 9 and z[0] | z[1] << 8 == f:
                    break
            if len(z) < 9 or z[0] | z[1] << 8 != f:
                sys.exit(f"didn't stop at frame {f}: {z}")
            path = os.path.abspath(out if len(frames) == 1 else out.replace(".png", f"-{f}.png")).replace("\\", "/")
            m.talk(f'screenshot "{path}" 2')
            res.append(dict(frame=f, late=z[3], max=z[4] | z[5] << 8, at=z[6] | z[7] << 8, path=path))
            print(res[-1], flush=True)
        if dump:
            m.talk(f'bsave "{os.path.abspath(dump)}" 0 0000 1fff'.replace("\\", "/"))
        m.s.sendall(b"quit\n")
        proc.wait(timeout=20)
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()
        for e in (".a", ".prg", ".txt", ".mon"):
            os.path.exists(p := os.path.join(ROOT, "gen", TAG + e)) and os.remove(p)
    return res


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--frames", default="200")
    ap.add_argument("--script", default="1:-")
    ap.add_argument("--start", type=int, default=0)
    ap.add_argument("--dump")
    ap.add_argument("--define", action="append", default=[])
    a = ap.parse_args()
    run(a.out, [int(x) for x in a.frames.split(",")], a.script, a.start, a.dump, a.define)
