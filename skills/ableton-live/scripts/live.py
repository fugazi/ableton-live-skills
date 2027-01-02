#!/usr/bin/env python3
"""Control Ableton Live through the AbletonMCP Remote Script socket.

Standard library only (Python 3.9+). Works from any agent or shell; no MCP client needed.
Indices start at 0.

Read
  live.py status                          script version, tempo, transport
  live.py map [--racks] [--json]          tracks, devices, clips, returns and main
  live.py params TRACK DEVICE [--ranges]  parameter values in real units, and what each accepts
  live.py find TEXT --category CAT        search Live's browser (1.9+)
  live.py clips [--track T]               audio clips: Warp, a late start, a cut end, and bars where nothing plays
  live.py automation FILE.als [--track T]  Arrangement automation in a saved set (Live not needed)
  live.py listen [--bars 4] [--at BAR]    play, read every track's meters and stop (1.9+)

Change (each one is read back)
  live.py set TRACK DEVICE "Name=Value"…  set parameters
  live.py mix [TRACK] [vol=-6 pan=10L A=-12 mute=on]   read or set the mixer (1.9+)
  live.py new-track NAME [--audio]        append a track
  live.py load TRACK ITEM [--category C]  load a device by exact name, or any item by uri
  live.py clip TRACK SLOT --bars N [--name X] [--notes FILE]   new MIDI clip

Safety
  live.py undo                            revert the last set, mix or restore
  live.py backup [FILE]                   save every exposed parameter, the mixer and the device order
  live.py diff FILE                       compare the set with a backup
  live.py restore FILE [--track T]        go back to the backup's device parameters (not the mixer)
  live.py restore FILE --track T --to TRACK   copy the values of a track, also from another set, to one with the
                                          same devices
  live.py learn TRACK DEVICE              measure any device through Live (1.9+, stopped; moves its controls)
  live.py raw COMMAND ['{"json": 1}']     send any Remote Script command

TRACK and DEVICE take an index or a name (a unique part is enough). Use a return's
name for returns and "main" for the main track. A device inside a rack takes its name, or
the path that "map" shows: 0/1/2 is device 2, in chain 1, of the rack at position 0.
"set" takes real values ("Threshold=-6 dB"): with script 1.9+, for any device; with
older ones, when a measured scale exists. --raw takes Live's internal values (usually 0 to 1).
"""
import argparse, difflib, gzip, json, math, os, re, select, signal, socket, struct, sys, time, zlib
import xml.etree.ElementTree as ET
from pathlib import Path

HOST, PORT = "127.0.0.1", int(os.environ.get("ABLETON_LIVE_PORT", 9877))
HOME = Path(os.environ.get("ABLETON_LIVE_SKILL_HOME", Path.home() / ".ableton-live-skill"))
SCALES = [HOME / "scales", Path(__file__).resolve().parent.parent / "assets" / "scales"]


class LiveError(Exception):
    pass


# Live serves commands a few times per second, up to 8 each time, one per connection, and is slow to
# accept connections. So one connection is kept open, and up to 8 for large batches.
_links = []


def connect():
    try:
        link = socket.create_connection((HOST, PORT), 5)
    except ConnectionRefusedError:
        raise LiveError(f"No connection on port {PORT}. Is Live open, with AbletonMCP selected as a "
                        "Control Surface in Settings > Link, Tempo & MIDI?")
    except socket.timeout:
        raise LiveError("Live did not accept the connection (is a dialog open?)")
    _links.append(link)
    return link


def send(link, kind, params):
    link.sendall(json.dumps({"type": kind, "params": params}).encode())


def receive(link, kind, timeout):
    link.settimeout(timeout)
    buf = b""
    try:
        while True:
            chunk = link.recv(65536)
            if not chunk:
                raise ConnectionError
            buf += chunk
            try:
                r = json.loads(buf.decode())
                break
            except ValueError:
                continue
    except (OSError, ConnectionError) as e:        # the reply could arrive late: never reuse this connection
        _links.remove(link)
        link.close()
        if isinstance(e, socket.timeout):
            raise LiveError(f"Live did not answer '{kind}' within {timeout} s (is a dialog open?)")
        raise LiveError(f"Live closed the connection during '{kind}'")
    if r.get("status") != "success":
        raise LiveError(r.get("message", "unknown error"))
    return r["result"]


def call(kind, timeout=15, **params):
    link = _links[0] if _links else connect()
    send(link, kind, params)
    return receive(link, kind, timeout)


def call_many(jobs, timeout=30):
    """Run many (kind, params) at once, in no particular order. A failed job returns its LiveError."""
    while len(_links) < min(8, len(jobs)):
        link = connect()
        send(link, "get_script_info", {})          # wait until it is served: Live queues few connections
        receive(link, "get_script_info", timeout)
    results, waiting, todo = [None] * len(jobs), {}, list(enumerate(jobs))[::-1]
    for link in _links[:len(jobs)]:
        i, job = todo.pop()
        send(link, *job)
        waiting[link] = i
    while waiting:
        ready = select.select(list(waiting), [], [], timeout)[0]
        if not ready:
            raise LiveError(f"Live stopped answering after {timeout} s (is a dialog open?)")
        for link in ready:
            i = waiting.pop(link)
            try:
                results[i] = receive(link, jobs[i][0], timeout)
            except LiveError as e:
                results[i] = e
                if link not in _links:
                    raise
            if todo:
                i, job = todo.pop()
                send(link, *job)
                waiting[link] = i
    return results


def snapshot(params=False):
    return call("get_session_snapshot", 60, include_notes=False, include_params=params)


def pick(items, key, what):
    """Exact index, exact name, or a unique part of the name."""
    if str(key).isdigit():
        for i in items:
            if i["index"] == int(key):
                return i
        raise LiveError(f"No {what} with index {key}")
    k = str(key).lower()
    hits = [i for i in items if i["name"].lower() == k] or [i for i in items if k in i["name"].lower()]
    if len(hits) != 1:
        names = ", ".join(f"{i['index']}:{i['name']}" for i in (hits or items))
        raise LiveError(f"'{key}' {'is ambiguous' if hits else 'matches nothing'} as a {what}. Options: {names}")
    return hits[0]


_features = None


def has(command):
    global _features
    if _features is None:
        _features = set(call("get_script_info").get("capabilities") or [])
    return command in _features


def need(command, what):
    if not has(command):
        raise LiveError(f"{what} needs Remote Script 1.9 or later; see references/capabilities.md")


def all_tracks(s=None):
    s = s or snapshot()
    main = dict(s.get("master_track") or {}, index=0, name="Main", type="master")
    return ([dict(t, type="track") for t in s["tracks"]]
            + [dict(t, type="return") for t in s.get("return_tracks", [])] + [main])


def find_track(key, s=None):
    tracks = all_tracks(s)
    if str(key).isdigit():
        tracks = [t for t in tracks if t["type"] == "track"]
    elif str(key).lower() in ("main", "master"):
        same = [t for t in tracks[:-1] if t["name"].lower() == str(key).lower()]
        if same:                                   # "Main" and "Master" are also names people give to tracks
            other = "master" if str(key).lower() == "main" else "main"
            places = ", ".join(f"{t['type']} {t['index']}" for t in same)
            raise LiveError(f"'{key}' is ambiguous: it is the main track and also the name of {places}. "
                            f"Use the index for a regular track, or '{other}' for the main track")
        return tracks[-1]
    return pick(tracks, key, "track")


def with_racks(devices, path=(), racks=()):
    """Every device and, after each rack, the ones inside. `at` is the position: device, or device, chain, device..."""
    for d in devices:
        here = path + (d["index"],)
        yield dict(d, at=here, racks=racks)
        for c in d.get("chains") or []:            # the return chains of a rack cannot be addressed: "r0"
            n = c["index"] if c.get("kind", "chains") == "chains" else f"r{c['index']}"
            yield from with_racks(c.get("devices") or [], here + (n,), racks + (d["name"],))


def slashes(at):
    return "/".join(map(str, at))


def full_name(d):
    return " › ".join(d["racks"] + (d["name"],))


def locate(track, device):
    """The outer devices come first, so a name keeps its meaning when a rack holds another one like it."""
    t, key = find_track(track), str(device).lower()
    devices = [d for d in with_racks(t.get("devices", [])) if not any(str(n).startswith("r") for n in d["at"])]
    if re.fullmatch(r"\d+(/\d+/\d+)*", key):
        hits = [d for d in devices if slashes(d["at"]) == key]
        if not hits:
            raise LiveError(f"No device at {key}. Positions: "
                            + (", ".join(f"{slashes(d['at'])}:{d['name']}" for d in devices) or "none"))
        return t, hits[0]
    for match in (key.__eq__, lambda name: key in name):
        for inner in (False, True):
            hits = [d for d in devices if bool(d["racks"]) == inner and match(d["name"].lower())]
            if len(hits) == 1:
                return t, hits[0]
            if hits:
                raise LiveError(f"'{device}' is ambiguous as a device. Use the position: "
                                + ", ".join(f"{slashes(d['at'])}:{full_name(d)}" for d in hits))
    raise LiveError(f"'{device}' matches nothing as a device. Options: "
                    + (", ".join(f"{slashes(d['at'])}:{d['name']}" for d in devices) or "none"))


