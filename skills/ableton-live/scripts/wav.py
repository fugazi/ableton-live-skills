#!/usr/bin/env python3
"""Measure an exported WAV, and compare it with another one. It only reads, and Live can be closed.

  wav.py FILE                                     format, peak, DC offset, mono, start and end
  wav.py FILE --bpm 120                           the same, plus a row for every 16 bars
  wav.py FILE --bpm 120 --sections 1,17,49,81     a row for each section, given the bars where they start
  wav.py FILE --against OTHER.wav [--bpm 120]     the difference in loudness, tone and sections
  wav.py MASTER --against PREMASTER --bpm 120 --chain
                                                  also what the chain does to the hits, and how much it distorts

Standard library only. Loudness (LUFS), true peak, loudness range and tone need ffmpeg installed; without
it, the rest is still measured and the output says what is missing.
"""
import argparse
import cmath
import math
import random
import re
import shutil
import struct
import subprocess
import sys
from array import array
from concurrent.futures import ThreadPoolExecutor
from operator import mul
from pathlib import Path
from statistics import median

STEP = 0.1                                         # seconds: the grid of every measurement
BANDS = ((20, 60), (60, 120), (120, 400), (400, 2000), (2000, 6000), (6000, 18000))
DIRT = BANDS[2:4]                                  # where distortion of kick and bass is heard
SIZE = 4096                                        # samples of each spectrum
FRAMES = 400                                       # spectra per section, spread over it


class WavError(Exception):
    pass


def db(x, floor=-120.0):
    return max(20 * math.log10(x), floor) if x > 0 else floor


def power_db(x):
    return db(math.sqrt(max(x, 0)))


def show(x, unit="", sign=False):
    if x is None:
        return "–"
    return "silence" if x <= -120 else f"{x:{'+' if sign else ''}.1f}{unit}"


# ── Samples ────────────────────────────────────────────────────────────────
def header(f, name):
    """Format of the file, leaving it at the first sample. The wave module rejects float and 24-bit extensible files."""
    riff = f.read(12)
    if len(riff) < 12 or riff[:4] not in (b"RIFF", b"RF64") or riff[8:] != b"WAVE":
        raise WavError(f"{name} is not a WAV file")
    fmt = None
    while True:
        head = f.read(8)
        if len(head) < 8:
            raise WavError(f"{name} has no audio")
        kind, size = head[:4], struct.unpack("<I", head[4:])[0]
        if kind == b"data":
            break
        body = f.read(size + size % 2)
        if kind == b"fmt ":
            fmt = body
    if fmt is None:
        raise WavError(f"{name} does not say its format")
    code, channels, rate, _, _, bits = struct.unpack("<HHIIHH", fmt[:16])
    if code == 0xFFFE and len(fmt) >= 26:          # extensible: the real format comes later
        code = struct.unpack("<H", fmt[24:26])[0]
    if (code, bits) not in ((1, 16), (1, 24), (1, 32), (3, 32)) or channels not in (1, 2):
        raise WavError(f"{name}: only mono or stereo WAV of 16, 24 or 32 bits is supported")
    left = Path(f.name).stat().st_size - f.tell()  # some exports leave the size at zero or at its maximum
    size = min(size, left) if size else left
    return dict(rate=rate, channels=channels, bits=bits, float=code == 3, frames=size // (channels * bits // 8),
                at=f.tell())


