"""python tools/wavinfo.py FILE.wav : loudness and strongest pitches, second by second."""
import sys, numpy as np
d = open(sys.argv[1], "rb").read()      # (VICE leaves the header unfinished: 44100 Hz, 16 bits, mono)
r = 44100
a = np.frombuffer(d[44:len(d) & ~1], "<i2").astype(float)
print(f"{len(a) / r:.1f} s, peak {abs(a).max() if len(a) else 0:.0f}")
for t in range(int(len(a) / r)):
    s = a[t * r:(t + 1) * r]
    f = abs(np.fft.rfft((s - s.mean()) * np.hanning(len(s))))
    print(t, int(s.std()), sorted(np.argsort(f[:2000])[-5:].tolist()))
