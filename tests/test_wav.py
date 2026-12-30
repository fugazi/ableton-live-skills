"""Runs wav.py as a command on small files made here, with known levels."""
import math
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "skills" / "ableton-live" / "scripts" / "wav.py"
RATE = 8000


def tone(seconds, level, hz=100, shift=0.0, dc=0.0, rate=RATE):
    top = 10 ** (level / 20)
    return [dc + top * math.sin(2 * math.pi * hz * i / rate + shift) for i in range(round(seconds * rate))]


def wav(path, left, right=None, bits=24, kind=1, rate=RATE, size=None, extensible=False):
    channels = 1 if right is None else 2
    values = left if right is None else [x for pair in zip(left, right) for x in pair]
    if kind == 3:
        data = struct.pack(f"<{len(values)}f", *values)
    else:
        full = 2 ** (bits - 1)
        data = b"".join(max(min(round(x * full), full - 1), -full).to_bytes(bits // 8, "little", signed=True) for x in values)
    frame = channels * bits // 8
    fmt = struct.pack("<HHIIHH", 0xFFFE if extensible else kind, channels, rate, rate * frame, frame, bits)
    if extensible:
        fmt += struct.pack("<HHIH14s", 22, bits, 0, kind, b"\0" * 14)
    junk = b"JUNK" + struct.pack("<I", 3) + b"abc\0"                    # odd sizes carry a padding byte
    body = b"WAVE" + junk + b"fmt " + struct.pack("<I", len(fmt)) + fmt
    body += b"data" + struct.pack("<I", len(data) if size is None else size) + data
    path.write_bytes(b"RIFF" + struct.pack("<I", len(body)) + body)
    return str(path)


class Wav(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)

    def run_wav(self, *args, ffmpeg=False):
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
        if not ffmpeg:
            env["PATH"] = str(self.home)
        return subprocess.run([sys.executable, str(SCRIPT), *args], env=env, timeout=60, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, encoding="utf-8")

    def ok(self, *args, **kw):
        r = self.run_wav(*args, **kw)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def fails(self, text, *args):
        r = self.run_wav(*args)
        self.assertNotEqual(r.returncode, 0, r.stdout)
        self.assertNotIn("Traceback", r.stderr)
        self.assertIn(text, r.stderr)

    def test_every_format_gives_the_same_levels(self):
        x = tone(2, -6)
        for n, (bits, kind, ext) in enumerate(((16, 1, False), (24, 1, False), (32, 1, False), (32, 3, False), (24, 1, True))):
            with self.subTest(bits=bits, kind=kind, extensible=ext):
                out = self.ok(wav(self.home / f"{n}.wav", x, x, bits, kind, extensible=ext), "--bpm", "120")
                for text in (f"{bits}-bit" + (" float" if kind == 3 else ""), "8 kHz, stereo, 0:02.0, 1.00 bars",
                             "Sample peak -6.0 dBFS", "RMS -9.0 dB", "loses 0.00 dB, correlation 1.00", "ffmpeg is not installed"):
                    self.assertIn(text, out)

    def test_mono_balance_and_dc(self):
        out = self.ok(wav(self.home / "a.wav", tone(1, -6), tone(1, -12, shift=math.pi / 2)))
        self.assertIn("correlation 0.00", out)
        self.assertIn("loses 3.01 dB", out)
        self.assertIn("left/right +6.0", out)
        self.assertNotIn("over -60 dB", out)
        out = self.ok(wav(self.home / "b.wav", tone(1, -6, dc=0.01)))
        self.assertIn("DC offset -40.0 dB  ← over -60 dB", out)
        self.assertNotIn("Mono:", out)

    def test_start_and_end(self):
        path = wav(self.home / "a.wav", [0.0] * RATE + tone(1, -6))
        out = self.ok(path)
        self.assertIn("Starts at silence", out)
        self.assertIn("ends at -6.0 dB (last 50 ms)  ← the end may be cut", out)
        self.assertNotIn("may be cut", self.ok(wav(self.home / "b.wav", tone(1, -6) + [0.0] * RATE)))

    def test_sections_and_comparison_without_ffmpeg(self):
        x = tone(4, -20) + tone(4, -10)                                       # 120 BPM: two bars each
        a, b = wav(self.home / "a.wav", x, x), wav(self.home / "b.wav", [v / 2 for v in x], [v / 2 for v in x])
        out = self.ok(a, "--bpm", "120", "--sections", "1,3", "--against", b)
        self.assertIn("RMS +6.0 dB", out)
        self.assertRegex(out, r"1–2 +0:00\.0 +-23\.0 +-20\.0 +0\.00 dB +\+6\.0 dB")
        self.assertRegex(out, r"3–4 +0:04\.0 +-13\.0 +-10\.0")
        self.assertIn("lengths differ by +4.00 s", self.ok(a, "--against", wav(self.home / "c.wav", x[:4 * RATE])))

    def test_other_meters(self):
        self.assertIn("2.00 bars", self.ok(wav(self.home / "a.wav", tone(3, -6)), "--bpm", "120", "--meter", "6/8"))

    def test_unfinished_header(self):
        """Some programs leave the size of the audio at zero or at its maximum."""
        for n, size in enumerate((0, 0xFFFFFFFF)):
            self.assertIn("0:01.0", self.ok(wav(self.home / f"{n}.wav", tone(1, -6), size=size)))

    def test_problems(self):
        good = wav(self.home / "a.wav", tone(1, -6))
        (self.home / "text.wav").write_bytes(b"not audio at all")
        (self.home / "cut.wav").write_bytes(Path(good).read_bytes()[:40])
        self.fails("is not a WAV file", str(self.home / "text.wav"))
        self.fails("has no audio", str(self.home / "cut.wav"))
        self.fails("has no audio", wav(self.home / "empty.wav", []))
        self.fails("16, 24 or 32 bits", wav(self.home / "8.wav", [0.0] * 8, bits=8))
        self.fails("ERROR", str(self.home / "missing.wav"))
        self.fails("needs --bpm", good, "--sections", "1")
        self.fails("Bars start at 1", good, "--sections", "0,4", "--bpm", "120")
        self.fails("separated by commas", good, "--sections", "a", "--bpm", "120")
        self.fails("20 to 999", good, "--bpm", "0")
        self.fails("4/4 or 6/8", good, "--bpm", "120", "--meter", "4")

    @unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
    def test_loudness_and_tone(self):
        """A 1 kHz tone in both channels reads its peak level in LUFS, by the definition of the scale."""
        loud, quiet = tone(8, -20, 1000, rate=48000), tone(8, -30, 1000, rate=48000)
        a = wav(self.home / "a.wav", loud + quiet, loud + quiet, rate=48000)
        out = self.ok(a, "--bpm", "120", "--sections", "1,5", ffmpeg=True)
        self.assertIn("true peak -20.0 dBTP", out)
        self.assertRegex(out, r"1–4 +0:00\.0 +-20\.0 ")
        self.assertRegex(out, r"5–8 +0:08\.0 +-30\.0 ")
        low = [x + y for x, y in zip(loud, tone(8, -20, 80, rate=48000))]
        out = self.ok(wav(self.home / "b.wav", low, low, rate=48000), "--against",
                      wav(self.home / "c.wav", loud, loud, rate=48000), ffmpeg=True)
        self.assertRegex(out, r"60–120 +Hz.*\+\d\d\.\d dB")
        self.assertRegex(out, r"400–2000 +Hz.*-\d\.\d dB")

    @unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
    def test_silence(self):
        out = self.ok(wav(self.home / "a.wav", [0.0] * 48000 * 2, rate=48000), "--bpm", "120", ffmpeg=True)
        self.assertIn("Sample peak silence", out)


if __name__ == "__main__":
    unittest.main()