def samples(data, bits, is_float):
    """The samples and their full scale."""
    if bits == 24:                                 # to 32 bits, by moving each byte to its place
        wide = bytearray(len(data) // 3 * 4)
        for i in range(3):
            wide[i + 1::4] = data[i::3]
        data, bits = bytes(wide), 32
    out = array("f" if is_float else "h" if bits == 16 else "i")
    out.frombytes(data)
    if sys.byteorder == "big":
        out.byteswap()
    return out, 1.0 if is_float else 2.0 ** (bits - 1)


def read(path):
    """Peaks, sums and products for each step of the file."""
    with open(path, "rb") as f:
        info = header(f, path.name)
        frame, step = info["channels"] * info["bits"] // 8, round(info["rate"] * STEP)
        left, rows = info["frames"], []
        while left > 0:
            data = f.read(min(step, left) * frame)
            n = len(data) // frame
            if not n:
                break
            x, full = samples(data[:n * frame], info["bits"], info["float"])
            l, r = (x[0::2], x[1::2]) if info["channels"] == 2 else (x, x)
            rows.append(dict(n=n, peak=max(max(l), -min(l), max(r), -min(r)) / full, l=sum(l) / full, r=sum(r) / full,
                             ll=sum(map(mul, l, l)) / full ** 2, rr=sum(map(mul, r, r)) / full ** 2,
                             lr=sum(map(mul, l, r)) / full ** 2))
            if len(rows) == 1:
                head = x[:round(info["rate"] * 0.005) * info["channels"]]
                info["first"] = max(map(abs, head)) / full
            left -= n
        if not rows:
            raise WavError(f"{path.name} has no audio")
        f.seek(-min(round(info["rate"] * 0.05), info["frames"]) * frame, 1)
        tail, full = samples(f.read(round(info["rate"] * 0.05) * frame), info["bits"], info["float"])
        info["last"] = max(map(abs, tail)) / full
    info["frames"] = sum(q["n"] for q in rows)
    return dict(info, rows=rows, seconds=info["frames"] / info["rate"], path=path)


def level(rows):
    """RMS, and what is lost when both channels are added to mono."""
    n, ll, rr, lr = (sum(q[k] for q in rows) for k in ("n", "ll", "rr", "lr"))
    stereo, mono = (ll + rr) / 2 / n, (ll + rr + 2 * lr) / 4 / n
    return dict(rms=power_db(stereo), loss=max(power_db(stereo) - power_db(mono), 0.0) if stereo > 1e-12 else 0.0,
                corr=lr / math.sqrt(ll * rr) if ll * rr > 0 else 1.0,
                balance=power_db(ll / n) - power_db(rr / n) if ll * rr > 0 else 0.0)


# ── ffmpeg ─────────────────────────────────────────────────────────────────
def ffmpeg(*args):
    p = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-nostdin", *args], stdout=subprocess.PIPE,
                       stderr=subprocess.PIPE, encoding="utf-8", errors="replace")
    if p.returncode:
        raise WavError("ffmpeg could not measure the file: " + (p.stderr.strip().splitlines() or ["no reason given"])[-1])
    return p.stdout, p.stderr


def loudness(path):
    """Integrated loudness, range and true peak, and the momentary loudness at each step."""
    out, err = ffmpeg("-i", str(path), "-map", "0:a:0", "-af",
                      "ebur128=peak=true:framelog=quiet:metadata=1,ametadata=print:key=lavfi.r128.M:file=-", "-f", "null", "-")
    end = err[err.rfind("Summary:"):]
    find = lambda pattern: re.search(pattern, end, re.S)
    whole, wide, peak = find(r"I:\s+(\S+) LUFS"), find(r"LRA:\s+(\S+) LU"), find(r"Peak:\s+(\S+) dBFS")
    if not (whole and wide and peak):
        raise WavError("This ffmpeg does not report loudness (ebur128); update it")
    blocks = [(float(t), float(m)) for t, m in
              re.findall(r"pts_time:(\S+)\s+lavfi\.r128\.M=(\S+)", out) if m not in ("nan", "-inf")]
    return dict(whole=float(whole.group(1)), range=float(wide.group(1)), peak=float(peak.group(1)), blocks=blocks)


