#!/usr/bin/env python3
"""Control Ableton Live through the AbletonMCP Remote Script socket.

Standard library only (Python 3.9+). Works from any agent or shell; no MCP client needed.
Indices start at 0.

Read
  live.py status                          script version, tempo, transport
  live.py map [--json]                    tracks, devices, clips, returns and main
  live.py params TRACK DEVICE             parameter values in real units
  live.py find TEXT --category CAT        search Live's browser (1.9+)

Change (each one is read back)
  live.py set TRACK DEVICE "Name=Value"…  set parameters
  live.py mix [TRACK] [vol=-6 pan=10L A=-12 mute=on]   read or set the mixer (1.9+)
  live.py new-track NAME [--audio]        append a track
  live.py load TRACK ITEM [--category C]  load a device by exact name, or any item by uri
  live.py clip TRACK SLOT --bars N [--name X] [--notes FILE]   new MIDI clip

Safety
  live.py undo                            revert the last set, mix or restore
  live.py backup [FILE]                   save every exposed parameter
  live.py diff FILE                       compare the set with a backup
  live.py restore FILE [--track T]        go back to the backup values
  live.py raw COMMAND ['{"json": 1}']     send any Remote Script command

TRACK and DEVICE take an index or a name (a unique part is enough). Use a return's
name for returns and "main" for the main track.
"set" takes real values ("Threshold=-6 dB") when a measured scale exists or, with
script 1.9+, the text Live shows. --raw takes Live's internal values (usually 0 to 1).
"""
import argparse, json, os, re, socket, sys, time
from pathlib import Path

HOST, PORT = "127.0.0.1", int(os.environ.get("ABLETON_LIVE_PORT", 9877))
HOME = Path(os.environ.get("ABLETON_LIVE_SKILL_HOME", Path.home() / ".ableton-live-skill"))
SCALES = [HOME / "scales", Path(__file__).resolve().parent.parent / "assets" / "scales"]


class LiveError(Exception):
    pass


def call(kind, timeout=15, **params):
    try:
        with socket.create_connection((HOST, PORT), 5) as s:
            s.settimeout(timeout)
            s.sendall(json.dumps({"type": kind, "params": params}).encode())
            buf = b""
            while True:
                chunk = s.recv(65536)
                if not chunk:
                    raise LiveError(f"Live closed the connection during '{kind}'")
                buf += chunk
                try:
                    r = json.loads(buf.decode())
                    break
                except ValueError:
                    continue
    except ConnectionRefusedError:
        raise LiveError(f"No connection on port {PORT}. Is Live open, with AbletonMCP selected as a "
                        "Control Surface in Settings > Link, Tempo & MIDI?")
    except socket.timeout:
        raise LiveError(f"Live did not answer '{kind}' within {timeout} s (is a dialog open?)")
    if r.get("status") != "success":
        raise LiveError(r.get("message", "unknown error"))
    return r["result"]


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


def find_track(key):
    tracks = all_tracks()
    if str(key).isdigit():
        tracks = [t for t in tracks if t["type"] == "track"]
    elif str(key).lower() in ("main", "master"):
        return tracks[-1]
    return pick(tracks, key, "track")


def locate(track, device):
    t = find_track(track)
    return t, pick(t.get("devices", []), device, "device")


def read_params(kind, track, device, display=False):
    """Device parameters. display=True adds the text Live shows (1.9+)."""
    if kind == "track" and not (display and has("get_device_chain")):
        return call("get_device_parameters", track_index=track, device_index=device)["device"]["parameters"]
    need("get_device_chain", "Editing returns or main")
    chain = call("get_device_chain", track_type=kind, track_index=track)
    d = next((d for d in chain["devices"] if d["device_path"] == [device]), None)
    if d is None or d.get("parameters_truncated"):
        if kind == "track":
            return read_params(kind, track, device)
        raise LiveError("The device has too many parameters to read in full")
    ids = dict(track_type=kind, track_index=track, target_id=chain["target_id"],
               device_path=d["device_path"], device_id=d["target_id"])
    return [dict(p, index=p["parameter_index"], ids=dict(ids, parameter_index=p["parameter_index"],
                                                         parameter_id=p["parameter_id"])) for p in d["parameters"]]


