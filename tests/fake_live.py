"""A small stand-in for Live: same socket protocol as AbletonMCP's Remote Script, in-memory set.

Response shapes were copied from Remote Script 1.9.0. `version` 1.7 removes the newer commands.
"""
import json
import socketserver
import threading
import time
from pathlib import Path

NEW = ["get_device_chain", "set_device_parameter_value", "get_mixer_state", "set_track_mixer", "search_browser",
       "get_transport"]
BROWSER = {
    "instruments": [("Drift", "query:Synths#Drift"), ("Operator", "query:Synths#Operator")],
    "audio_effects": [("Echo", "query:AudioFx#Echo"), ("Reverb", "query:AudioFx#Reverb")],
    "midi_effects": [], "plugins": [("Folder Synth", "query:Plugins#Folder%20Synth"),
                                    ("Raum", "query:Plugins#AUv2:NI:Raum"), ("Raum", "query:Plugins#VST3:NI:Raum"),
                                    ("Old Echo", "query:Plugins#AUv2:X:Old"), ("Old Echo", "query:Plugins#VST:Local:Old")],
}


def param(name, value, text=None, low=0.0, high=1.0, choices=None, enabled=True):
    if choices:
        text, high = lambda v: choices[int(v)], len(choices) - 1
    return dict(name=name, value=value, min=low, max=high, text=text or (lambda v: f"{v:.2f}"), choices=choices, enabled=enabled)


def rack(name, *chains, returns=()):
    """Each chain is a list of devices."""
    rows = [dict(name=f"Chain {i + 1}", kind=kind, index=i, devices=devices, volume=0.85, panning=0.0, mute=False, solo=False)
            for kind, group in (("chains", chains), ("return_chains", returns)) for i, devices in enumerate(group)]
    return dict(name=name, class_name="AudioEffectGroupDevice", params=[param("Device On", 1.0), param("Macro 1", 0.0)], chains=rows)


def ssl_param(name, value):
    """Shows what the plugin shows, as Live does: straight lines or steps between the measured points."""
    path = Path(__file__).parent.parent / "skills/ableton-live/assets/scales/plugins/uadx-ssl-g-bus-compressor.json"
    entry = next(q for q in json.loads(path.read_text(encoding="utf-8"))["params"] if q["name"] == name)
    points = entry["points"]

    def text(v):
        if entry["steps"]:
            return min(points, key=lambda q: abs(q[0] - v))[1]
        (x0, a), (x1, b) = next((q for q in zip(points, points[1:]) if v <= q[1][0]), points[-2:])
        a, b = float(a.split()[0]), float(b.split()[0])
        return f"{a + (b - a) * (v - x0) / (x1 - x0):.1f} dB"
    return param(name, value, text)