def tone(path):
    """RMS of each band. Steep filters, so the neighbors do not leak in."""
    cuts = "".join(f"[s{i}]highpass=f={a},highpass=f={a},lowpass=f={b},lowpass=f={b},"
                   f"astats=measure_perchannel=none:measure_overall=RMS_level[o{i}];" for i, (a, b) in enumerate(BANDS))
    names = range(len(BANDS))
    graph = f"[0:a:0]asplit={len(BANDS)}" + "".join(f"[s{i}]" for i in names) + ";" + cuts.rstrip(";")
    _, err = ffmpeg("-i", str(path), "-filter_complex", graph,
                    *(x for i in names for x in ("-map", f"[o{i}]", "-f", "null", "-")))
    found = {int(n): value for n, value in re.findall(r"Parsed_astats_(\d+) @[^\]]*\] RMS level dB: (\S+)", err)}
    if len(found) != len(BANDS):
        raise WavError("This ffmpeg does not report the level of each band (astats); update it")
    return [max(float(found[n]), -120.0) for n in sorted(found)]


def gated(blocks):
    """Integrated loudness (ITU-R BS.1770) from the 400 ms blocks of a section."""
    power = lambda values: sum(10 ** (v / 10) for v in values) / len(values)
    loud = [m for m in blocks if m > -70]
    if not loud:
        return None
    gate = 10 * math.log10(power(loud)) - 10
    return 10 * math.log10(power([m for m in loud if m > gate]))


def measure(path, with_ffmpeg):
    path = Path(path).expanduser()
    with ThreadPoolExecutor(3) as pool:
        jobs = [pool.submit(f, path) for f in (read, *((loudness, tone) if with_ffmpeg else ()))]
        w = jobs[0].result()                       # first, so a wrong file gets the clearest message
        loud, bands = (j.result() for j in jobs[1:]) if with_ffmpeg else (None, None)
    return dict(w, loud=loud, bands=bands, all=level(w["rows"]))


