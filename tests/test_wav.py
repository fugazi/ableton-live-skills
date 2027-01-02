"""Runs wav.py as a command on small files made here, with known levels."""
import importlib.util
import math
import os
import random
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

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

    def chain(self, after, before, *args, bits=24):
        """The first row under Chain, as numbers: change of the hits, and what was added in each band."""
        out = self.ok(wav(self.home / "after.wav", after, bits=bits), "--against", wav(self.home / "before.wav", before, bits=bits),
                      "--bpm", "120", "--chain", *args)
        row = re.search(r"^Chain.*\n +\d+–\d+ +(\S+)(?: dB)? +(\S+)(?: dB)? +(\S+)", out, re.M)
        self.assertIsNotNone(row, out)
        return [float(v) if re.fullmatch(r"[+-]?[\d.]+", v) else v for v in row.groups()], out

    def test_chain_ignores_gain_and_delay_but_finds_what_was_added(self):
        rng = random.Random(1)
        noise = lambda: [rng.uniform(-0.2, 0.2) for _ in range(8 * RATE)]
        x, dirt = noise(), noise()
        for late in (0, 7, -7):
            with self.subTest(late=late):
                moved = ([0.0] * late + x[:-late]) if late > 0 else x[-late:] + [0.0] * -late
                (hits, low, high), out = self.chain([2 * v for v in moved], x)
                self.assertAlmostEqual(hits, 0, delta=0.2)
                for v in (low, high):
                    self.assertTrue(v == "none" or v < -60, out)
                self.assertNotIn("do not look like the same audio", out)
                # A tenth of the amplitude is 20 dB less
                (_, low, high), _ = self.chain([2 * (v + d / 10) for v, d in zip(moved, dirt)], x)
                self.assertAlmostEqual(low, -20, delta=1.5)
                self.assertAlmostEqual(high, -20, delta=1.5)

    def test_chain_measures_flattened_hits(self):
        """A click over a quiet tone: with half the click, its peak is almost 6 dB closer to the level."""
        x = tone(8, -30)
        loud, soft = list(x), list(x)
        for i in range(0, len(x), RATE // 2):
            loud[i], soft[i] = 0.5, 0.25
        (hits, _, _), _ = self.chain(soft, loud)
        level = lambda click: 10 * math.log10(0.001 / 2 + click ** 2 / (RATE / 2))
        self.assertAlmostEqual(hits, -6.02 - level(0.25) + level(0.5), delta=0.1)

    def test_chain_reads_every_point_of_the_beat(self):
        """Noise added in the first quarter of each beat. With as many readings as beats, even steps would always land
        on the noise, or never."""
        spec = importlib.util.spec_from_file_location("wav_script", SCRIPT)
        script = importlib.util.module_from_spec(spec)
        with mock.patch.object(sys, "dont_write_bytecode", True):
            spec.loader.exec_module(script)
        rng, beat, script.FRAMES = random.Random(3), 10000, 120
        x = [rng.uniform(-0.2, 0.2) for _ in range((script.FRAMES - 1) * beat + script.SIZE)]
        y = [v + rng.uniform(-0.2, 0.2) if i % beat < beat // 4 else v for i, v in enumerate(x)]
        paths = [Path(wav(self.home / f"{n}.wav", v, bits=16)) for n, v in (("y", y), ("x", x))]
        after, before = map(script.read, paths)
        with open(paths[0], "rb") as fa, open(paths[1], "rb") as fb:
            found = script.added(fa, after, fb, before, 0, len(x), 0)
        for v in found:                                                       # a quarter of the power: 0.25 / 1.25
            self.assertAlmostEqual(v, -7, delta=1)

    def test_chain_problems(self):
        rng = random.Random(2)
        noise = lambda: [rng.uniform(-0.2, 0.2) for _ in range(8 * RATE)]
        self.assertIn("do not look like the same audio", self.chain(noise(), noise())[1])
        (hits, low, high), out = self.chain([0.0] * RATE * 4, [0.0] * RATE * 4)
        self.assertEqual([hits, low, high], ["–"] * 3, out)
        tiny = wav(self.home / "tiny.wav", [0.1] * 3)
        self.assertIn("–", self.ok(tiny, "--against", tiny, "--bpm", "120", "--chain"))
        a, slow = wav(self.home / "a.wav", tone(1, -6)), wav(self.home / "b.wav", tone(1, -6), rate=4000)
        self.assertIn("–", self.ok(a, "--against", a, "--bpm", "120", "--chain"))       # too short to compare
        self.fails("needs --against", a, "--chain", "--bpm", "120")
        self.fails("needs --against", a, "--chain", "--against", a)
        self.fails("same sample rate", a, "--chain", "--against", slow, "--bpm", "120")

    def music(self, seconds, seed=5):
        """Noise that changes level every quarter of a second, so that each moment is different."""
        rng = random.Random(seed)
        return [level * rng.uniform(-1, 1) for _ in range(seconds * 4) for level in [rng.uniform(0.05, 0.5)] for _ in range(RATE // 4)]

    def same(self, final, approved, **kw):
        return self.ok(wav(self.home / "final.wav", final, **kw), "--same", wav(self.home / "approved.wav", approved))

    def test_same_audio(self):
        x = self.music(24)
        out = self.same(x, x)
        for text in ("Starts at the same sample", "Difference between them: nothing", "\nThe same audio\n"):
            self.assertIn(text, out)
        out = self.same([0.0] * 20011 + x + [0.0] * 800, x)                   # far beyond one window, and not a whole step
        for text in ("Starts 2.501 s later", "2.501 s more at the start: silence", "0.100 s more at the end: silence",
                     "Difference between them: nothing", "\nThe same audio\n"):
            self.assertIn(text, out)
        self.assertIn("The same audio, apart from rounding or dither", self.same(x, x, bits=16))
        self.assertIn("The same audio", self.same(x, x, bits=32, kind=3))
        self.assertIn("The same audio at another level: -1.00 dB", self.same([v * 10 ** (-1 / 20) for v in x], x))

    def test_same_finds_what_changed(self):
        x = self.music(24)
        edited = x[:13 * RATE] + [v * 0.9 for v in x[13 * RATE:14 * RATE]] + x[14 * RATE:]
        out = self.same(edited, x)
        self.assertIn("NOT the same audio. They differ most at 0:10.0–0:20.0", out)
        self.assertIn("1 of 3 blocks", out)
        for final, where in ((x[:-3 * RATE], "approved.wav has 3.000 s more at the end"),
                             (x[3 * RATE:], "approved.wav has 3.000 s more at the start")):
            out = self.same(final, x)
            self.assertIn(where, out)
            self.assertIn("← not silence", out)
            self.assertIn("one is missing a part", out)
        self.assertIn("NOT the same audio: all of it is different", self.same(self.music(24, seed=6), x))
        self.assertIn("NOT the same audio: all of it is different", self.same([-v for v in x], x))
        silence = [0.0] * RATE
        self.assertIn("The same audio", self.same(silence, silence))

    def test_album_without_ffmpeg(self):
        a = wav(self.home / "one.wav", [0.0] * RATE + tone(2, -6) + [0.0] * (RATE // 2))
        b = wav(self.home / "two.wav", tone(2, -12), tone(2, -12), bits=16)
        out = self.ok(a, b, "--album")
        self.assertRegex(out, r"one +0:03\.5 +-\d+\.\d +-6\.0 +\S+ +1\.0 s, 0\.5 s")
        self.assertRegex(out, r"two +0:02\.0 +-15\.0 +-12\.0 +\S+ +0\.0 s, 0\.0 s")
        for text in ("do not share one format: one 24-bit 8 kHz mono, two 16-bit 8 kHz", "two: the end may be cut", "ffmpeg is not installed"):
            self.assertIn(text, out)
        self.assertNotIn("one: the end", out)
        self.assertEqual(self.ok(str(self.home / "*.wav"), "--album"), out)

    @unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
    def test_album(self):
        """Two tracks with the same full sections: a long quiet break lowers the integrated loudness, not the loud part."""
        full, rest = tone(6, -20, 1000, rate=48000), tone(6, -28, 1000, rate=48000)
        bright = [x + y for x, y in zip(tone(12, -23, 1000, rate=48000), tone(12, -23, 8000, rate=48000))]
        a = wav(self.home / "a.wav", full * 2, full * 2, rate=48000)
        b = wav(self.home / "b.wav", full + rest, full + rest, rate=48000)
        out = self.ok(a, b, "--album", ffmpeg=True)
        self.assertRegex(out, r"(?m)^a +0:12\.0 +-20\.0 +-20\.0 +-20\.0 ")
        self.assertRegex(out, r"(?m)^b +0:12\.0 +-2[1-3]\.\d +-20\.[0-4] +-20\.0 ")
        self.assertIn("Full sections: 0.", out)
        out = self.ok(a, wav(self.home / "c.wav", bright, bright, rate=48000), "--album", ffmpeg=True)
        high = float(re.findall(r"(?m)^c .*", out)[1].split()[-1])
        self.assertGreater(high, 10)

    def test_modes_that_do_not_combine(self):
        a, b = (wav(self.home / f"{n}.wav", tone(1, -6)) for n in "ab")
        slow, wide = wav(self.home / "s.wav", tone(1, -6), rate=4000), wav(self.home / "w.wav", tone(1, -6), tone(1, -6))
        self.fails("only with --album", a, b)
        self.fails("two files or more", a, "--album")
        self.fails("goes alone", a, "--same", b, "--bpm", "120")
        self.fails("goes alone", a, b, "--album", "--against", b)
        self.fails("goes alone", a, "--same", b, "--album")
        self.fails("same sample rate", a, "--same", slow)
        self.fails("same number of channels", a, "--same", wide)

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