# ── Scales ────────────────────────────────────────────────────────────────
def load_scale(name):
    for folder in SCALES:
        for f in sorted(folder.glob("*.json")) if folder.is_dir() else []:
            s = json.loads(f.read_text(encoding="utf-8"))
            if s["device"].lower() == name.lower():
                return s
    return None


def quantity(text):
    """'1.2 kHz' -> (1200, 'hz'); '0.3 s' -> (300, 'ms'); '-3 dB' -> (-3, 'db')."""
    m = re.fullmatch(r"\s*([+-]?\d+(?:[.,]\d+)?)\s*([a-zA-Z%:]*\d*)\s*(?:IPS)?\s*", str(text))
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


def scale_entry(scale, name):
    return next((p for p in scale["params"] if p["name"].lower() == name.lower()), None) if scale else None


# ── Commands ────────────────────────────────────────────────────────────────
def cmd_status(a):
    info, s = call("get_script_info"), call("get_session_info")
    print(f"Remote Script {info.get('script_version', '?')} · {s['tempo']:g} BPM · "
          f"{s['signature_numerator']}/{s['signature_denominator']} · {s['track_count']} tracks · "
          f"{s['return_track_count']} returns · {'playing' if s['is_playing'] else 'stopped'}")


def cmd_map(a):
    s = snapshot()
    if a.json:
        print(json.dumps(s, ensure_ascii=False))
        return
    def line(tag, t):
        flags = "".join(c for c, k in (("M", "mute"), ("S", "solo"), ("R", "arm")) if t.get(k))
        clips = [c["index"] for c in t.get("clip_slots", []) if c.get("has_clip")]
        print(f"{tag} {t.get('name') or 'Main'}" + (f" [{flags}]" if flags else "") + (f"  clips:{clips}" if clips else ""))
        for d in t.get("devices", []):
            print(f"      {d['index']} {d['name']}")
    for t in s["tracks"]:
        line(f"{t['index']:>3}", t)
    for t in s.get("return_tracks", []):
        line("ret", t)
    if s.get("master_track"):
        line("main", s["master_track"])


def cmd_params(a):
    t, d = locate(a.track, a.device)
    scale = load_scale(a.scale or d["name"])
    params = read_params(t["type"], t["index"], d["index"], display=not scale)
    note = "" if scale else "  (as shown by Live)" if "display" in params[0] else "  (no scale: internal values)"
    print(f"{t['index']} {t['name']} › {d['index']} {d['name']}{note}")
    for p in params:
        e = scale_entry(scale, p["name"])
        text = to_display(e, p["value"]) if e else p.get("display") or f"[{p['min']:g}..{p['max']:g}]"
        print(f"  {p['index']:>3} {p['name']:<24} {p['value']:.4f}  {text}")


def write_display(c):
    """Write the text Live would show.

    Live rejects some valid texts: controls that round on screen ("45 %", "2 kHz") and
    whole-step ones (octaves). For those, search by writing and reading, a short audible sweep.
    """
    text, ids = c["ask"].replace(",", "."), c["ids"]
    try:
        return call("set_device_parameter_value", display_value=text, **ids)
    except LiveError as e:
        reason = str(e)
    want = quantity(text)
    if want and "mismatch" in reason and want[0] == int(want[0]) and c["min"] <= want[0] <= c["max"]:
        return call("set_device_parameter_value", value=want[0], **ids)
    if not want or "without ambiguity" not in reason:
        raise LiveError(f"Live rejects '{c['ask']}' for {c['name']}: {reason}")
    lo, hi, best = c["min"], c["max"], None
    for _ in range(14):
        mid = (lo + hi) / 2
        got = quantity(call("set_device_parameter_value", value=mid, **ids).get("display", ""))
        if not got or got[1] != want[1]:
            break
        if best is None or abs(got[0] - want[0]) < best[0]:
            best = (abs(got[0] - want[0]), mid)
        if best[0] < 1e-9:
            return
        lo, hi = (mid, hi) if got[0] < want[0] else (lo, mid)
    call("set_device_parameter_value", value=best[1] if best else c["old"], **ids)