def read_params(kind, track, at):
    """Device parameters. With 1.9+, each one has the text Live shows and the ids to write it."""
    if not has("get_device_chain"):
        if kind != "track" or len(at) > 1:
            need("get_device_chain", "Editing returns or main" if kind != "track" else "Reaching devices inside a rack")
        return call("get_device_parameters", track_index=track, device_index=at[0])["device"]["parameters"]
    chain = call("get_device_chain", track_type=kind, track_index=track)
    d = {"devices": chain["devices"]}
    for i, n in enumerate(at):
        rows, key = (d.get("devices"), "device_path") if i % 2 == 0 else (d.get("chains"), "chain_index")
        d = next((x for x in rows or [] if x.get(key) == (list(at[:i + 1]) if i % 2 == 0 else n)), None)
        if d is None:
            raise LiveError("Live did not return the parameters of this device"
                            + (" (it is too deep, or the track has too many devices)" if len(at) > 1 else ""))
    ids = dict(track_type=kind, track_index=track, target_id=chain["target_id"],
               device_path=d["device_path"], device_id=d["target_id"])
    params = [dict(p, index=p["parameter_index"], ids=dict(ids, parameter_index=p["parameter_index"],
                                                           parameter_id=p["parameter_id"])) for p in d["parameters"]]
    if d.get("parameters_truncated") and kind == "track" and len(at) == 1:     # Live's text covers the first 128
        full = call("get_device_parameters", track_index=track, device_index=at[0])["device"]["parameters"]
        params += full[len(params):]
    return params