# ── What a chain does ──────────────────────────────────────────────────────
def fft(x):
    """Radix 2, for lengths that are powers of two, from 4."""
    n = len(x)
    if n == 4:                                     # most of the time goes in the shortest ones
        a, b, c, d = x
        p, q, r, t = a + c, a - c, b + d, (b - d) * -1j
        return [p + r, q + t, p - r, q - t]
    even, odd = fft(x[0::2]), fft(x[1::2])
    if n not in fft.turns:
        fft.turns[n] = [cmath.exp(-2j * cmath.pi * k / n) for k in range(n // 2)]
    odd = list(map(mul, fft.turns[n], odd))
    return [a + b for a, b in zip(even, odd)] + [a - b for a, b in zip(even, odd)]


fft.turns = {}


def mono(f, w, start, n):
    """n samples from start, with both channels added."""
    frame = w["channels"] * w["bits"] // 8
    f.seek(w["at"] + start * frame)
    x, full = samples(f.read(n * frame), w["bits"], w["float"])
    return [(l + r) / 2 / full for l, r in zip(x[0::2], x[1::2])] if w["channels"] == 2 else [v / full for v in x]


def both(x, y):
    """The spectra of two real signals, from a single transform."""
    n = len(x)
    z = fft([complex(a * h, b * h) for a, b, h in zip(x, y, hann(n))])
    back = [z[0]] + z[:0:-1]
    return [(a + b.conjugate()) / 2 for a, b in zip(z, back)], [(a - b.conjugate()) / 2j for a, b in zip(z, back)]


def hann(n):
    if n not in hann.windows:
        hann.windows[n] = [0.5 - 0.5 * math.cos(2 * math.pi * i / n) for i in range(n)]
    return hann.windows[n]


hann.windows = {}


def delay(fw, w, fo, other):
    """Samples that w arrives later than other: plugins leave a few even when Live compensates them."""
    shared = min(w["frames"], other["frames"])
    n = 1 << min(14, shared.bit_length() - 1)
    if n < 4:
        return 0
    cross = [0j] * n
    for i in range(8):
        start = (shared - n) * i // 7
        x, y = both(mono(fo, other, start, n), mono(fw, w, start, n))
        cross = [c + b * a.conjugate() for c, a, b in zip(cross, x, y)]
    match = [v.real for v in fft([c.conjugate() for c in cross])]
    best = max(range(n), key=match.__getitem__)
    return best - n if best > n // 2 else best


def added(fw, w, fo, other, first, last, late):
    """Power that no gain, delay or fixed EQ of the original explains, next to the signal, for each band of DIRT."""
    first, last = max(first, -late, 0), min(last, other["frames"], w["frames"] - late)
    count = min(FRAMES, (last - first - SIZE) // (SIZE // 2) + 1)
    if count < 8:
        return None
    bins = [range(math.ceil(a * SIZE / w["rate"]), math.ceil(b * SIZE / w["rate"])) for a, b in DIRT]
    lo, hi = bins[0][0], min(bins[-1][-1] + 1, SIZE // 2)
    xx, yy, xy, used = [0.0] * (hi - lo), [0.0] * (hi - lo), [0j] * (hi - lo), 0
    # Even steps can fall in time with the music and always read the same point of the beat
    rng, step = random.Random(1), (last - first - SIZE) / count
    for i in range(count):
        start = first + int((i + rng.random()) * step)
        a, b = mono(fo, other, start, SIZE), mono(fw, w, start + late, SIZE)
        if sum(map(mul, a, a)) / SIZE < 1e-7:      # below -70 dB there is only noise to compare
            continue
        x, y = both(a, b)
        x, y, used = x[lo:hi], y[lo:hi], used + 1
        xx = [s + abs(p) ** 2 for s, p in zip(xx, x)]
        yy = [s + abs(q) ** 2 for s, q in zip(yy, y)]
        xy = [s + q * p.conjugate() for s, p, q in zip(xy, x, y)]
    if used < 8:
        return None
    rest = [max(q - abs(c) ** 2 / p, 0.0) * used / (used - 1) if p > 0 else q for p, q, c in zip(xx, yy, xy)]
    out = []
    for band in bins:
        inside = slice(band[0] - lo, band[-1] + 1 - lo)
        whole = sum(yy[inside])
        out.append(min(power_db(sum(rest[inside]) / whole), 0.0) if whole > 0 else None)
    return out


def hits(w, t0, t1, beat):
    """How far the peak of a beat rises over its level: the median of the section."""
    while beat < 0.4:                              # the grid is too coarse for shorter windows
        beat *= 2
    found = []
    for i in range(int((t1 - t0) / beat + 0.01)):
        rows = w["rows"][round((t0 + i * beat) / STEP):round((t0 + (i + 1) * beat) / STEP)]
        rms = level(rows)["rms"] if rows else -120
        if rms > -70:
            found.append(db(max(q["peak"] for q in rows)) - rms)
    return median(found) if found else None


def chain(w, other, rows, bar, beats):
    """Compare each section of the processed file with the same audio before the chain."""
    if w["rate"] != other["rate"]:
        raise WavError("--chain needs both files at the same sample rate")
    print(f"Chain      {'bars':>9}  {'hits':>8}" + "".join(f"  {f'{a}–{b} Hz':>11}" for a, b in DIRT))
    seen = []
    with open(w["path"], "rb") as fw, open(other["path"], "rb") as fo:
        late = delay(fw, w, fo, other)
        for q in rows:
            t0, t1 = q["time"], min((q["end"] - 1) * bar, w["seconds"], other["seconds"])
            after, before = (hits(x, t0, t1, bar / beats) for x in (w, other))
            dirt = added(fw, w, fo, other, round(t0 * w["rate"]), round(t1 * w["rate"]), late)
            seen += [dirt[0]] if dirt and dirt[0] is not None else []
            change = None if None in (after, before) else after - before
            print(f"           {q['start']:>4}–{q['end'] - 1:<4}  {show(change, ' dB', True):>8}"
                  + "".join(f"  {'none' if v is not None and v < -90 else show(v, ' dB'):>11}"
                            for v in dirt or [None] * len(DIRT)))
    print("  hits: how much the peak of each beat changes over its level; negative is flattened.\n"
          "  Hz: what the chain adds next to the signal, distortion and gain movement; closer to 0 is more.")
    if seen and median(seen) > -3:
        print("  ← these files do not look like the same audio before and after a chain, or they start at different places")


# ── Report ─────────────────────────────────────────────────────────────────
def clock(seconds):
    return f"{int(seconds // 60)}:{seconds % 60:04.1f}"


def bar_seconds(a):
    m = re.fullmatch(r"(\d+)/(\d+)", a.meter)
    if not m or not int(m.group(1)) or not int(m.group(2)):
        raise WavError("The meter is written as 4/4 or 6/8")
    return int(m.group(1)) * 4 / int(m.group(2)) * 60 / a.bpm


def sections(w, bar, starts):
    """Loudness, peak and mono of each section. Starts are bars, counted from 1 as Live does."""
    total = w["seconds"] / bar
    if starts is None:
        starts = range(1, max(2, math.ceil(total - 0.01) + 1), 16)
    starts = [s for s in starts if s - 1 < total - 0.01]
    out = []
    for s, e in zip(starts, [*starts[1:], None]):
        t0, t1 = (s - 1) * bar, (e - 1) * bar if e else w["seconds"]
        rows = w["rows"][round(t0 / STEP):max(round(t1 / STEP), round(t0 / STEP) + 1)]
        if not rows:
            continue
        blocks = [m for t, m in w["loud"]["blocks"] if t0 + 0.4 - STEP / 2 <= t + STEP <= t1 + STEP / 2] if w["loud"] else []
        out.append(dict(level(rows), start=s, end=e or math.ceil(total - 0.01) + 1, time=t0,
                        lufs=gated(blocks) if blocks else None, peak=db(max(q["peak"] for q in rows))))
    return out


def report(w, bar):
    kind = f"{w['bits']}-bit" + (" float" if w["float"] else "")
    print(f"{w['path'].name}")
    print(f"  {kind}, {w['rate'] / 1000:g} kHz, {'stereo' if w['channels'] == 2 else 'mono'}, {clock(w['seconds'])}"
          + (f", {w['seconds'] / bar:.2f} bars" if bar else ""))
    if w["loud"]:
        print(f"  Loudness {show(w['loud']['whole'], ' LUFS')}   true peak {show(w['loud']['peak'], ' dBTP')}   "
              f"range {show(w['loud']['range'], ' LU')}")
    top = max(range(len(w["rows"])), key=lambda i: w["rows"][i]["peak"])
    where = clock(top * STEP) + (f", bar {int(top * STEP / bar) + 1}" if bar else "")
    print(f"  Sample peak {show(db(w['rows'][top]['peak']), ' dBFS')} at {where}   RMS {show(w['all']['rms'], ' dB')}")
    dc = [db(abs(sum(q[k] for q in w["rows"])) / w["frames"]) for k in "lr"]
    print(f"  DC offset {show(max(dc), ' dB')}" + ("  ← over -60 dB: see mastering.md" if max(dc) > -60 else ""))
    if w["channels"] == 2:
        print(f"  Mono: loses {w['all']['loss']:.2f} dB, correlation {w['all']['corr']:.2f}   "
              f"left/right {w['all']['balance']:+.2f} dB")
    print(f"  Starts at {show(db(w['first']), ' dB')} (first 5 ms), ends at {show(db(w['last']), ' dB')} (last 50 ms)"
          + ("  ← the end may be cut" if db(w["last"]) > -60 else ""))


def main():
    for stream in (sys.stdout, sys.stderr):        # Windows consoles default to a legacy code page
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file")
    ap.add_argument("--against", metavar="FILE", help="another WAV to compare with, such as the premaster or a reference")
    ap.add_argument("--bpm", type=float, help="tempo, to count in bars")
    ap.add_argument("--meter", default="4/4")
    ap.add_argument("--sections", help="bars where each section starts, such as 1,17,49; needs --bpm")
    ap.add_argument("--chain", action="store_true",
                    help="the --against file is this same audio before the chain: show what happens to the hits and the "
                         "distortion added; needs --bpm")
    a = ap.parse_args()
    try:
        run(a)
    except (WavError, OSError, ValueError) as e:
        sys.exit(f"ERROR: {e}")


def run(a):
    if a.bpm is not None and not 20 <= a.bpm <= 999:
        raise WavError("The tempo goes from 20 to 999 BPM")
    if a.sections and not a.bpm:
        raise WavError("--sections counts in bars, so it needs --bpm")
    if a.chain and not (a.against and a.bpm):
        raise WavError("--chain needs --against with the file before the chain, and --bpm")
    bar = bar_seconds(a) if a.bpm else None
    starts = None
    if a.sections:
        if not re.fullmatch(r"\d+(,\d+)*", a.sections):
            raise WavError("--sections takes bars separated by commas, such as 1,17,49")
        starts = sorted({int(x) for x in a.sections.split(",")})
        if starts[0] < 1:
            raise WavError("Bars start at 1")
    with_ffmpeg = shutil.which("ffmpeg") is not None
    w = measure(a.file, with_ffmpeg)
    other = measure(a.against, with_ffmpeg) if a.against else None
    report(w, bar)
    if other:
        print("against")
        report(other, bar)
        gap = w["frames"] / w["rate"] - other["frames"] / other["rate"]
        print("Difference" + (f"  (lengths differ by {gap:+.2f} s, so the sections may not match)" if abs(gap) > 0.05 else ""))
        if w["loud"]:
            print(f"  Loudness {show(w['loud']['whole'] - other['loud']['whole'], ' LU', True)}   "
                  f"true peak {show(w['loud']['peak'] - other['loud']['peak'], ' dB', True)}   "
                  f"range {show(w['loud']['range'] - other['loud']['range'], ' LU', True)}")
        else:
            print(f"  RMS {show(w['all']['rms'] - other['all']['rms'], ' dB', True)}")
    if w["bands"]:
        print("Tone (level of each band next to the loudness of its file" + (")" if not other else "; then, against the other file)"))
        near = lambda x: [b - x["loud"]["whole"] for b in x["bands"]]
        mine, theirs = near(w), near(other) if other else None
        for i, (lo, hi) in enumerate(BANDS):
            print(f"  {lo:>5}–{hi:<5} Hz {mine[i]:>7.1f}" + (f"   {mine[i] - theirs[i]:+.1f} dB" if other else ""))
    if bar:
        rows, pairs = sections(w, bar, starts), {}
        if other:
            pairs = {q["start"]: q for q in sections(other, bar, starts)}
        print(f"Sections   {'bars':>9}  {'from':>6}  {'LUFS' if w['loud'] else 'RMS':>6}  {'peak':>6}  mono loss"
              + ("  against" if other else ""))
        for q in rows:
            key = "lufs" if w["loud"] else "rms"
            p = pairs.get(q["start"])
            gap = q[key] - p[key] if p and None not in (q[key], p[key]) else None
            print(f"           {q['start']:>4}–{q['end'] - 1:<4}  {clock(q['time']):>6}  {show(q[key]):>6}  {show(q['peak']):>6}"
                  f"  {q['loss']:>6.2f} dB" + (f"  {show(gap, ' dB', True)}" if other else ""))
        if a.chain:
            chain(w, other, rows, bar, int(a.meter.split("/")[0]))
    if not with_ffmpeg:
        print("Not measured, because ffmpeg is not installed: loudness (LUFS), true peak, range and tone")


if __name__ == "__main__":
    main()