def write(changes, nudge=False):
    """Write, then read back. Returns the failures; the write's own answer is not trusted."""
    place = lambda c: (c.get("type", "track"), c["track"], c["device"])
    guarded = {}
    def put(c, value):
        if place(c)[0] == "track":
            return call("set_device_parameter", track_index=c["track"], device_index=c["device"],
                        parameter_index=c["index"], value=value)
        if place(c) not in guarded:
            guarded[place(c)] = {p["index"]: p["ids"] for p in read_params(*place(c), display=True)}
        return call("set_device_parameter_value", value=value, **guarded[place(c)][c["index"]])
    for c in changes:
        if c.get("ask"):
            write_display(c)
            continue
        if nudge:
            span = c["max"] - c["min"]
            step = -0.02 * span if c["new"] - 0.02 * span >= c["min"] else 0.02 * span
            if c.get("steps"):
                step = (span / c["steps"]) * (-1 if c["new"] > c["min"] else 1)
            put(c, c["new"] + step)
            time.sleep(0.12)
        put(c, c["new"])
        if nudge:
            time.sleep(0.08)
    now, failed = {}, []
    for key in {place(c) for c in changes}:
        for p in read_params(*key, display=any(c.get("ask") for c in changes)):
            now[key + (p["index"],)] = p
    for c in changes:
        p = now[place(c) + (c["index"],)]
        if c.get("ask"):
            c["new"], c["new_text"] = p["value"], p["display"]
            want, got = quantity(c["ask"]), quantity(p["display"])
            near = want and got and want[1] == got[1] and abs(want[0] - got[0]) <= 0.02 * max(abs(want[0]), 1)
            if not near and c["ask"].strip().lower() != p["display"].strip().lower():
                failed.append(c)
        elif abs(p["value"] - c["new"]) > 0.002 * max(1, c["max"] - c["min"]):
            failed.append(c)
    return failed


def save_undo(changes):
    folder = HOME / "undo"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{time.time_ns()}.json").write_text(json.dumps(changes, ensure_ascii=False), encoding="utf-8")


def report(changes, failed):
    for c in changes:
        print(f"  {'✗' if c in failed else '✓'} {c['name']}: {c['old_text']} → {c['new_text']}")
    if failed:
        raise LiveError(f"{len(failed)} parameter(s) did not take the requested value")


def cmd_set(a):
    t, d = locate(a.track, a.device)
    scale = None if a.raw else load_scale(a.scale or d["name"])
    live_text = not a.raw and not scale and has("set_device_parameter_value")
    if not a.raw and not scale and not live_text:
        raise LiveError(f"No scale for '{d['name']}'. Measure it with plugin_scale.py (VST3) or use --raw.")
    params = read_params(t["type"], t["index"], d["index"], display=live_text)
    if live_text and "display" not in params[0]:
        raise LiveError("Live gives no display text for this device; use --raw")
    changes = []
    for item in a.values:
        name, sep, val = item.partition("=")
        if not sep:
            raise LiveError(f"Missing '=' in '{item}'")
        p = pick(params, name.strip(), "parameter")
        e = scale_entry(scale, p["name"])
        if a.raw:
            try:
                new = float(val)
            except ValueError:
                raise LiveError(f"--raw needs a number, not '{val}'")
            if not p["min"] <= new <= p["max"]:
                raise LiveError(f"{p['name']} accepts {p['min']:g} to {p['max']:g}")
        elif live_text:
            new = p["value"]
        elif e:
            new = to_raw(e, val)
        else:
            raise LiveError(f"The scale has no '{p['name']}'; use --raw in a separate call")
        show = (lambda v, e=e: to_display(e, v)) if e else (lambda v, p=p: p.get("display") or f"{v:.4f}")
        extra = dict(ask=val.strip(), ids=p["ids"]) if live_text else {}
        changes.append(dict(extra, type=t["type"], track=t["index"], device=d["index"], index=p["index"], name=p["name"],
                            track_name=t["name"], device_name=d["name"], old=p["value"], new=new,
                            min=p["min"], max=p["max"], steps=e["steps"] if e else 0,
                            old_text=show(p["value"]), new_text=val.strip()))
    print(f"{t['name']} › {d['name']}" + ("  (dry run)" if a.dry_run else ""))
    if a.dry_run:
        for c in changes:
            print(f"  · {c['name']}: {c['old_text']} → {c['new_text']}"
                  + ("  [converted by Live on write]" if c.get("ask") else f"  [internal {c['new']:.4f}]"))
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
        d = next((d for d in t.get("devices", []) if d["index"] == c["device"]), {})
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
    return {(t["type"], t["index"], t["name"], d["index"], d["name"], p["index"], p["name"]): p
            for t in all_tracks(s) for d in t.get("devices", []) for p in d.get("parameters", [])}