# ── Scales ────────────────────────────────────────────────────────────────
def slug(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def load_scale(name, class_name=None):
    """By device name or, for Live's own devices under another name (a preset, a rename), by class."""
    for folder in SCALES:
        for f in sorted(folder.rglob(slug(name) + ".json")):
            s = json.loads(f.read_text(encoding="utf-8"))
            if s["device"].lower() == name.lower():
                return s
    if class_name:
        for folder in SCALES:
            for f in sorted(folder.rglob("*.json")):
                s = json.loads(f.read_text(encoding="utf-8"))
                if s.get("class") == class_name:
                    return s
    return None


def quantity(text):
    """'1.2 kHz' -> (1200, 'hz'); '0.3 s' -> (300, 'ms'); '-3 dB' -> (-3, 'db')."""
    m = re.fullmatch(r"\s*([+-]?(?:\d+(?:[.,]\d+)?|[.,]\d+))\s*([a-zA-Z%:°]*\d*)\s*(?:IPS)?\s*",
                     re.sub(r"\s*:\s*", ":", str(text)))
    if not m:
        return None
    v, u = float(m.group(1).replace(",", ".")), m.group(2).lower()
    if u in ("khz", "kcs", "k"):
        return v * 1000, "hz"
    if u in ("cps", "hz"):
        return v, "hz"
    if u == "s":
        return v * 1000, "ms"
    return v, u


def grain(shown):
    """The smallest step the text can show: 0.1 for '3.2 dB', 10 for '1.25 kHz'."""
    decimals = re.search(r"[.,](\d+)", shown)
    step = 10 ** -len(decimals.group(1) if decimals else "")
    return step * 1000 if re.search(r"\d\s*(k|s\b)", shown, re.I) else step


def close(ask, shown, loose=False):
    """Whether Live shows what was asked, within what the display can tell (or 2 % if loose)."""
    a, b = quantity(ask), quantity(shown)
    if not a or not b:
        return str(ask).strip().lower() == str(shown).strip().lower()
    margin = 0.02 * max(abs(a[0]), 1) if loose else max(0.51 * grain(shown), 0.002 * abs(a[0]))
    return a[1] in ("", b[1]) and abs(a[0] - b[0]) <= margin


def to_raw(entry, text):
    pts = entry["points"]
    for x, label in pts:                       # exact label: "456", "4:1", "Repro"
        if label.strip().lower() == str(text).strip().lower():
            return x
    want = quantity(text)
    nums = [(x, quantity(label)) for x, label in pts]
    nums = [(x, q) for x, q in nums if q]
    if want and nums:
        unit = want[1] or nums[0][1][1]
        nums = [(x, q[0]) for x, q in nums if q[1] == unit]
        if entry["steps"]:
            for x, v in nums:
                if abs(v - want[0]) < 1e-6:
                    return x
        else:
            for (x0, a), (x1, b) in zip(nums, nums[1:]):
                if min(a, b) <= want[0] <= max(a, b) and a != b:
                    return x0 + (x1 - x0) * (want[0] - a) / (b - a)
    labels = [l for _, l in pts]
    hint = ", ".join(labels) if entry["steps"] else f"{labels[0]} to {labels[-1]}"
    raise LiveError(f"'{text}' is not valid for {entry['name']}. Accepts: {hint}")


def to_display(entry, raw):
    pts = entry["points"]
    x, label = min(pts, key=lambda p: abs(p[0] - raw))
    if abs(x - raw) < 1e-4 or entry["steps"]:
        return label
    for (x0, a), (x1, b) in zip(pts, pts[1:]):     # between two measured points: interpolate
        qa, qb = quantity(a), quantity(b)
        if x0 <= raw <= x1 and qa and qb and qa[1] == qb[1]:
            v = qa[0] + (qb[0] - qa[0]) * (raw - x0) / (x1 - x0)
            unit = {"db": "dB", "hz": "Hz", "v": "V"}.get(qa[1], qa[1])
            if unit == "ms" and v >= 1000:
                v, unit = v / 1000, "s"
            return f"{v:.1f} {unit}".strip()
    return f"≈{label}"


def internal_only(p):
    """Some plugins (often AU versions) give Live no text, so it shows the internal value: 0.05 instead of 5 %."""
    q = quantity(p.get("display", ""))
    return bool(q) and not q[1] and p["max"] == 1 and p["min"] == 0 and abs(q[0] - p["value"]) <= 0.0051


def scale_decides(scale, p):
    """Live's text has the last word, unless there is none and the plugin itself was measured."""
    return "display" not in p or "class" not in scale and internal_only(p)


def spot(params, index, name):
    """A parameter by index and name. Some devices insert controls when a switch is on (Osc On in Sampler)."""
    here = next((p for p in params if p["index"] == index), None)
    if here and here["name"] == name:
        return here
    same = [p for p in params if p["name"] == name]
    return same[0] if len(same) == 1 else None


def describe(entry):
    labels = [label for _, label in entry["points"]]
    listed = entry["steps"] or not any(map(quantity, labels))
    return ", ".join(dict.fromkeys(labels)) if listed else f"{labels[0]} … {labels[-1]}"


def scale_entry(scale, name):
    """The scale of a parameter. None if two share the name but not the values (Width in Corpus)."""
    found = [p for p in scale["params"] if p["name"].lower() == name.lower()] if scale else []
    return found[0] if found and all(p["points"] == found[0]["points"] for p in found) else None


# ── Commands ────────────────────────────────────────────────────────────────
def cmd_status(a):
    info, s = call("get_script_info"), call("get_session_info")
    print(f"Remote Script {info.get('script_version', '?')} · {s['tempo']:g} BPM · "
          f"{s['signature_numerator']}/{s['signature_denominator']} · {s['track_count']} tracks · "
          f"{s['return_track_count']} returns · {'playing' if s['is_playing'] else 'stopped'}")


def rack_summary(d):
    names = [x["name"] for x in with_racks(d.get("chains") and [d] or [])][1:]
    if not names:
        return ""
    return f"  (rack: {', '.join(names)})" if len(names) <= 10 else f"  (rack with {len(names)} devices: see map --racks)"


def cmd_map(a):
    s = snapshot()
    if a.json:
        print(json.dumps(s, ensure_ascii=False))
        return
    def line(tag, t):
        flags = "".join(c for c, k in (("M", "mute"), ("S", "solo"), ("R", "arm")) if t.get(k))
        clips = [c["index"] for c in t.get("clip_slots", []) if c.get("has_clip")]
        print(f"{tag} {t.get('name') or 'Main'}" + (f" [{flags}]" if flags else "") + (f"  clips:{clips}" if clips else ""))
        for d in with_racks(t.get("devices", [])) if a.racks else t.get("devices", []):
            inside = "" if a.racks else rack_summary(d)
            print(f"      {'  ' * len(d.get('racks', ()))}{slashes(d.get('at', (d['index'],)))} {d['name']}{inside}")
    for t in s["tracks"]:
        line(f"{t['index']:>3}", t)
    for t in s.get("return_tracks", []):
        line("ret", t)
    if s.get("master_track"):
        line("main", s["master_track"])


def cmd_params(a):
    t, d = locate(a.track, a.device)
    scale = load_scale(a.scale or d["name"], d.get("class_name"))
    params = read_params(t["type"], t["index"], d["at"])
    note = "" if scale or "display" in params[0] else "  (no scale: internal values)"
    print(f"{t['index']} {t['name']} › {slashes(d['at'])} {full_name(d)}{note}")
    for p in params:
        e = scale_entry(scale, p["name"])
        text = to_display(e, p["value"]) if e and scale_decides(scale, p) else p.get("display") or f"[{p['min']:g}..{p['max']:g}]"
        ranges = f"   [{describe(e)}]" if a.ranges and e else ""
        print(f"  {p['index']:>3} {p['name']:<24} {p['value']:.4f}  {text.strip()}{ranges}")


def write_text(c):
    """Write a value given as text, and leave the control showing it."""
    ids, old = c["ids"], quantity(c["old_text"])
    known = [(c["old"], old)] if old else []
    if c["guess"] is not None:
        shown = call("set_device_parameter_value", value=c["guess"], **ids)["display"]
        if close(c["ask"], shown):
            return
        known.append((c["guess"], quantity(shown)))
    else:
        try:
            call("set_device_parameter_value", display_value=c["ask"].replace(",", "."), **ids)
            return
        except LiveError as e:
            reason = str(e)
        if not quantity(c["ask"]) or "outside" in reason or "disabled" in reason:
            raise LiveError(f"Live rejects '{c['ask']}' for {c['name']}: {reason}")
    if close(c["ask"], c["old_text"]):             # it was already there
        call("set_device_parameter_value", value=c["old"], **ids)
        return
    # Live cannot convert controls that round on screen ("45 %") or move in whole steps (octaves).
    seek(c, known)


def seek(c, known):
    """Find the value that shows the text, by writing and reading. Audible, but starts near and avoids the ends."""
    want, unit = quantity(c["ask"])
    lo, hi = c["min"], c["max"]
    known = sorted({x: q[0] for x, q in known if q and unit in ("", q[1])}.items())
    best = None
    for step in range(16):
        pair = next(((a, b) for a, b in zip(known, known[1:]) if min(a[1], b[1]) <= want <= max(a[1], b[1])
                     and a[1] != b[1]), None)
        if pair:
            (x0, a), (x1, b) = pair
            x = x0 + (x1 - x0) * (want - a) / (b - a) if step % 2 else (x0 + x1) / 2
        elif len(known) < 2:
            x = (lo + hi) / 2 if not known else (known[0][0] + (hi if hi - known[0][0] > known[0][0] - lo else lo)) / 2
        else:
            rising = known[-1][1] >= known[0][1]
            edge, end = (known[-1][0], hi) if (want > known[-1][1]) == rising else (known[0][0], lo)
            x = end if step > 4 else (edge + end) / 2
        if any(abs(x - k) < 1e-7 for k, _ in known):
            break
        try:
            shown = call("set_device_parameter_value", value=x, **c["ids"])["display"]
        except LiveError as e:
            if "integer" not in str(e):
                raise
            x = float(round(x))
            shown = call("set_device_parameter_value", value=x, **c["ids"])["display"]
        got = quantity(shown)
        if not got or unit not in ("", got[1]):
            break
        if close(c["ask"], shown):
            return
        known = sorted(dict(known + [(x, got[0])]).items())
        best = min(best or (abs(got[0] - want), x), (abs(got[0] - want), x))
    call("set_device_parameter_value", value=best[1] if best else c["old"], **c["ids"])


def position(c):
    """Undo files hold a number for an outer device, and a list for one inside a rack."""
    return tuple(c["device"]) if isinstance(c["device"], (list, tuple)) else (c["device"],)


def write(changes, nudge=False):
    """Write, then read back. Returns the failures; the write's own answer is not trusted."""
    place = lambda c: (c.get("type", "track"), c["track"], position(c))
    label = lambda c: c["name"].split(" › ")[-1]
    seen = {}

    def find(c, fresh=False):
        if fresh or place(c) not in seen:
            seen[place(c)] = read_params(*place(c))
        return spot(seen[place(c)], c["index"], label(c))

    def put(c, value):
        """Write to this very control: with 1.9+, Live refuses if another one took its position."""
        for fresh in (False, True):
            p = find(c, fresh)
            if p is None:
                continue
            plain = dict(track_index=c["track"], device_index=position(c)[0], parameter_index=p["index"], value=value)
            if "ids" not in p:
                return call("set_device_parameter", **plain)
            try:
                return call("set_device_parameter_value", value=value, **p["ids"])
            except LiveError as e:
                if "mismatch" in str(e) and place(c)[0] == "track" and len(position(c)) == 1:     # the plugin rounds the value
                    return call("set_device_parameter", **plain)
                if fresh:
                    c["why"] = str(e)

    def put_text(c):
        try:
            write_text(c)
        except LiveError as e:
            p = find(c, True)
            if p is None or p["ids"] == c["ids"]:
                raise
            c["ids"] = p["ids"]                    # an earlier write of this call moved it
            write_text(c)

    for c in changes:
        if nudge:
            span = c["max"] - c["min"]
            step = -0.02 * span if c["new"] - 0.02 * span >= c["min"] else 0.02 * span
            if c.get("steps"):
                step = (span / c["steps"]) * (-1 if c["new"] > c["min"] else 1)
            put(c, c["new"] + step)
            time.sleep(0.12)
        put_text(c) if c.get("ask") else put(c, c["new"])
        if nudge:
            time.sleep(0.08)
    off = lambda c, p: p is None or abs(p["value"] - c["new"]) > 0.002 * max(1, c["max"] - c["min"])
    seen.clear()
    late = [c for c in changes if not c.get("ask") and off(c, find(c))]
    for c in late:                                 # controls that appeared, or moved, after a later write
        put(c, c["new"])
    if late:
        seen.clear()
    failed = []
    for c in changes:
        p = find(c)
        if c.get("ask") and p:
            c["new"], c["new_text"] = p["value"], p["display"].strip()
            if not close(c["ask"], p["display"], loose=True):
                failed.append(c)
        elif off(c, p):
            failed.append(c)
    return failed


def save_undo(changes):
    folder = HOME / "undo"
    folder.mkdir(parents=True, exist_ok=True)
    file = folder / f"{time.time_ns()}.json"
    file.write_text(json.dumps(changes, ensure_ascii=False), encoding="utf-8")
    return file


def report(changes, failed):
    for c in changes:
        print(f"  {'✗' if c in failed else '✓'} {c['name']}: {c['old_text']} → {c['new_text']}")
    if failed:
        raise LiveError(f"{len(failed)} parameter(s) did not take the requested value")


def cmd_set(a):
    t, d = locate(a.track, a.device)
    scale = None if a.raw else load_scale(a.scale or d["name"], d.get("class_name"))
    if not a.raw and not scale and not has("set_device_parameter_value"):
        raise LiveError(f"No scale for '{d['name']}'. Measure it with plugin_scale.py (VST3) or use --raw.")
    params = read_params(t["type"], t["index"], d["at"])
    changes = []
    for item in a.values:
        name, sep, val = item.partition("=")
        if not sep:
            raise LiveError(f"Missing '=' in '{item}'")
        p = pick(params, name.strip(), "parameter")
        if p.get("is_enabled") is False:
            raise LiveError(f"Live has '{p['name']}' disabled. In a rack, that means a macro controls it: move the macro")
        e, extra = scale_entry(scale, p["name"]), {}
        if a.raw:
            try:
                new = float(val)
            except ValueError:
                raise LiveError(f"--raw needs a number, not '{val}'")
            if not p["min"] <= new <= p["max"]:
                raise LiveError(f"{p['name']} accepts {p['min']:g} to {p['max']:g}")
        elif "display" in p and not (e and scale_decides(scale, p)):
            if internal_only(p) and quantity(val) and quantity(val)[1]:
                raise LiveError(f"The plugin gives Live no units for '{p['name']}' (it shows {p['display'].strip()}). Load its "
                                "VST3 version, measure it with plugin_scale.py, or use --raw")
            # A scale is trusted only if it agrees with Live now: a mode switch can change a control's unit.
            guess = to_raw(e, val) if e and close(to_display(e, p["value"]), p["display"], loose=True) else None
            new = p["value"] if guess is None else guess
            extra = dict(ask=val.strip(), ids=p["ids"], guess=guess)
        elif e:
            new = to_raw(e, val)
        else:
            raise LiveError(f"There is no text for '{p['name']}'; use --raw in a separate call")
        show = lambda v, e=e, p=p: (
            to_display(e, v) if e and scale_decides(scale, p) else p.get("display") or f"{v:.4f}").strip()
        changes.append(dict(extra, type=t["type"], track=t["index"], device=d["at"], index=p["index"], name=p["name"],
                            track_name=t["name"], device_name=d["name"], old=p["value"], new=new,
                            min=p["min"], max=p["max"], steps=e["steps"] if e else 0,
                            old_text=show(p["value"]), new_text=val.strip()))
    print(f"{t['name']} › {full_name(d)}" + ("  (dry run)" if a.dry_run else ""))
    if a.dry_run:
        for c in changes:
            print(f"  · {c['name']}: {c['old_text']} → {c['new_text']}"
                  + ("  [converted by Live on write]" if c.get("ask") and c["guess"] is None else f"  [internal {c['new']:.4f}]"))
        return
    save_undo(changes)
    report(changes, write(changes, a.nudge))


# ── Mixer ──────────────────────────────────────────────────────────────
# Live does not take sends in dB. Points measured in Live 12; the curve is straight from -24 to 0 dB.
SENDS = [(0.02, -68.4), (0.05, -63.2), (0.1, -54.6), (0.15, -47.0), (0.2, -40.4), (0.25, -34.8), (0.3, -30.2),
         (0.35, -26.6), (0.4, -24.0), (1.0, 0.0)]


def db(text):
    q = quantity(text)
    if str(text).strip().lower() in ("off", "-inf", "silence"):
        return None
    if not q or q[1] not in ("", "db"):
        raise LiveError(f"'{text}' is not a level in dB")
    return q[0]


def send_value(text):
    v = db(text)
    if v is None:
        return 0.0
    for (x0, a), (x1, b) in zip(SENDS, SENDS[1:]):
        if a <= v <= b:
            return x0 + (x1 - x0) * (v - a) / (b - a)
    raise LiveError(f"Sends accept {SENDS[0][1]:g} to 0 dB, or 'off'")


def pan_value(text):
    m = re.fullmatch(r"\s*(\d+)\s*([lr])\s*", text.lower())
    if text.strip().lower() in ("c", "0"):
        return 0.0
    if not m or int(m.group(1)) > 50:
        raise LiveError(f"'{text}' is not a valid pan. Use C, 10L or 25R (50 at most)")
    return int(m.group(1)) / 50 * (-1 if m.group(2) == "l" else 1)


def mixer(t):
    return call("get_mixer_state", track_type=t["type"], track_index=t["index"])


def mixer_line(t, m, returns):
    sends = "".join(f"  {returns[x['send_index']]['name']} {x['display']}" for x in m["sends"])
    flags = "".join(f" [{k}]" for k in ("mute", "solo", "arm") if m.get(k))
    print(f"  {t['name']:<28} {m['volume']['display']:>8}  {m['panning']['display']:>4}{sends}{flags}")


def cmd_mix(a):
    need("get_mixer_state", "The mixer")
    tracks = all_tracks()
    returns = [t for t in tracks if t["type"] == "return"]
    if not a.track:
        for t in tracks:
            mixer_line(t, mixer(t), returns)
        return
    t = find_track(a.track)
    m = mixer(t)
    if not a.values:
        return mixer_line(t, m, returns)
    new, old = {}, {}
    for item in a.values:
        key, sep, val = item.partition("=")
        key = key.strip().lower()
        if not sep:
            raise LiveError(f"Missing '=' in '{item}'")
        if key in ("vol", "volume"):
            v = db(val)
            if v is not None and not -60 <= v <= 6:
                raise LiveError("Volume accepts -60 to 6 dB, or 'off'")
            new["volume_db"], old["volume"] = "silence" if v is None else v, m["volume"]["value"]
        elif key in ("pan", "panning"):
            new["panning"], old["panning"] = pan_value(val), m["panning"]["value"]
        elif key in ("mute", "solo"):
            if val.strip().lower() not in ("on", "off"):
                raise LiveError(f"{key} accepts on or off")
            new[key], old[key] = val.strip().lower() == "on", m.get(key)
        else:
            hit = [r["index"] for r in returns if r["name"].lower().startswith(key + "-")]
            i = hit[0] if len(hit) == 1 else pick(returns, key, "send")["index"]
            if i >= len(m["sends"]):
                raise LiveError(f"{t['name']} has no such send")
            new.setdefault("sends", {})[str(i)] = send_value(val)
            old.setdefault("sends", {})[str(i)] = m["sends"][i]["value"]
    print("before:"); mixer_line(t, m, returns)
    if a.dry_run:
        print("  (dry run, nothing written)")
        return
    save_undo(dict(mix=old, type=t["type"], track=t["index"], track_name=t["name"]))
    set_mixer(t, m, new)
    print("now:"); mixer_line(t, mixer(t), returns)


def set_mixer(t, m, values):
    call("set_track_mixer", track_type=t["type"], track_index=t["index"], target_id=m["target_id"], **values)
    n = mixer(t)
    for k, v in values.items():
        got = {"volume": n["volume"]["value"], "volume_db": n["volume"]["db"], "panning": n["panning"]["value"]}.get(k, n.get(k))
        if k == "sends":
            ok = all(abs(n["sends"][int(i)]["value"] - x) < 0.002 for i, x in v.items())
        elif v == "silence":
            ok = n["volume"]["silence"]
        elif isinstance(v, bool):
            ok = got == v
        else:
            ok = got is not None and abs(got - v) < (0.11 if k == "volume_db" else 0.002)
        if not ok:
            raise LiveError(f"{k} did not take the requested value (Live returns {got})")


def undo_mix(u):
    t = next((t for t in all_tracks() if (t["type"], t["index"]) == (u["type"], u["track"])), {})
    if t.get("name") != u["track_name"]:
        raise LiveError(f"The set changed: '{u['track_name']}' is no longer in place. Nothing was written.")
    set_mixer(t, mixer(t), u["mix"])
    print(f"  ✓ {t['name']} mixer as before")


def check_same_device(changes):
    tracks = {(t["type"], t["index"]): t for t in all_tracks()}
    for c in changes:
        t = tracks.get((c.get("type", "track"), c["track"]), {})
        d = next((d for d in with_racks(t.get("devices", [])) if d["at"] == position(c)), {})
        if (t.get("name"), d.get("name")) != (c["track_name"], c["device_name"]):
            raise LiveError(f"The set changed: '{c['track_name']} › {c['device_name']}' is no longer in place. "
                            "Nothing was written.")


def cmd_undo(a):
    files = sorted((HOME / "undo").glob("*.json"))
    if not files:
        raise LiveError("Nothing to undo")
    changes = json.loads(files[-1].read_text(encoding="utf-8"))
    if isinstance(changes, dict):
        undo_mix(changes)
        files[-1].unlink()
        return
    check_same_device(changes)
    back = [dict(c, ask=None, new=c["old"], old=c["new"], new_text=c["old_text"], old_text=c["new_text"]) for c in changes]
    failed = write(back)
    if not failed:
        files[-1].unlink()
    report(back, failed)


def flat(s):
    """Every parameter, by name and, for repeated names, by order: positions can change (see spot)."""
    out = {}
    for t in all_tracks(s):
        for d in with_racks(t.get("devices", [])):
            for p in d.get("parameters", []):
                key = (t["type"], t["index"], t["name"], d["at"], full_name(d))
                nth = 0
                while key + (nth, p["name"]) in out:
                    nth += 1
                out[key + (nth, p["name"])] = p
    return out


def fader(v):
    """Volume as Live shows it. Compared with Live 12.4: a straight line from -18 to 0 dB."""
    return f"{(v - 0.85) * 40:.1f} dB" if v >= 0.4 - 1e-4 else "-inf dB" if v <= 0 else f"under -18 dB (internal {v:.4f})"


def send_text(v):
    if v < SENDS[0][0]:
        return "-inf dB" if v <= 0 else f"under {SENDS[0][1]:g} dB"
    (x0, a), (x1, b) = next((q for q in zip(SENDS, SENDS[1:]) if v <= q[1][0]), SENDS[-2:])
    return f"{a + (b - a) * (v - x0) / (x1 - x0):.1f} dB"


def pan_text(v):
    side = round(abs(v) * 50)
    return f"{side}{'L' if v < 0 else 'R'}" if side else "C"


def by_name(s):
    """Tracks by type and name, and by order for repeated names, because indices move."""
    out = {}
    for t in all_tracks(s):
        nth = 0
        while (t["type"], t["name"], nth) in out:
            nth += 1
        out[(t["type"], t["name"], nth)] = t
    return out


def other_differences(old, now, keep=None):
    """What the parameters do not show: tracks, devices and the mixer. Compares only what both snapshots have."""
    old, now, rows = by_name(old), by_name(now), []
    if keep is not None:
        old, now = ({k: t for k, t in s.items() if k[:2] == (keep["type"], keep["name"])} for s in (old, now))
    rows += [f"{k[1]}: {k[0]} added" for k in now if k not in old]
    rows += [f"{k[1]}: {k[0]} no longer exists" for k in old if k not in now]
    for k, a in old.items():
        b = now.get(k)
        if b is None:
            continue
        was, are = (list(with_racks(t.get("devices", []))) for t in (a, b))
        x, y = ([full_name(d) for d in group] for group in (was, are))
        for op, i, j, m, n in difflib.SequenceMatcher(None, x, y, autojunk=False).get_opcodes():
            if op != "equal":
                outer = lambda group: [d for d in group if not any(d["at"][:len(o["at"])] == o["at"] != d["at"] for o in group)]
                rows += [f"{k[1]} › {full_name(d)}: device removed or moved" for d in outer(was[i:j])]
                rows += [f"{k[1]} › {full_name(d)}: device added or moved, now at position {slashes(d['at'])}"
                         for d in outer(are[m:n])]
        for field, label, text in (("volume", "Volume", fader), ("panning", "Pan", pan_text)):
            if None not in (a.get(field), b.get(field)) and abs(a[field] - b[field]) > 1e-4:
                rows.append(f"{k[1]} › Mixer › {label}: {text(a[field])} → {text(b[field])}")
        for field in ("mute", "solo"):
            if None not in (a.get(field), b.get(field)) and a[field] != b[field]:
                rows.append(f"{k[1]} › Mixer › {field.capitalize()}: " + " → ".join("on" if t[field] else "off" for t in (a, b)))
        sends = {q["name"]: q["value"] for q in b.get("sends") or []}
        for q in a.get("sends") or []:
            if q["name"] in sends and abs(q["value"] - sends[q["name"]]) > 1e-4:
                rows.append(f"{k[1]} › Mixer › Send {q['name']}: {send_text(q['value'])} → {send_text(sends[q['name']])}")
        rows += chain_differences(k[1], was, are)
    return rows


def chain_differences(track, was, are):
    """The mixer of each rack chain, for racks that are still in the same place."""
    rows, now = [], {(d["at"], d["name"]): d for d in are}
    for d in was:
        after = now.get((d["at"], d["name"]), {}).get("chains") or []
        for c, e in zip(d.get("chains") or [], after if len(after) == len(d.get("chains") or []) else []):
            for field in ("volume", "panning", "mute", "solo"):
                if None in (c.get(field), e.get(field)) or abs(c[field] - e[field]) <= 1e-4:
                    continue
                text = (lambda v: "on" if v else "off") if field in ("mute", "solo") else pan_text if field == "panning" else "{:.4f}".format
                rows.append(f"{track} › {full_name(d)} › chain {c.get('chain_name') or c['index']} › "
                            f"{'internal volume' if field == 'volume' else field}: {text(c[field])} → {text(e[field])}")
    return rows


def cmd_backup(a):
    f = Path(a.file).expanduser() if a.file else HOME / "backups" / time.strftime("%Y%m%d-%H%M%S.json")
    if f.exists():
        raise LiveError(f"{f} already exists; pick another name")
    f.parent.mkdir(parents=True, exist_ok=True)
    s = snapshot(True)
    f.write_text(json.dumps(s, ensure_ascii=False), encoding="utf-8")
    print(f"{len(flat(s))} parameters saved to {f}")


def moved(before, only, to):
    """The backup, with just one of its tracks in the place of another that has the same devices."""
    if only is None:
        raise LiveError("--to needs --track with the name of the track in the backup")
    source, target = find_track(only, before), find_track(to)
    want, have = ([full_name(d) for d in with_racks(t.get("devices", []))] for t in (source, target))
    if want != have:
        raise LiveError(f"'{target['name']}' needs the same devices, in the same order. Nothing was written.\n"
                        f"  In the backup: {', '.join(want) or 'none'}\n  In the set: {', '.join(have) or 'none'}")
    track = dict(source, index=target["index"], name=target["name"])
    return {"tracks": [track] if target["type"] == "track" else [],
            "return_tracks": [track] if target["type"] == "return" else [],
            "master_track": track if target["type"] == "master" else {}}


def place_in(s, track):
    """The same track in another snapshot, as that snapshot holds it."""
    t = next(t for t in all_tracks(s) if (t["type"], t["index"]) == (track["type"], track["index"]))
    return t if track["type"] == "master" else [t]


def differences(path, only=None, to=None):
    before, after = json.loads(Path(path).expanduser().read_text(encoding="utf-8")), snapshot(True)
    if to is not None:
        before = moved(before, only, to)
        place = find_track(to)                     # two tracks can share the name
        after = {"tracks": [], "return_tracks": [], "master_track": {},
                 {"track": "tracks", "return": "return_tracks", "master": "master_track"}[place["type"]]:
                 place_in(after, place)}
    old, now, keep = flat(before), flat(after), None
    if only is not None and to is None:
        keep = find_track(only)
        old = {k: v for k, v in old.items() if (k[0], k[2]) == (keep["type"], keep["name"])}
    diff = [(k, v, now[k]) for k, v in old.items() if k in now and abs(v["value"] - now[k]["value"]) > 1e-4]
    return diff, [k for k in old if k not in now], other_differences(before, after, keep)


def cmd_diff(a):
    diff, missing, others = differences(a.file, a.track)
    kinds = {(t["type"], t["index"], t["name"], d["at"], full_name(d)): (d["name"], d.get("class_name"))
             for t in all_tracks() for d in with_racks(t.get("devices", []))} if diff else {}
    for k, o, n in diff:
        e = scale_entry(load_scale(*kinds.get(k[:5], (k[4], None))), k[6])
        f = (lambda v: to_display(e, v)) if e else (lambda v: f"{v:.4f}")
        where = f" ({slashes(k[3])})" if len(k[3]) > 1 else ""        # racks often hold several devices of the same name
        print(f"  {k[2]} › {k[4]}{where} › {k[6]}: {f(o['value'])} → {f(n['value'])}")
    for row in others:
        print(f"  {row}")
    print(f"{len(diff) + len(others)} changes" + (f"; {len(missing)} parameters in the backup are not in the same place, "
                                                  "so they were not compared" if missing else ""))


def out_of_reach(key):
    return any(isinstance(n, str) for n in key[3])


def cmd_restore(a):
    diff, missing, others = differences(a.file, a.track, a.to)
    others += [f"{k[2]} › {k[4]} › {k[6]}: in a return chain of a rack" for k, o, n in diff if out_of_reach(k)]
    diff = [(k, o, n) for k, o, n in diff if n.get("is_enabled", True) and not out_of_reach(k)]    # the rest follow a macro
    changes = [dict(type=k[0], track=k[1], track_name=k[2], device=k[3], device_name=k[4].split(" › ")[-1], index=n["index"], name=f"{k[4]} › {k[6]}",
                    old=n["value"], new=o["value"], min=n["min"], max=n["max"],
                    old_text=f"{n['value']:.4f}", new_text=f"{o['value']:.4f}") for k, o, n in diff]
    if a.dry_run or not changes:
        print(f"{len(changes)} parameters to restore; {len(missing)} are not in the same place")
        not_restored(others)
        return only_exposed(a)
    save_undo(changes)
    report(changes, write(changes))
    if missing and len(differences(a.file, a.track, a.to)[1]) < len(missing):
        return cmd_restore(a)                      # a switch brought controls back: restore those too
    not_restored(others)
    only_exposed(a)


def only_exposed(a):
    if a.to is not None:
        print("This covers the parameters that Live exposes. Modes, samples and other settings that are not parameters "
              "do not travel in a backup")


def not_restored(rows):
    if rows:
        print(f"Not restored, change by hand or with `mix` ({len(rows)}):")
        for row in rows:
            print(f"  {row}")


# ── Building ───────────────────────────────────────────────────────────────
CATEGORIES = ("instruments", "sounds", "drums", "audio_effects", "midi_effects", "plugins", "packs",
              "samples", "max_for_live", "user_library")


def search(text, category, limit=30):
    need("search_browser", "Browser search")
    r = call("search_browser", 20, query=text, category=category, max_results=limit, max_ms=4000)
    return [x for x in r["results"] if x.get("is_loadable")], r.get("truncated")


def listed(category):
    """Devices at the top of a browser category. Quick, complete, and available since 1.7."""
    items = call("get_browser_items_at_path", 30, path=category)["items"]
    return [x for x in items if x.get("is_loadable")]


def cmd_find(a):
    hits, more = search(a.text, a.category)
    for x in hits:
        print(f"  {x['name']}  [{x['uri']}]")
    print(f"{len(hits)} loadable" + ("; Live cut the search short, so there may be more: use a more specific text" if more else ""))


def cmd_new_track(a):
    r = call("create_audio_track" if a.audio else "create_midi_track", index=-1)
    call("set_track_name", track_index=r["index"], name=a.name)
    t = find_track(r["index"])
    if t["name"] != a.name:
        raise LiveError(f"The track was created but is named '{t['name']}'")
    print(f"  ✓ {t['index']} {t['name']}")


def cmd_load(a):
    t = find_track(a.track)
    if t["type"] != "track":
        raise LiveError("The Remote Script only loads devices on regular tracks. Ask the user to drag it "
                        "onto the return or main; its parameters can be set afterwards.")
    uri = a.item
    if not uri.startswith("query:"):
        seen, wanted = [], a.item.lower()
        places = [a.category] if a.category else ["instruments", "audio_effects", "midi_effects", "plugins"]
        native = [c for c in places if c in ("instruments", "audio_effects", "midi_effects")]
        steps = [(listed, c) for c in native] + [(lambda c: search(a.item, c)[0], c)
                                                 for c in sorted(places, key="plugins".__ne__)]   # slow: likeliest first
        for source, category in steps:
            if source is not listed and not has("search_browser"):
                break
            hits = source(category)
            seen += [x for x in hits if wanted in x["name"].lower() and x not in seen]
            exact = [x for x in hits if x["name"].lower() == wanted]
            for kind in ("#VST3:", "#VST:", "#AU"):  # several formats: VST3 is the one that shows real units
                same = [x for x in exact if kind in x["uri"]]
                if len(exact) > 1 and len(same) == 1:
                    exact = same
            if len(exact) == 1:
                uri = exact[0]["uri"]
                break
        if uri == a.item:
            names = "; ".join(f"{x['name']} [{x['uri']}]" for x in seen[:12]) or "none found"
            raise LiveError(f"No single item is named exactly '{a.item}'. Pass a uri. Similar: {names}")
    before = [d["name"] for d in t["devices"]]
    call("load_browser_item", 40, track_index=t["index"], item_uri=uri)
    after = [d["name"] for d in find_track(t["index"])["devices"]]
    if after == before:
        raise LiveError("Live reports the load, but the device chain did not change")
    kind = re.match(r"query:Plugins#(\w+):", uri)
    print(f"  ✓ {t['name']}: {' › '.join(after)}" + (f"  ({kind.group(1)})" if kind else ""))


def cmd_clip(a):
    t = find_track(a.track)
    notes = []
    if a.notes:
        text = sys.stdin.read() if a.notes == "-" else Path(a.notes).expanduser().read_text(encoding="utf-8")
        try:
            notes = json.loads(text)
        except ValueError as e:
            raise LiveError(f"The notes are not valid JSON: {e}")
    s = call("get_session_info")
    length = a.bars * s["signature_numerator"] * 4 / s["signature_denominator"]
    for n in notes:
        if not {"pitch", "start_time", "duration"} <= set(n):
            raise LiveError(f"Every note needs pitch, start_time and duration: {n}")
        if not 0 <= n["start_time"] < length:
            raise LiveError(f"Note at beat {n['start_time']} is outside the clip (0 to {length:g})")
    slot = next((c for c in t.get("clip_slots", []) if c["index"] == a.slot), None)
    if slot is None or slot.get("has_clip"):
        raise LiveError(f"Slot {a.slot} of '{t['name']}' " + ("already has a clip" if slot else "does not exist"))
    where = dict(track_index=t["index"], clip_index=a.slot)
    call("create_clip", length=length, **where)
    if a.name:
        call("set_clip_name", name=a.name, **where)
    if notes:
        call("add_notes_to_clip", notes=notes, **where)
    r = call("get_clip_notes", **where)
    got = r["notes"] if "notes" in r else r["clip"]["notes"]
    key = lambda n: (n["pitch"], round(n["start_time"], 3))
    if sorted(map(key, got)) != sorted(map(key, notes)):
        raise LiveError(f"The clip holds {len(got)} notes, not the {len(notes)} requested; check it before retrying")
    print(f"  ✓ {t['name']}, slot {a.slot}: {length:g} beats, {len(got)} notes")


# ── Learning ───────────────────────────────────────────────────────────────
def bend(start, middle, end, share=0.01):
    """How far the middle point is from the straight line, as a share of what is tolerable (above 1: too far)."""
    (x0, a), (x1, b), (x2, c) = start, middle, end
    qa, qb, qc = quantity(a), quantity(b), quantity(c)
    if a == b == c:
        return 0
    if not (qa and qb and qc and qa[1] == qb[1] == qc[1]):
        return 99
    line = qa[0] + (qc[0] - qa[0]) * (x1 - x0) / (x2 - x0)
    return abs(line - qb[0]) / max(max(map(grain, (a, b, c))), share * abs(qb[0]))


def curve_gaps(points):
    """Where to measure next: around each point that is off the line between its neighbors."""
    return {x for a, b, c in zip(points, points[1:], points[2:]) if bend(a, b, c, 0.04) > 1
            for x in ((a[0] + b[0]) / 2, (b[0] + c[0]) / 2)}


def simplify(points):
    """Drop the points that a straight line between the ones kept already gives."""
    if len(points) < 3:
        return points
    worst = max(range(1, len(points) - 1), key=lambda i: bend(points[0], points[i], points[-1]))
    if bend(points[0], points[worst], points[-1]) <= 0.6:
        return [points[0], points[-1]]
    return simplify(points[:worst + 1])[:-1] + simplify(points[worst:])


def cmd_learn(a):
    need("set_device_parameter_value", "Measuring through Live")
    if call("get_session_info")["is_playing"]:
        raise LiveError("Stop playback first: measuring moves every control of the device")
    t, d = locate(a.track, a.device)
    if t["type"] != "track":
        raise LiveError("Measure the device on a regular track; the scale also works on returns and main")
    if d["racks"]:
        raise LiveError("Measure the device outside the rack: load it on another track. The scale also works inside racks")
    where = (t["type"], t["index"], d["at"])
    kinds = call("get_device_parameters", track_index=t["index"], device_index=d["index"])["device"]
    params = [dict(p, quantized=k["is_quantized"]) for p, k in zip(read_params(*where), kinds["parameters"])
              if "ids" in p and p["name"] != "Device On"]
    if not params:
        raise LiveError("Live exposes no parameters for this device")
    back = [dict(type=t["type"], track=t["index"], track_name=t["name"], device=d["index"], device_name=d["name"],
                 index=p["index"], name=p["name"], min=p["min"], max=p["max"], old=p["value"], new=p["value"],
                 old_text=p["display"], new_text=p["display"]) for p in params]
    undo = save_undo(back)                         # if this is interrupted, `undo` puts everything back
    pts, stuck = {p["index"]: {} for p in params}, set()

    def write_and_read(jobs):
        """The read travels with the writes, which is twice as fast, and is repeated if it overtook one."""
        *_, chain = call_many([("set_device_parameter", dict(track_index=t["index"], device_index=d["index"],
                                                             parameter_index=p["index"], value=x)) for p, x in jobs]
                              + [("get_device_chain", dict(track_type="track", track_index=t["index"]))])
        if isinstance(chain, LiveError):
            raise chain
        rows = next(x for x in chain["devices"] if x["device_path"] == [d["index"]])["parameters"]
        now = {p["parameter_index"]: p for p in rows}
        return now if all(took(now, p, x) for p, x in jobs) else {p["index"]: p for p in read_params(*where)}

    def took(now, p, x):
        got = now.get(p["index"])
        return bool(got) and got["name"] == p["name"] and abs(got["value"] - x) <= 1e-4 * max(1, p["max"] - p["min"])

    def moved(now):
        """Whether a switch added or removed controls, so positions no longer mean the same."""
        return any(p["index"] not in now or now[p["index"]]["name"] != p["name"] for p in params)

    def put_safely(p, x):
        """One control, checking its identity. Slower, for switches and for devices that changed shape."""
        for _ in range(2):
            here = spot(read_params(*where), p["index"], p["name"])
            if here and "ids" in here:
                try:
                    return call("set_device_parameter_value", value=x, **here["ids"])
                except LiveError:
                    continue

    def probe(wanted):
        """Move every control one step, read all the texts at once, and repeat."""
        queues = [[(p, x) for x in sorted(xs)] for p, xs in wanted if xs]
        for n in range(max(map(len, queues), default=0)):
            jobs = [q[n] for q in queues if n < len(q)]
            now = write_and_read(jobs)
            for p, x in jobs:
                if took(now, p, x):
                    pts[p["index"]][now[p["index"]]["value"]] = now[p["index"]]["display"].strip()
                else:                              # another control moved it
                    stuck.add(p["index"])

    def probe_alone(wanted):
        for p, xs in wanted:
            for x in sorted(xs):
                got = put_safely(p, x)
                if got and abs(got["value"] - x) <= 1e-4 * max(1, p["max"] - p["min"]):
                    pts[p["index"]][got["value"]] = got["display"].strip()
            put_safely(p, p["value"])

    def restore():
        calm = 0
        for _ in range(30):                        # some controls move others, at times a moment later
            now = {p["index"]: p for p in read_params(*where)}
            if moved(now):
                for p in params:
                    here = spot(list(now.values()), p["index"], p["name"])
                    if p["quantized"] and here and here["value"] != p["value"]:
                        put_safely(p, p["value"])
                continue
            off = [p for p in params if abs(now[p["index"]]["value"] - p["value"]) > 1e-4]
            calm = 0 if off else calm + 1
            if calm == 2:
                return
            write_and_read([(p, p["value"]) for p in off]) if off else time.sleep(0.4)
        raise LiveError("Not every control returned to its value. Run 'undo' to restore them")

    grid = lambda p, n: {p["min"] + (p["max"] - p["min"]) * i / n for i in range(n + 1)}
    smooth = [p for p in params if not p["quantized"]]
    choices = [(p, {float(x) for x in range(int(p["min"]), int(p["max"]) + 1)}) for p in params
               if p["quantized"] and p["max"] - p["min"] <= 200]
    whole = lambda p: 1 < p["max"] - p["min"] <= 200 and (p["max"] - p["min"]) % 1 == 0
    named = set()                                  # whole positions only, such as 1/4 and 1/8: each one counts
    try:
        probe([(p, grid(p, 8)) for p in smooth])
        for p in smooth:
            seen = pts[p["index"]]
            if whole(p) and (all(x % 1 == 0 for x in seen) or any("/" in text for text in seen.values())):
                named.add(p["index"])
                pts[p["index"]] = {}
        every = lambda p: {p["min"] + n for n in range(int(p["max"] - p["min"]) + 1)}
        listed_ones = [p for p in smooth if p["index"] in named]
        probe([(p, {float(round(x)) for x in grid(p, 8)} | {p["min"] + 1}) for p in listed_ones])
        probe([(p, every(p)) for p in listed_ones if len(simplify(sorted(pts[p["index"]].items()))) > 2])
        for _ in range(2):
            probe([(p, curve_gaps(sorted(pts[p["index"]].items()))) for p in smooth if p["index"] not in named])
        restore()                                  # selectors go apart: they can change the unit of other controls
        probe_alone(choices)
        restore()
        probe_alone([(p, grid(p, 8)) for p in smooth if p["index"] in stuck])
    finally:
        restore()
    undo.unlink()
    plugin = bool(re.match("Plugin|AuPlugin", d.get("class_name") or ""))
    rows, flat_ones, unitless = [], [], []
    for p in params:
        points = sorted(pts[p["index"]].items())
        if len({label for _, label in points}) < 2:
            flat_ones.append(p["name"])
            continue
        if plugin and all(internal_only(dict(p, value=x, display=label)) for x, label in points):
            unitless.append(p["name"])
            continue
        listed = p["quantized"] or p["index"] in named and len(simplify(points)) > 2
        points = points if listed else simplify(points)
        rows.append(dict(name=p["name"], steps=len(points) - 1 if listed else 0,
                         points=[[round(x, 5), label] for x, label in points]))
    if not rows:
        raise LiveError("This plugin gives Live no units. Load its VST3 version, measure it with plugin_scale.py, or use --raw")
    folder = Path(a.output).expanduser() if a.output else HOME / "scales"
    folder.mkdir(parents=True, exist_ok=True)
    head = dict(device=a.name or d["name"], source="learned through Live")
    if d.get("class_name") and not re.match("Plugin|AuPlugin|Mx", d["class_name"]):
        head["class"] = d["class_name"]
    out = folder / (slug(head["device"]) + ".json")
    out.write_text(json.dumps(head, ensure_ascii=False)[:-1] + ', "params": [\n' + ",\n".join(
        json.dumps(r, ensure_ascii=False, separators=(",", ":")) for r in rows) + "\n]}\n", encoding="utf-8")
    print(f"{head['device']}: {len(rows)} parameters → {out}")
    if flat_ones:
        print("Always show the same text: " + ", ".join(flat_ones))
    if unitless:
        print("Without units in Live: " + ", ".join(unitless))


# ── Automation in a saved set ──────────────────────────────────────────────
def saved(node, path):
    """The Value attribute at a path of the file, or an empty text."""
    found = node.find(path)
    return "" if found is None else found.get("Value", "")


def target_name(target, parents):
    """(device or Mixer, control) of an automation target, with the names the user sees when the file has them."""
    steps, node = [], parents[target]
    while node in parents and parents[node].tag not in ("Devices", "DeviceChain"):
        steps.insert(0, node)
        node = parents[node]
    device = saved(node, "UserName") or saved(node, "PluginDesc/*/Name") or node.tag
    control = steps[-1] if steps else node
    if control.tag == "ParameterValue":            # a plugin control
        return device, saved(parents[control], "ParameterName") or "unnamed control"
    if control.tag.startswith("MacroControls."):
        return device, saved(node, control.tag.replace("Controls", "DisplayNames")) or control.tag
    if control.tag == "Send":
        return device, f"Send {chr(65 + list(parents[parents[control]]).index(parents[control]))}"
    return device, "/".join(s.tag for s in steps if s.tag not in ("Slot", "Value"))


def cmd_automation(a):
    path = Path(a.file).expanduser()
    try:
        with gzip.open(path) as f:
            live_set = ET.parse(f).getroot().find("LiveSet")
    except (ET.ParseError, EOFError, zlib.error, gzip.BadGzipFile):
        live_set = None
    if live_set is None:
        raise LiveError(f"{path.name} is not a readable Live set (.als)")
    parents = {child: node for node in live_set.iter() for child in node}
    targets = {t.get("Id"): t for t in live_set.iter("AutomationTarget")}
    main = live_set.find("MainTrack")
    main = live_set.find("MasterTrack") if main is None else main      # its name before Live 12
    curves, tempo, signature = [], None, None
    for t in [*live_set.find("Tracks"), *([] if main is None else [main])]:
        name = "Main" if t is main else saved(t, "Name/EffectiveName")
        for e in t.findall("AutomationEnvelopes/Envelopes/AutomationEnvelope"):
            target = targets.get(saved(e, "EnvelopeTarget/PointeeId"))
            points = [(float(p.get("Time")), p.get("Value")) for p in e.findall("Automation/Events/*")]
            if target is None or not points:
                continue
            kind = parents[target].tag
            if t is main and kind in ("Tempo", "TimeSignature"):
                tempo, signature = (points, signature) if kind == "Tempo" else (tempo, points)
                if len(points) == 1:               # every set has these two, without movement
                    continue
            curves.append((name, *target_name(target, parents), kind, points))
    if a.track:
        curves = [c for c in curves if a.track.lower() in c[0].lower()]

    # Bars need one time signature and minutes one tempo; with changes, show beats
    code = int(signature[0][1]) if signature and len(signature) == 1 else None
    bar = None if code is None else (code % 99 + 1) * 4 / 2 ** (code // 99)
    bpm = float(tempo[0][1]) if tempo and len(tempo) == 1 else None

    def place(beat):
        if beat < 0:
            return "start"
        text = f"beat {beat:g}" if bar is None else f"bar {round(beat / bar + 1, 2):g}"
        seconds = None if bpm is None else round(beat * 60 / bpm)
        return text if seconds is None else f"{text} ({seconds // 60}:{seconds % 60:02d})"

    def shown(device, kind, value):
        if value in ("true", "false"):
            return "on" if value == "true" else "off"
        number = float(value)
        if device == "Mixer" and kind in ("Volume", "Send"):           # saved as amplitude
            return f"{20 * math.log10(number):.1f} dB" if number > 0.00032 else "-inf dB"
        return f"{number:.4g}"

    print(f"{path.name} · saved {time.strftime('%Y-%m-%d %H:%M', time.localtime(path.stat().st_mtime))}"
          + (f" · {bpm:g} BPM" if bpm else ""))
    for name, device, control, kind, points in curves:
        print(f"{name} › {device} › {control}")
        print("    " + " → ".join(f"{place(beat)} {shown(device, kind, v)}" for beat, v in points))
    if not curves:
        print("No Arrangement automation" + (f" on tracks with '{a.track}'" if a.track else ""))


# ── Clips ──────────────────────────────────────────────────────────────────
def bar_text(beat, per_bar, unit):
    """A position as Live writes it: bar.beat.sixteenth. "+" means a little later than that sixteenth."""
    steps = beat / 0.25
    whole = round(steps) if abs(steps - round(steps)) < 0.02 else math.floor(steps)
    first = whole * 0.25
    bar = math.floor(first / per_bar + 1e-9)
    left = first - bar * per_bar
    beats = math.floor(left / unit + 1e-9)
    return f"{bar + 1}.{beats + 1}.{round((left - beats * unit) / 0.25) + 1}" + ("+" if steps - whole > 0.02 else "")


def file_seconds(path, known={}):
    """Length of a WAV file, or why it is not known. Only the header is read."""
    if path not in known:
        import wav
        try:
            with open(path, "rb") as f:
                h = wav.header(f, Path(path).name)
            known[path] = h["frames"] / h["rate"], None
        except FileNotFoundError:
            known[path] = None, "file not found"
        except (wav.WavError, OSError, ValueError, ArithmeticError, struct.error):
            known[path] = None, None               # another format, or a folder that cannot be read
    return known[path]


def warped_speed(c, bpm):
    """How fast a clip with Warp plays its file: 1 is the natural speed. None if the markers do not say it."""
    marks = [(m["beat_time"], m["sample_time"]) for m in c.get("warp_markers") or []]
    first, last = c.get("loop_start"), c.get("loop_end")
    if len(marks) < 2 or None in (first, last) or last <= first:
        return None

    def second(beat):                              # outside the markers, the nearest two decide
        (x0, y0), (x1, y1) = next((q for q in zip(marks, marks[1:]) if beat <= q[1][0]), marks[-2:])
        return y0 + (beat - x0) * (y1 - y0) / (x1 - x0) if x1 > x0 else y0
    return (second(last) - second(first)) / ((last - first) * 60 / bpm)


def clip_state(c, bpm):
    """What the clip does, and what looks like an accident."""
    facts, problems = [], []
    if c.get("warping"):
        speed = warped_speed(c, bpm)
        facts.append("Warp on" + (f", plays at {speed * 100:.1f} % of its speed" if speed and abs(speed - 1) > 0.0005 else ""))
    if c.get("looping"):
        facts.append("Loop on")
    length, reason = file_seconds(c["file_path"]) if c.get("file_path") else (None, None)
    if reason:
        problems.append(reason)
    if not c.get("warping") and not c.get("looping") and None not in (c.get("loop_start"), c.get("loop_end")):
        if c["loop_start"] > 0.001:                # without Warp, Live gives these in seconds of the file
            problems.append(f"starts {c['loop_start']:.3f} s into the file")
        if length and length - c["loop_end"] > 0.001:
            problems.append(f"ends {length - c['loop_end']:.3f} s before the file does")
        # Live keeps the length that a Session clip had with Warp, and its copies take that length
        short = c["loop_end"] - c["loop_start"] - c["length"] * 60 / bpm if "start_time" not in c and c.get("length") else 0
        if short > 0.01:
            problems.append(f"a new copy to the Arrangement would end {short:.3f} s early")
    return facts, problems


def cmd_clips(a):
    now = call("get_session_info")
    unit = 4 / now["signature_denominator"]
    per_bar = now["signature_numerator"] * unit
    place = lambda beat: bar_text(beat, per_bar, unit)
    state = lambda c: clip_state(c, now["tempo"])
    tracks, found, warped, listed, empty = snapshot()["tracks"], 0, 0, 0, []
    if a.track is not None:
        shown = [pick(tracks, a.track, "track")]
    else:
        shown = tracks
    for t in shown:
        rows = [(f"slot {q['index']}", c, 1) for q in t.get("clip_slots") or [] for c in [q.get("clip")]
                if c and c.get("is_audio_clip")]
        line = []
        for c in sorted(t.get("arrangement_clips") or [], key=lambda c: c["start_time"]):
            if not c.get("is_audio_clip"):
                continue
            last = line[-1] if line else None
            if last and abs(last["end"] - c["start_time"]) < 0.005 and last["clip"]["name"] == c["name"] \
                    and state(last["clip"]) == state(c):
                last.update(end=c["end_time"], times=last["times"] + 1)        # a loop copied many times
            else:
                line.append(dict(clip=c, start=c["start_time"], end=c["end_time"], times=1))
        rows += [(f"{place(q['start'])} – {place(q['end'])}", q["clip"], q["times"]) for q in line]
        if rows:
            print(f"{t['index']:>3} {t['name']}" + (" [M]" if t.get("mute") else ""))
        for where, c, times in rows:
            facts, problems = state(c)
            found, warped, listed = found + bool(problems), warped + bool(c.get("warping")), listed + 1
            print(f"      {where:<20} {c['name']}" + (f" ×{times}" if times > 1 else "")
                  + "".join(f"  · {x}" for x in facts) + "".join(f"  ← {x}" for x in problems))
    if a.track is None:
        spans = sorted((c["start_time"], c["end_time"]) for t in tracks if not t.get("mute") for c in t.get("arrangement_clips") or [])
        end = 0.0
        for start, stop in spans:
            if start - end > 0.01:
                empty.append(f"{place(end)} – {place(start)}")
            end = max(end, stop)
        if spans:
            print(f"Arrangement: ends at {place(end)}" + (f"; no clip at {', '.join(empty)}" if empty else "; no empty space")
                  + " (muted tracks left out)")
    notes = [f"{found} to check, unless they were cut on purpose"] if found else []
    notes += [f"{warped} with Warp on: right for a loop, not for a whole song"] if warped else []
    notes += [f"{len(empty)} empty {'place' if len(empty) == 1 else 'places'} in the Arrangement"] if empty else []
    print("; ".join(notes) or "Nothing to check")
    if listed:
        print("A start marker moved by hand cannot be read: look at Start in the clip view")


# ── Meters ─────────────────────────────────────────────────────────────────
def cmd_listen(a):
    """Read the meters of a passage. It never stops a playback that it did not start."""
    need("get_transport", "Measuring a passage")
    if not 0 < a.bars <= 64:
        raise LiveError("--bars goes from a fraction of a bar to 64")
    now = call("get_transport")
    bar = now["signature_numerator"] * 4 / now["signature_denominator"]
    ours, wanted = not now["is_playing"], a.bars * bar * 60 / now["tempo"]
    if a.at is not None and not ours:
        raise LiveError("Live is already playing. Ask the user before stopping it, or measure without --at")
    cut = []                                       # a signal only leaves a note: raising from it can skip the `finally`
    for name in ("SIGINT", "SIGTERM", "SIGHUP"):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), lambda *_: cut.append(True))
    seen, first, last, begin = {}, None, None, time.monotonic()
    try:
        if ours:
            call("start_playback")
            begin = time.monotonic()
        while time.monotonic() - begin < wanted and not cut:
            t, s = call_many([("get_transport", {}), ("get_session_snapshot", dict(include_notes=False, include_params=False))])
            for x in (t, s):
                if isinstance(x, LiveError):
                    raise x
            if not t["is_playing"]:
                if first is None and time.monotonic() - begin < 2:
                    continue                       # it has not started yet
                break
            last = t["current_song_time"] / bar + 1
            if first is None:
                first = last
                late = (time.monotonic() - begin) * now["tempo"] / 60 / bar
                if a.at is not None and not a.at - 0.05 <= first <= a.at + late + 0.05:
                    raise LiveError(f"Playback started at bar {first:.1f}, not {a.at:g}, so nothing was measured. Live starts from "
                                    "the insertion marker: click that bar in an empty part of the Arrangement")
            for q in all_tracks(s):
                pair = [q.get(f"output_meter_{side}") for side in ("left", "right")]
                pair = [q.get("output_meter_level")] * 2 if None in pair else pair
                if None not in pair:
                    seen.setdefault((q["type"], q["index"], q["name"]), []).append(pair)
    finally:
        if ours and call("get_transport")["is_playing"]:       # a second stop would send the start to 1.1.1
            call("stop_playback")
    if cut:
        raise LiveError("interrupted" + ("; playback stopped" if ours else ""))
    if first is None:
        raise LiveError("Live did not start playing")
    if not seen:
        raise LiveError("This Remote Script gives no meters")
    print(f"Bars {first:.1f} to {last:.1f}, {max(map(len, seen.values()))} readings. Meters from 0 to 1, not dB: compare them only "
          "with another reading of the same length")
    print(f"  {'':<28} {'highest':>8} {'average':>8} {'left':>6} {'right':>6}")
    for (_, _, name), rows in seen.items():
        l, r = ([x[i] for x in rows] for i in (0, 1))
        both = [max(x) for x in rows]
        mean = lambda v: sum(v) / len(v)
        print(f"  {name:<28} {max(both):>8.2f} {mean(both):>8.2f} {mean(l):>6.2f} {mean(r):>6.2f}")
    print("Playback stopped" if ours else "Playback was already on and goes on")


