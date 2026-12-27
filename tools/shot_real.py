"""python tools/shot_real.py OUT.png SECONDS : the finished vicdrive.prg on an unexpanded machine, loaded
the way a person would, with a screenshot after that long."""
import os, subprocess, sys
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
subprocess.run([r"C:\app\vice3.10\bin\xvic.exe", "-default", "-minimized", "-pal", "-memory", "none", "-warp", "+sound", "-silent",
                "-limitcycles", str(int(float(sys.argv[2]) * 1108405)), "-exitscreenshot", os.path.abspath(sys.argv[1]),
                "-autostart", os.path.join(R, "vicdrive.prg")], timeout=50, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