def cmd_backup(a):
    f = Path(a.file).expanduser() if a.file else HOME / "backups" / time.strftime("%Y%m%d-%H%M%S.json")
    if f.exists():
        raise LiveError(f"{f} already exists; pick another name")
    f.parent.mkdir(parents=True, exist_ok=True)
    s = snapshot(True)
    f.write_text(json.dumps(s, ensure_ascii=False), encoding="utf-8")
    print(f"{len(flat(s))} parameters saved to {f}")


def differences(path, only=None):
    old, now = flat(json.loads(Path(path).expanduser().read_text(encoding="utf-8"))), flat(snapshot(True))
    if only is not None:
        keep = find_track(only)
        old = {k: v for k, v in old.items() if (k[0], k[2]) == (keep["type"], keep["name"])}
    diff = [(k, v, now[k]) for k, v in old.items() if k in now and abs(v["value"] - now[k]["value"]) > 1e-4]
    return diff, [k for k in old if k not in now]


def cmd_diff(a):
    diff, missing = differences(a.file, a.track)
    for k, o, n in diff:
        e = scale_entry(load_scale(k[4]), k[6])
        f = (lambda v: to_display(e, v)) if e else (lambda v: f"{v:.4f}")
        print(f"  {k[2]} › {k[4]} › {k[6]}: {f(o['value'])} → {f(n['value'])}")
    print(f"{len(diff)} changes" + (f"; {len(missing)} parameters in the backup no longer exist" if missing else ""))


def cmd_restore(a):
    diff, missing = differences(a.file, a.track)
    changes = [dict(type=k[0], track=k[1], track_name=k[2], device=k[3], device_name=k[4], index=k[5], name=f"{k[4]} › {k[6]}",
                    old=n["value"], new=o["value"], min=n["min"], max=n["max"],
                    old_text=f"{n['value']:.4f}", new_text=f"{o['value']:.4f}") for k, o, n in diff]
    if a.dry_run or not changes:
        print(f"{len(changes)} parameters to restore; {len(missing)} no longer exist")
        return
    save_undo(changes)
    report(changes, write(changes))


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
    print(f"  ✓ {t['name']}: {' › '.join(after)}")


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


def cmd_raw(a):
    print(json.dumps(call(a.command, 60, **json.loads(a.params)), ensure_ascii=False, indent=1))


def main():
    for stream in (sys.stdout, sys.stderr):        # Windows consoles default to a legacy code page
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status").set_defaults(f=cmd_status)
    p = sub.add_parser("map"); p.add_argument("--json", action="store_true"); p.set_defaults(f=cmd_map)
    p = sub.add_parser("params"); p.add_argument("track"); p.add_argument("device")
    p.add_argument("--scale", help="scale name, if the device was renamed"); p.set_defaults(f=cmd_params)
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
    p = sub.add_parser("raw"); p.add_argument("command"); p.add_argument("params", nargs="?", default="{}")
    p.set_defaults(f=cmd_raw)
    sub.add_parser("undo").set_defaults(f=cmd_undo)
    p = sub.add_parser("backup"); p.add_argument("file", nargs="?"); p.set_defaults(f=cmd_backup)
    p = sub.add_parser("diff"); p.add_argument("file"); p.add_argument("--track"); p.set_defaults(f=cmd_diff)
    p = sub.add_parser("restore"); p.add_argument("file"); p.add_argument("--track")
    p.add_argument("--dry-run", action="store_true"); p.set_defaults(f=cmd_restore)
    a = ap.parse_args()
    try:
        a.f(a)
    except (LiveError, OSError, ValueError) as e:
        sys.exit(f"ERROR: {e}")


if __name__ == "__main__":
    main()