def cmd_raw(a):
    print(json.dumps(call(a.command, 60, **json.loads(a.params)), ensure_ascii=False, indent=1))


def main():
    for stream in (sys.stdout, sys.stderr):        # Windows consoles default to a legacy code page
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status").set_defaults(f=cmd_status)
    p = sub.add_parser("map"); p.add_argument("--json", action="store_true")
    p.add_argument("--racks", action="store_true", help="list the devices inside racks, with their positions"); p.set_defaults(f=cmd_map)
    p = sub.add_parser("params"); p.add_argument("track"); p.add_argument("device")
    p.add_argument("--scale", help="scale name, if the device was renamed"); p.add_argument("--ranges", action="store_true", help="also show what each parameter accepts")
    p.set_defaults(f=cmd_params)
    p = sub.add_parser("learn"); p.add_argument("track"); p.add_argument("device")
    p.add_argument("--name", help="original device name, if it was renamed or loaded from a preset")
    p.add_argument("-o", "--output", help="output folder"); p.set_defaults(f=cmd_learn)
    p = sub.add_parser("set"); p.add_argument("track"); p.add_argument("device"); p.add_argument("values", nargs="+")
    p.add_argument("--raw", action="store_true"); p.add_argument("--scale")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--nudge", action="store_true", help="move each parameter before setting it; forces the plugin to update")
    p.set_defaults(f=cmd_set)
    p = sub.add_parser("mix"); p.add_argument("track", nargs="?"); p.add_argument("values", nargs="*")
    p.add_argument("--dry-run", action="store_true"); p.set_defaults(f=cmd_mix)
    p = sub.add_parser("find"); p.add_argument("text"); p.add_argument("--category", required=True, choices=CATEGORIES)
    p.set_defaults(f=cmd_find)
    p = sub.add_parser("new-track"); p.add_argument("name"); p.add_argument("--audio", action="store_true")
    p.set_defaults(f=cmd_new_track)
    p = sub.add_parser("load"); p.add_argument("track"); p.add_argument("item")
    p.add_argument("--category", choices=CATEGORIES); p.set_defaults(f=cmd_load)
    p = sub.add_parser("clip"); p.add_argument("track"); p.add_argument("slot", type=int)
    p.add_argument("--bars", type=float, required=True); p.add_argument("--name")
    p.add_argument("--notes", help="JSON list of notes, or - for stdin"); p.set_defaults(f=cmd_clip)
    p = sub.add_parser("clips"); p.add_argument("--track"); p.set_defaults(f=cmd_clips)
    p = sub.add_parser("automation"); p.add_argument("file"); p.add_argument("--track", help="only tracks whose name contains this")
    p.set_defaults(f=cmd_automation)
    p = sub.add_parser("listen"); p.add_argument("--bars", type=float, default=4)
    p.add_argument("--at", type=float, help="the bar where it must start; otherwise it stops at once"); p.set_defaults(f=cmd_listen)
    p = sub.add_parser("raw"); p.add_argument("command"); p.add_argument("params", nargs="?", default="{}")
    p.set_defaults(f=cmd_raw)
    sub.add_parser("undo").set_defaults(f=cmd_undo)
    p = sub.add_parser("backup"); p.add_argument("file", nargs="?"); p.set_defaults(f=cmd_backup)
    p = sub.add_parser("diff"); p.add_argument("file"); p.add_argument("--track"); p.set_defaults(f=cmd_diff)
    p = sub.add_parser("restore"); p.add_argument("file"); p.add_argument("--track")
    p.add_argument("--to", metavar="TRACK", help="put the values of --track, as the backup holds it, in this track of the open set")
    p.add_argument("--dry-run", action="store_true"); p.set_defaults(f=cmd_restore)
    a = ap.parse_args()
    try:
        a.f(a)
    except (LiveError, OSError, ValueError) as e:
        sys.exit(f"ERROR: {e}")


if __name__ == "__main__":
    main()