class FakeLive:
    def __init__(self, version="1.9.0"):
        self.version, self.log, self.frozen, self.playing = version, [], False, False
        self.marker, self.began, self.deaf = 0.0, 0.0, False                      # beats, seconds
        bus = dict(name="UADx SSL G Bus Compressor", params=[param("Device On", 1.0), ssl_param("Ratio", 0.0), ssl_param("Thresh", 1.0)])
        echo = dict(name="Echo", class_name="Echo", params=[
            param("Device On", 1.0),
            param("Feedback", 0.2, lambda v: f"{round(v * 150)} %"),
            param("L Time", 0.5, lambda v: f"{v * 1000:.0f} ms"),
            param("Oct", 0, lambda v: f"{v:g}", -3, 3),
            param("Freq", 0.5, lambda v: f"{20 * 1000 ** v:.0f} Hz"),
            param("Release", 1, lambda v: [".1", ".2", ".4", ".6", ".8", "1.2", "A"][round(v)], 0, 6),
            param("Mode", 1, choices=["Sync", "Time", "Off"])])
        self.sampler = dict(name="Sampler", class_name="MultiSampler", params=[
            param("Device On", 1.0), param("Osc On", 0, choices=["Off", "On"]),
            param("Volume", 0.5, lambda v: f"{v * 48 - 36:.1f} dB"), param("Decay", 0.6, lambda v: f"{v * 1000:.0f} ms")])
        self.audio_unit = dict(name="Raum", class_name="AuPluginDevice", params=[param("Device On", 1.0), param("Mix", 0.05)])
        self.tracks = [self.track("Kick"), self.track("2 Drum Bus", [bus]), self.track("Pad", [echo])]
        self.returns = [self.track("A-Reverb", [dict(name="Reverb", params=[param("Decay", 0.5, lambda v: f"{v * 10:.1f} s")])]),
                        self.track("B-Delay")]
        self.main = self.track("Main")

    @staticmethod
    def track(name, devices=()):
        return dict(name=name, devices=list(devices), volume=0.0, pan=0.0, mute=False, solo=False, sends=[0.0, 0.0], clips={},
                    session=[], arrangement=[])

    @staticmethod
    def audio(name, start, end, **more):
        """An audio clip without Warp, as Live 12.4 describes it: loop_start and loop_end are seconds of the file."""
        return dict(dict(name=name, start_time=start, end_time=end, length=end - start, is_audio_clip=True, is_midi_clip=False,
                         looping=False, warping=False, loop_start=0.0, loop_end=(end - start) / 2), **more)

    # helpers
    def reshape(self):
        """Like Live's Sampler: a switch inserts controls before the others."""
        rows = [q for q in self.sampler["params"] if q["name"] != "O Volume"]
        if rows[1]["value"]:
            old = [q for q in self.sampler["params"] if q["name"] == "O Volume"]
            rows[2:2] = old or [param("O Volume", 0.1, lambda v: f"{v * 100:.0f} %")]
        self.sampler["params"] = rows

    def place(self, p):
        kind = p.get("track_type", "track")
        return self.main if kind == "master" else (self.returns if kind == "return" else self.tracks)[p["track_index"]]

    def device(self, p):
        """By path, as Live does: device, or device, chain, device..."""
        parent, d = self.place(p), None
        for i, n in enumerate(p["device_path"]):
            if i % 2 == 0:
                d = parent["devices"][n]
            else:
                parent = [c for c in d["chains"] if c["kind"] == "chains"][n]
        return d

    def device_json(self, i, d, full=False):
        out = dict(index=i, name=d["name"], class_name=d.get("class_name", "PluginDevice"))
        if full:
            out["parameters"] = [dict(name=q["name"], value=q["value"], min=q["min"], max=q["max"], index=j,
                                      is_quantized=bool(q["choices"]), is_enabled=q["enabled"])
                                 for j, q in enumerate(d["params"])]
        if "chains" in d:
            out["chains"] = [dict(index=c["index"], kind=c["kind"], chain_name=c["name"], volume=c["volume"], panning=c["panning"],
                                  mute=c["mute"], solo=c["solo"],
                                  devices=[self.device_json(n, x, full) for n, x in enumerate(c["devices"])]) for c in d["chains"]]
        return out

    def track_json(self, i, t, full):
        slots = [dict(index=n, has_clip=n in t["clips"] or n < len(t["session"]),
                      clip=t["session"][n] if n < len(t["session"]) else None) for n in range(3)]
        volume = 0.0 if t["volume"] is None else 0.85 + t["volume"] / 40          # Live's internal value, -18 to 0 dB
        sends = [dict(index=n, name=r["name"], value=v) for n, (r, v) in enumerate(zip(self.returns, t["sends"]))]
        return dict(index=i, name=t["name"], mute=t["mute"], solo=t["solo"], clip_slots=slots,
                    volume=volume, panning=t["pan"], sends=sends, arrangement_clips=t["arrangement"],
                    devices=[self.device_json(n, d, full) for n, d in enumerate(t["devices"])])

    # commands
    def get_script_info(self, p):
        return dict(script_version=self.version, capabilities=NEW if self.version >= "1.9" else [])

    def get_session_info(self, p):
        return dict(tempo=120.0, signature_numerator=4, signature_denominator=4, track_count=len(self.tracks),
                    return_track_count=len(self.returns), is_playing=self.playing)

    def get_session_snapshot(self, p):
        full = p["include_params"]
        master = self.track_json(0, self.main, full)
        del master["name"], master["index"]
        out = dict(tracks=[self.track_json(i, t, full) for i, t in enumerate(self.tracks)],
                   return_tracks=[self.track_json(i, t, full) for i, t in enumerate(self.returns)], master_track=master)
        for i, t in enumerate([*out["tracks"], *out["return_tracks"], master]):
            level = 0.1 * (i + 1) * self.playing
            t.update(output_meter_left=level, output_meter_right=level / 2, output_meter_level=level)
        return out

    def get_transport(self, p):
        beats = self.marker + (time.monotonic() - self.began) * 2 * self.playing
        return dict(tempo=120.0, signature_numerator=4, signature_denominator=4, is_playing=self.playing, current_song_time=beats)

    def start_playback(self, p):
        self.log.append("play")
        self.playing, self.began = not self.deaf, time.monotonic()
        return {}

    def stop_playback(self, p):
        self.log.append("stop")
        self.playing = False
        return {}

    def get_device_parameters(self, p):
        return dict(device=self.device_json(0, self.tracks[p["track_index"]]["devices"][p["device_index"]], True))

    def store(self, q, value):
        self.log.append((q["name"], round(value, 4)))
        value = round(value) if q["name"] == "Release" else value          # a selector that Live does not declare
        if not self.frozen:
            q["value"] = value
            self.reshape()

    def set_device_parameter(self, p):
        self.store(self.tracks[p["track_index"]]["devices"][p["device_index"]]["params"][p["parameter_index"]], p["value"])
        return {}

    def record(self, d, path):
        rows = [dict(parameter_index=j, parameter_id=q["name"], name=q["name"], value=q["value"], min=q["min"],
                     max=q["max"], display=q["text"](q["value"]), is_enabled=q["enabled"]) for j, q in enumerate(d["params"])]
        out = dict(device_path=path, target_id=f"d{path}", name=d["name"], parameters=rows, can_have_chains="chains" in d)
        if "chains" in d:                             # Live leaves the return chains out of this one
            chains = [c for c in d["chains"] if c["kind"] == "chains"]
            out["chains"] = [dict(chain_index=i, name=c["name"], target_id=f"c{i}",
                                  devices=[self.record(x, path + [i, n]) for n, x in enumerate(c["devices"])])
                             for i, c in enumerate(chains)]
        return out

    def get_device_chain(self, p):
        return dict(target_id="t", devices=[self.record(d, [i]) for i, d in enumerate(self.place(p)["devices"])])

    def set_device_parameter_value(self, p):
        q = self.device(p)["params"][p["parameter_index"]]
        if p["parameter_id"] != q["name"] or p["device_id"] != f"d{p['device_path']}" or p["target_id"] != "t":
            raise ValueError("Target identity changed; read the target again")
        if not q["enabled"]:
            raise ValueError("Parameter is disabled")
        if "display_value" in p:                      # same failures as Live 12.4
            if q["name"] == "Feedback":
                raise ValueError("Display value cannot be resolved without ambiguity")
            if q["name"] == "Oct":
                raise ValueError("Readback mismatch for value")
            if q["choices"]:
                if p["display_value"] not in q["choices"]:
                    raise ValueError("Quantized display value is missing or ambiguous")
                return self.set_device_parameter_value(
                    dict({k: v for k, v in p.items() if k != "display_value"}, value=q["choices"].index(p["display_value"])))
            hits = [v / 1000 for v in range(1001) if q["text"](v / 1000) == p["display_value"]]
            if not hits:
                raise ValueError("Display value is out of range")
            p = dict(p, value=hits[0])
        self.store(q, p["value"])
        return dict(value=q["value"], display=q["text"](q["value"]))

    def get_mixer_state(self, p):
        t = self.place(p)
        pan = round(abs(t["pan"]) * 50)
        level = t["volume"]
        return dict(target_id="t", name=t["name"], mute=t["mute"], solo=t["solo"],
                    volume=dict(value=level, db=level, silence=level is None, display=f"{level} dB"),
                    panning=dict(value=t["pan"], display=f"{pan}{'L' if t['pan'] < 0 else 'R'}" if pan else "C"),
                    sends=[dict(send_index=i, value=v, display=f"{v:.2f}") for i, v in enumerate(t["sends"])])

    def set_track_mixer(self, p):
        t = self.place(p)
        self.log.append(("mixer", {k: v for k, v in p.items() if k not in ("track_type", "track_index", "target_id")}))
        for key, name in (("volume_db", "volume"), ("volume", "volume"), ("panning", "pan"), ("mute", "mute"), ("solo", "solo")):
            if key in p and not self.frozen:
                t[name] = None if p[key] == "silence" else p[key]
        for i, v in p.get("sends", {}).items():
            t["sends"][int(i)] = v
        return {}

    def create_midi_track(self, p):
        self.tracks.append(self.track("MIDI"))
        return dict(index=len(self.tracks) - 1, name="MIDI")

    create_audio_track = create_midi_track

    def set_track_name(self, p):
        self.tracks[p["track_index"]]["name"] = p["name"]
        return {}

    def get_browser_items_at_path(self, p):
        return dict(items=[dict(name=n, uri=u, is_loadable=True) for n, u in BROWSER[p["path"]] if p["path"] != "plugins"])

    def search_browser(self, p):
        rows = [dict(name=n, uri=u, is_loadable=True) for n, u in BROWSER[p["category"]] if p["query"].lower() in n.lower()]
        return dict(results=rows, truncated=False)

    def load_browser_item(self, p):
        self.log.append(("load", p["item_uri"]))
        name = next(n for rows in BROWSER.values() for n, u in rows if u == p["item_uri"])
        if not self.frozen:
            self.tracks[p["track_index"]]["devices"].append(dict(name=name, params=[param("Device On", 1.0)]))
        return {}

    def create_clip(self, p):
        self.tracks[p["track_index"]]["clips"][p["clip_index"]] = dict(length=p["length"], notes=[], name="")
        return {}

    def clip(self, p):
        return self.tracks[p["track_index"]]["clips"][p["clip_index"]]

    def set_clip_name(self, p):
        self.clip(p)["name"] = p["name"]
        return {}

    def add_notes_to_clip(self, p):
        if not self.frozen:
            self.clip(p)["notes"] += p["notes"]
        return {}

    def get_clip_notes(self, p):
        return dict(notes=self.clip(p)["notes"])

    # socket
    def answer(self, message):
        command = message["type"]
        if command in NEW and self.version < "1.9" or not hasattr(self, command):
            return dict(status="error", message=f"Unknown command: {command}")
        try:
            return dict(status="success", result=getattr(self, command)(message["params"]))
        except Exception as e:
            return dict(status="error", message=str(e))

    def start(self):
        live = self

        class Handler(socketserver.BaseRequestHandler):
            def handle(self):
                data = b""
                while True:
                    chunk = self.request.recv(65536)
                    if not chunk:
                        return
                    data += chunk
                    try:
                        message = json.loads(data.decode())
                    except ValueError:
                        continue
                    data = b""
                    self.request.sendall(json.dumps(live.answer(message)).encode())

        self.server = socketserver.ThreadingTCPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        threading.Thread(target=self.server.serve_forever, kwargs=dict(poll_interval=0.02), daemon=True).start()
        return self.server.server_address[1]

    def stop(self):
        self.server.shutdown()
        self.server.server_close()
