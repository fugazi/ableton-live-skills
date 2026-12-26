#!/usr/bin/env python3
"""Measure what a VST3 plugin shows (dB, Hz, ratio…) at each 0-1 position.

  plugin_scale.py --list pultec           find installed VST3 plugins by name
  plugin_scale.py PATH_or_NAME [-j 3]     measure and save the scale for live.py

Loads the plugin in separate processes: Live and the open set are not touched.
macOS only; needs clang (Xcode Command Line Tools).
"""
import argparse, json, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HOME = Path(os.environ.get("ABLETON_LIVE_SKILL_HOME", Path.home() / ".ableton-live-skill"))
SRC = Path(__file__).with_name("vst3_scale.mm")
FOLDERS = [Path("/Library/Audio/Plug-Ins/VST3"), Path.home() / "Library/Audio/Plug-Ins/VST3"]


def find(text):
    words = re.findall(r"[a-z0-9]+", text.lower())
    return sorted(p for d in FOLDERS if d.is_dir() for p in d.rglob("*.vst3")
                  if p.parent.suffix != ".vst3" and all(w in re.sub(r"[^a-z0-9]", "", p.stem.lower()) for w in words))


def build():
    exe = HOME / "bin" / "vst3_scale"
    if not exe.exists() or exe.stat().st_mtime < SRC.stat().st_mtime:
        exe.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["clang++", "-std=c++17", "-w", "-framework", "Cocoa", str(SRC), "-o", str(exe)], check=True)
    return exe


def run(exe, path, part, total):
    try:
        r = subprocess.run([str(exe), str(path), str(part), str(total)], stdout=subprocess.PIPE,
                           stderr=subprocess.DEVNULL, timeout=60)
        out, code = r.stdout, r.returncode
    except subprocess.TimeoutExpired as e:
        out, code = e.stdout or b"", "timeout"
    rows = [json.loads(l[2:]) for l in out.decode("utf-8", "replace").splitlines() if l.startswith("@@")]
    return rows, any("done" in r for r in rows), code


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("plugin"); ap.add_argument("--list", action="store_true")
    ap.add_argument("-j", "--jobs", type=int, default=3, help="parallel processes (default 3)")
    ap.add_argument("-o", "--output", help="output folder")
    a = ap.parse_args()
    if sys.platform != "darwin":
        sys.exit("ERROR: measuring plugins only works on macOS")
    direct = Path(a.plugin).expanduser()
    hits = [direct] if direct.suffix == ".vst3" and direct.exists() else find(a.plugin)
    if a.list or len(hits) != 1:
        print("\n".join(map(str, hits)) or f"No VST3 matches '{a.plugin}'")
        sys.exit(0 if a.list and hits else "Give a single path" if hits else 1)
    exe, jobs = build(), max(1, min(a.jobs, 6))
    with ThreadPoolExecutor(jobs) as pool:
        results = list(pool.map(lambda i: run(exe, hits[0], i, jobs), range(jobs)))
    rows = [r for res in results for r in res[0]]
    device = next((r["device"] for r in rows if "device" in r), None)
    params = sorted((r for r in rows if "name" in r), key=lambda r: r["order"])
    if not device or not params:
        sys.exit(f"ERROR: the plugin returned no parameters (exit {[r[2] for r in results]}). Use --raw and the plugin window.")
    folder = Path(a.output).expanduser() if a.output else HOME / "scales"
    folder.mkdir(parents=True, exist_ok=True)
    out = folder / (re.sub(r"[^a-z0-9]+", "-", device.lower()).strip("-") + ".json")
    frozen = [p["name"] for p in params if len({l for _, l in p["points"]}) == 1]
    params = [p for p in params if p["name"] not in frozen]
    for p in params:
        p.pop("order")
        keep = p["points"]                       # drop middle points with the same label
        p["points"] = [q for i, q in enumerate(keep) if i in (0, len(keep) - 1)
                       or q[1] != keep[i - 1][1] or q[1] != keep[i + 1][1]]
    head = json.dumps({"device": device, "source": hits[0].name}, ensure_ascii=False)[:-1]
    out.write_text(head + ', "params": [\n' + ",\n".join(json.dumps(p, ensure_ascii=False) for p in params) + "\n]}\n", encoding="utf-8")
    print(f"{device}: {len(params)} parameters → {out}")
    if frozen:
        print("No readable scale (use --raw):", ", ".join(frozen))
    if not all(r[1] for r in results):
        sys.exit("WARNING: incomplete measurement; retry with -j 6")


if __name__ == "__main__":
    main()
