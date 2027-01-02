"""Runs live.py as an agent would, as a command, against a simulated Live."""
import gzip
import json
import os
import socket
import struct
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

from fake_live import FakeLive, param, rack

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "skills" / "ableton-live" / "scripts" / "live.py"


class Case(unittest.TestCase):
    version = "1.9.0"

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        self.live = FakeLive(self.version)
        self.port = self.live.start()
        self.addCleanup(self.live.stop)

    def run_live(self, *args, stdin=None):
        env = dict(os.environ, ABLETON_LIVE_PORT=str(self.port), ABLETON_LIVE_SKILL_HOME=str(self.home),
                   PYTHONDONTWRITEBYTECODE="1")
        env.pop("PYTHONIOENCODING", None)
        return subprocess.run([sys.executable, str(SCRIPT), *args], env=env, input=stdin, timeout=60,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8")

    def ok(self, *args, **kw):
        r = self.run_live(*args, **kw)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def fails(self, text, *args, **kw):
        r = self.run_live(*args, **kw)
        self.assertNotEqual(r.returncode, 0, r.stdout)
        self.assertNotIn("Traceback", r.stderr)
        self.assertIn(text, r.stderr)

    def value(self, track, device, name):
        return next(p["value"] for p in track["devices"][device]["params"] if p["name"] == name)

    def undo_files(self):
        return list((self.home / "undo").glob("*.json"))


def envelope(target, *points, event="FloatEvent"):
    rows = "".join(f'<{event} Id="{i}" Time="{t}" Value="{v}" />' for i, (t, v) in enumerate(points))
    return (f'<AutomationEnvelope Id="0"><EnvelopeTarget><PointeeId Value="{target}" /></EnvelopeTarget>'
            f"<Automation><Events>{rows}</Events></Automation></AutomationEnvelope>")


def saved_set(signature=((-63072000, 201),), tempo=((-63072000, 120),), main="MainTrack"):
    """The parts of an .als that matter here, with the structure Live 12.4 writes."""
    goal = lambda n: f'<AutomationTarget Id="{n}"><LockEnvelope Value="0" /></AutomationTarget>'
    start = -63072000
    chord = "".join([
        envelope(1, (start, 1), (128, 1), (128, 0.5), (256, 0)), envelope(2, (start, 0.1), (16, 1)),
        envelope(3, (start, 500), (130, 750)), envelope(4, (start, 58), (64, 72)),
        envelope(5, (start, 0.25), (8, 0.5)), envelope(6, (start, "true"), (4, "false"), event="BoolEvent"),
        envelope(99, (start, 0), (4, 1))])        # 99 points to nothing
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<Ableton MajorVersion="5"><LiveSet><Tracks>
<MidiTrack Id="1"><Name><EffectiveName Value="1 Chord" /></Name>
<AutomationEnvelopes><Envelopes>{chord}</Envelopes></AutomationEnvelopes>
<DeviceChain><Mixer><Volume>{goal(1)}</Volume><Sends><TrackSendHolder Id="0"><Send /></TrackSendHolder>
<TrackSendHolder Id="1"><Send>{goal(2)}</Send></TrackSendHolder></Sends></Mixer>
<DeviceChain><Devices>
<OriginalSimpler Id="0"><UserName Value="Dub Chord" /><Filter><Slot><Value><SimplerFilter><Freq>{goal(3)}</Freq>
</SimplerFilter></Value></Slot></Filter></OriginalSimpler>
<InstrumentGroupDevice Id="1"><On>{goal(6)}</On><UserName Value="" /><MacroControls.2>{goal(4)}</MacroControls.2>
<MacroDisplayNames.2 Value="Echo Strength" /></InstrumentGroupDevice>
<PluginDevice Id="2"><UserName Value="" /><PluginDesc><Vst3PluginInfo Id="0"><Name Value="Old Echo" /></Vst3PluginInfo>
</PluginDesc><ParameterList><PluginFloatParameter Id="0"><ParameterName Value="Mix" /><ParameterValue>{goal(5)}
</ParameterValue></PluginFloatParameter></ParameterList></PluginDevice>
</Devices></DeviceChain></DeviceChain></MidiTrack>
<ReturnTrack Id="2"><Name><EffectiveName Value="A-Reverb" /></Name>
<AutomationEnvelopes><Envelopes /></AutomationEnvelopes></ReturnTrack></Tracks>
<{main}><AutomationEnvelopes><Envelopes>{envelope(7, *signature, event="EnumEvent")}{envelope(8, *tempo)}
</Envelopes></AutomationEnvelopes><DeviceChain><Mixer><TimeSignature>{goal(7)}</TimeSignature>
<Tempo>{goal(8)}</Tempo></Mixer></DeviceChain></{main}></LiveSet></Ableton>"""


class SavedAutomation(Case):
    """Reads a file: it must work with Live closed and never touch the file."""

    def setUp(self):
        super().setUp()
        self.live.stop()

    def read(self, *args, **kw):
        path = self.home / "My Set.als"
        path.write_bytes(gzip.compress(saved_set(**kw).encode("utf-8")))
        before = path.read_bytes()
        out = self.ok("automation", str(path), *args)
        self.assertEqual(path.read_bytes(), before)
        return out

    def test_names_places_and_values(self):
        out = self.read()
        for text in ("120 BPM",
                     "1 Chord › Mixer › Volume\n    start 0.0 dB → bar 33 (1:04) 0.0 dB → bar 33 (1:04) -6.0 dB → bar 65 (2:08) -inf dB",
                     "1 Chord › Mixer › Send B\n    start -20.0 dB → bar 5 (0:08) 0.0 dB",
                     "Dub Chord › Filter/SimplerFilter/Freq\n    start 500 → bar 33.5 (1:05) 750",
                     "InstrumentGroupDevice › Echo Strength\n    start 58 → bar 17 (0:32) 72",
                     "InstrumentGroupDevice › On\n    start on → bar 2 (0:02) off",
                     "Old Echo › Mix\n    start 0.25 → bar 3 (0:04) 0.5"):
            self.assertIn(text, out)
        self.assertNotIn("Tempo", out)             # present in every set, without movement

    def test_track_filter(self):
        self.assertIn("Dub Chord", self.read("--track", "chord"))
        self.assertIn("No Arrangement automation on tracks with 'reverb'", self.read("--track", "reverb"))

    def test_other_meters_and_older_sets(self):
        self.assertIn("bar 22.33 (0:32) 72", self.read(signature=[(-63072000, 302)]))            # 6/8: 3 beats per bar
        self.assertIn("bar 17 (0:32) 72", self.read(main="MasterTrack"))

    def test_changes_of_meter_or_tempo(self):
        out = self.read(signature=[(-63072000, 201), (64, 200)])
        self.assertIn("beat 64 (0:32) 72", out)
        out = self.read(tempo=[(-63072000, 120), (64, 140)])
        self.assertIn("bar 17 72", out)
        self.assertIn("Main › Mixer › Tempo", out)

    def test_unreadable_files(self):
        path = self.home / "bad.als"
        good = gzip.compress(saved_set().encode("utf-8"))
        for data in (b"", b"not a set", gzip.compress(b"<broken"), gzip.compress(b"<Other />"), good[:len(good) // 2]):
            path.write_bytes(data)
            self.fails("not a readable Live set", "automation", str(path))
        self.fails("ERROR", "automation", str(self.home / "missing.als"))


class Shared(Case):
    """Must behave the same on both Remote Script versions."""

    def bus(self, name):
        return self.value(self.live.tracks[1], 0, name)

    def test_status_and_map(self):
        self.assertIn(self.version, self.ok("status"))
        out = self.ok("map")
        self.assertIn("2 Drum Bus", out)
        self.assertIn("A-Reverb", out)
        self.assertEqual(len(json.loads(self.ok("map", "--json"))["tracks"]), 3)

    def test_set_in_real_units_and_undo(self):
        self.ok("set", "drum bus", "ssl", "Ratio=4:1", "Thresh=-6 dB")
        self.assertAlmostEqual(self.bus("Ratio"), 0.5)
        self.assertAlmostEqual(self.bus("Thresh"), 0.3)
        self.assertIn("4:1", self.ok("params", "drum bus", "ssl"))
        self.ok("undo")
        self.assertEqual((self.bus("Ratio"), self.bus("Thresh")), (0.0, 1.0))
        self.fails("Nothing to undo", "undo")

    def test_nudge_moves_before_setting(self):
        self.ok("set", "drum bus", "ssl", "Ratio=4:1", "Thresh=-6 dB", "--nudge")
        self.assertEqual(self.live.log, [("Ratio", 0.0), ("Ratio", 0.5), ("Thresh", 0.28), ("Thresh", 0.3)])

    def test_dry_run_writes_nothing(self):
        self.assertIn("dry run", self.ok("set", "drum bus", "ssl", "Ratio=4:1", "--dry-run"))
        self.assertEqual((self.live.log, self.undo_files()), ([], []))

    def test_one_invalid_value_cancels_all(self):
        self.fails("is not valid", "set", "drum bus", "ssl", "Thresh=0 dB", "Ratio=9:1")
        self.fails("accepts 0 to 1", "set", "drum bus", "ssl", "--raw", "Thresh=2")
        self.fails("Missing '='", "set", "drum bus", "ssl", "Thresh")
        self.assertEqual((self.live.log, self.undo_files()), ([], []))

    def test_write_that_does_not_stick_is_reported(self):
        self.live.frozen = True
        self.fails("did not take the requested value", "set", "drum bus", "ssl", "Thresh=3 dB")

    def test_undo_refuses_when_the_set_changed(self):
        self.ok("set", "drum bus", "ssl", "Ratio=4:1")
        self.live.tracks[1]["name"] = "Other"
        self.live.log.clear()
        self.fails("The set changed", "undo")
        self.assertEqual(self.live.log, [])

    def test_backup_diff_restore(self):
        file = str(self.home / "copy.json")
        self.ok("backup", file)
        self.fails("already exists", "backup", file)
        self.ok("set", "drum bus", "ssl", "Ratio=10:1")
        self.assertIn("1 changes", self.ok("diff", file))
        self.ok("restore", file)
        self.assertEqual(self.bus("Ratio"), 0.0)
        self.assertIn("0 changes", self.ok("diff", file))

    def test_restore_to_another_track(self):
        """A chain travels to another set, where its track has another name and another place."""
        file = str(self.home / "copy.json")
        self.ok("set", "drum bus", "ssl", "Ratio=4:1", "Thresh=-6 dB")
        self.ok("backup", file)
        bus = self.live.tracks.pop(1)
        new = dict(bus, name="Drums", devices=[dict(d, params=[dict(q) for q in d["params"]]) for d in bus["devices"]])
        self.live.tracks.append(new)
        for p, v in zip(new["devices"][0]["params"][1:], (0.0, 1.0)):
            p["value"] = v
        values = lambda: [round(p["value"], 4) for p in new["devices"][0]["params"]]
        self.live.log.clear()
        self.assertIn("2 parameters to restore", self.ok("restore", file, "--track", "2 Drum Bus", "--to", "Drums", "--dry-run"))
        self.assertEqual(self.live.log, [])
        new["volume"] = -3
        out = self.ok("restore", file, "--track", "2 Drum Bus", "--to", "Drums")
        self.assertEqual(values(), [1.0, 0.5, 0.3])
        self.assertIn("Drums › Mixer › Volume: 0.0 dB → -3.0 dB", out)
        self.assertIn("do not travel in a backup", out)
        self.assertEqual({q[0] for q in self.live.log}, {"Ratio", "Thresh"})           # nothing else was touched
        self.ok("undo")
        self.assertEqual(values(), [1.0, 0.0, 1.0])

    def test_restore_to_a_track_that_is_not_ready(self):
        file = str(self.home / "copy.json")
        self.ok("backup", file)
        self.live.log.clear()
        self.fails("needs the same devices", "restore", file, "--track", "2 Drum Bus", "--to", "Pad")
        self.fails("needs the same devices", "restore", file, "--track", "2 Drum Bus", "--to", "Kick")
        self.fails("--to needs --track", "restore", file, "--to", "Pad")
        self.fails("matches nothing", "restore", file, "--track", "Nobody", "--to", "Pad")
        self.assertEqual(self.live.log, [])

    def test_clips(self):
        song = str(self.home / "song.wav")
        rate, seconds = 1000, 16                                               # 32 beats at 120 BPM
        data = bytes(rate * seconds * 2)
        head = b"fmt " + struct.pack("<IHHIIHH", 16, 1, 1, rate, rate * 2, 2, 16) + b"data" + struct.pack("<I", len(data))
        Path(song).write_bytes(b"RIFF" + struct.pack("<I", 4 + len(head) + len(data)) + b"WAVE" + head + data)
        clip, tracks = self.live.audio, self.live.tracks
        tracks[0]["session"] = [clip("Song", 0, 32, file_path=song, warping=True, loop_end=32.0)]
        tracks[0]["arrangement"] = [clip("Song", 0, 32, file_path=song)]
        self.assertIn("\n1 with Warp on", self.ok("clips"))
        tracks[0]["session"][0]["warping"] = False
        tracks[0]["session"][0].update(loop_end=16.0)
        del tracks[0]["session"][0]["start_time"], tracks[0]["session"][0]["end_time"]
        self.assertIn("\nNothing to check\n", self.ok("clips"))
        tracks[0]["session"][0].update(warping=True, loop_end=32.0)
        tracks[1]["arrangement"] = [clip("Loop", 40 + 4 * n, 44 + 4 * n, looping=True, warping=True) for n in range(3)]
        tracks[2]["arrangement"] = [clip("Song", 64, 93.0063, file_path=song, loop_start=0.5, loop_end=15.003),
                                    clip("Lost", 0, 8, file_path=str(self.home / "gone.wav"))]
        out = self.ok("clips")
        for text in ("slot 0               Song  · Warp on\n", "1.1.1 – 9.1.1        Song\n",
                     "11.1.1 – 14.1.1      Loop ×3  · Warp on  · Loop on\n",
                     "17.1.1 – 24.2.1+     Song  ← starts 0.500 s into the file  ← ends 0.997 s before the file does\n",
                     "Lost  ← file not found", "ends at 24.2.1+; no clip at 9.1.1 – 11.1.1, 14.1.1 – 17.1.1",
                     "\n2 to check, unless they were cut on purpose; 2 with Warp on: right for a loop, not for a whole song; "
                     "2 empty places in the Arrangement\n", "cannot be read: look at Start"):
            self.assertIn(text, out)
        tracks[2]["mute"] = True
        self.assertIn("ends at 14.1.1; no clip at 9.1.1 – 11.1.1 (muted", self.ok("clips"))
        out = self.ok("clips", "--track", "kick")
        self.assertNotIn("Loop", out)
        self.assertNotIn("Arrangement:", out)
        self.assertEqual(self.live.log, [])

    def test_clips_after_a_wrong_warp(self):
        """As Live 12.4 left a file of 40 s: 64 beats with Warp, and the same length when Warp was switched off."""
        markers = [dict(beat_time=0.0, sample_time=0.0), dict(beat_time=64.0, sample_time=40.0), dict(beat_time=64.03125, sample_time=40.01953125)]
        song = self.live.audio("Song", 0, 64, looping=True, warping=True, loop_end=64.0, warp_markers=markers)
        del song["start_time"], song["end_time"]
        self.live.tracks[0]["session"] = [song]
        out = self.ok("clips")
        self.assertIn("Song  · Warp on, plays at 125.0 % of its speed  · Loop on\n", out)
        self.assertNotIn("to check", out)
        song.update(looping=False, warping=False, loop_end=40.0)
        self.assertIn("Song  ← a new copy to the Arrangement would end 8.000 s early\n1 to check", self.ok("clips"))
        song["length"] = 80.0
        self.assertIn("Song\nNothing to check", self.ok("clips"))

    def test_diff_sees_devices_and_tracks(self):
        file = str(self.home / "copy.json")
        self.ok("backup", file)
        self.live.tracks[1]["devices"].insert(0, dict(name="Utility", params=[param("Device On", 1.0)]))
        self.live.main["devices"].append(dict(name="Limiter", params=[param("Device On", 1.0)]))
        self.live.tracks.append(self.live.track("New"))
        out = self.ok("diff", file)
        for text in ("2 Drum Bus › Utility: device added or moved, now at position 0", "Main › Limiter: device added",
                     "New: track added", "3 changes; 3 parameters in the backup are not in the same place"):
            self.assertIn(text, out)
        out = self.ok("diff", file, "--track", "main")
        self.assertIn("Limiter", out)
        self.assertNotIn("Drum Bus", out)
        self.live.tracks[1]["devices"].clear()
        self.assertIn("UADx SSL G Bus Compressor: device removed", self.ok("diff", file))
        out = self.ok("restore", file)
        self.assertIn("Not restored", out)
        self.assertEqual(self.live.log, [])

    def test_diff_sees_the_mixer(self):
        file = str(self.home / "copy.json")
        self.ok("backup", file)
        self.live.main["volume"] = -4.3
        self.live.tracks[0].update(volume=None, pan=-0.2, mute=True, sends=[0.0, 0.7])
        self.live.tracks[2]["volume"] = -30
        out = self.ok("diff", file)
        for text in ("Main › Mixer › Volume: 0.0 dB → -4.3 dB", "Kick › Mixer › Volume: 0.0 dB → -inf dB",
                     "Kick › Mixer › Pan: C → 10L", "Kick › Mixer › Mute: off → on",
                     "Kick › Mixer › Send B-Delay: -inf dB → -12.0 dB", "Pad › Mixer › Volume: 0.0 dB → under -18 dB",
                     "6 changes"):
            self.assertIn(text, out)

    def test_backups_without_mixer_data(self):
        file = self.home / "copy.json"
        self.ok("backup", str(file))
        old = json.loads(file.read_text(encoding="utf-8"))
        for t in old["tracks"] + old["return_tracks"] + [old["master_track"]]:
            for key in ("volume", "panning", "sends", "mute", "solo"):
                t.pop(key, None)
        file.write_text(json.dumps(old), encoding="utf-8")
        self.live.main["volume"] = -3
        self.assertIn("0 changes", self.ok("diff", str(file)))

    def test_track_named_like_the_main_track(self):
        self.live.main["devices"].append(dict(name="Limiter", params=[param("Device On", 1.0)]))
        self.live.tracks[0]["name"] = "MASTER"
        self.fails("is ambiguous", "params", "master", "limiter")
        self.assertIn("Device On", self.ok("params", "main", "limiter")) if self.version >= "1.9" else None
        self.live.tracks[0]["name"] = "Main"
        self.fails("track 0", "params", "main", "limiter")

    def test_names(self):
        self.fails("is ambiguous", "params", "d", "0")         # Drum Bus, Pad and B-Delay
        self.fails("matches nothing", "params", "strings", "0")
        self.fails("No track with index 9", "params", "9", "0")

    def test_build_a_track(self):
        self.ok("new-track", "Dub Stab")
        self.assertIn("Drift", self.ok("load", "Dub Stab", "drift"))
        self.assertIn("Drift › Echo", self.ok("load", "Dub Stab", "Echo", "--category", "audio_effects"))
        notes = json.dumps([dict(pitch=53, start_time=i + 0.5, duration=0.25, velocity=90) for i in range(16)])
        self.assertIn("16 beats, 16 notes", self.ok("clip", "Dub Stab", "0", "--bars", "4", "--notes", "-", stdin=notes))
        self.fails("already has a clip", "clip", "Dub Stab", "0", "--bars", "4")
        self.assertEqual(len(self.live.tracks[3]["clips"][0]["notes"]), 16)

    def test_clip_checks_notes_before_creating(self):
        late = json.dumps([dict(pitch=60, start_time=4, duration=1)])
        self.fails("outside the clip", "clip", "Kick", "0", "--bars", "1", "--notes", "-", stdin=late)
        self.fails("not valid JSON", "clip", "Kick", "0", "--bars", "1", "--notes", "-", stdin="nope")
        self.fails("needs pitch", "clip", "Kick", "0", "--bars", "1", "--notes", "-", stdin='[{"pitch": 60}]')
        self.assertEqual(self.live.tracks[0]["clips"], {})

    def test_load_problems(self):
        self.fails("only loads devices on regular tracks", "load", "A-Reverb", "Echo")
        self.fails("Similar", "load", "Kick", "Ech")
        self.live.frozen = True
        self.fails("did not change", "load", "Kick", "Echo")

    def test_live_closed(self):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        self.fails("No connection on port", "status")


class Script17(Shared):
    version = "1.7.1"

    def test_inside_a_rack_it_can_only_look(self):
        self.live.tracks[0]["devices"].append(rack("Chain", [dict(name="Saturator", params=[param("Drive", 0.5)])]))
        self.assertIn("0/0/0 Saturator", self.ok("map", "--racks"))
        self.fails("inside a rack needs Remote Script 1.9", "params", "Kick", "Saturator")

    def test_newer_features_explain_the_requirement(self):
        self.fails("1.9 or later", "mix", "Kick")
        self.fails("1.9 or later", "find", "Echo", "--category", "audio_effects")
        self.fails("1.9 or later", "listen")
        self.fails("1.9 or later", "params", "A-Reverb", "Reverb")
        self.fails("No scale for", "set", "Pad", "Echo", "Feedback=45 %")
        self.fails("No single item", "load", "Kick", "Folder Synth")


class Script19(Shared):
    def pad(self, name):
        return self.value(self.live.tracks[2], 0, name)

    def test_values_as_live_shows_them(self):
        self.assertIn("30 %", self.ok("params", "Pad", "Echo"))
        self.ok("set", "Pad", "Echo", "L Time=250 ms")
        self.assertAlmostEqual(self.pad("L Time"), 0.25)

    def test_values_live_cannot_convert(self):
        self.ok("set", "Pad", "Echo", "Feedback=45 %", "Oct=-1")
        self.assertEqual(round(self.pad("Feedback") * 150), 45)
        self.assertEqual(self.pad("Oct"), -1)
        self.ok("undo")
        self.assertAlmostEqual(self.pad("Feedback"), 0.2)
        self.assertEqual(self.pad("Oct"), 0)

    def learned(self, name):
        return next(p for p in json.loads((self.home / "scales" / "echo.json").read_text(encoding="utf-8"))["params"]
                    if p["name"] == name)

    def test_learn_measures_and_restores(self):
        before = [p["value"] for p in self.live.tracks[2]["devices"][0]["params"]]
        self.assertIn("6 parameters", self.ok("learn", "Pad", "Echo"))
        self.assertEqual([p["value"] for p in self.live.tracks[2]["devices"][0]["params"]], before)
        self.assertEqual(self.undo_files(), [])
        self.assertEqual(self.learned("Feedback")["points"], [[0.0, "0 %"], [1.0, "150 %"]])
        self.assertEqual(self.learned("Mode")["points"], [[0, "Sync"], [1, "Time"], [2, "Off"]])
        self.assertEqual([x for _, x in self.learned("Release")["points"]], [".1", ".2", ".4", ".6", ".8", "1.2", "A"])
        self.assertGreater(len(self.learned("Freq")["points"]), 8)                       # a curve keeps its shape
        self.assertIn("20 Hz … 20000 Hz", self.ok("params", "Pad", "Echo", "--ranges"))
        self.live.log.clear()
        self.ok("set", "Pad", "Echo", "Feedback=45 %")
        self.assertEqual([name for name, _ in self.live.log], ["Feedback"])              # no search needed now
        self.live.tracks[2]["devices"][0]["name"] = "My favourite delay"                 # a preset or a rename
        self.assertIn("20 Hz … 20000 Hz", self.ok("params", "Pad", "favourite", "--ranges"))

    def test_learn_refuses_while_playing(self):
        self.live.playing = True
        self.fails("Stop playback", "learn", "Pad", "Echo")
        self.assertEqual(self.live.log, [])

    def test_curves_and_selectors(self):
        self.ok("set", "Pad", "Echo", "Freq=1000 Hz", "Mode=Off")
        self.assertAlmostEqual(self.pad("Freq"), 0.5663, places=2)
        self.assertEqual(self.pad("Mode"), 2)
        self.fails("Live rejects", "set", "Pad", "Echo", "Mode=Nope")

    def add(self, device):
        self.live.tracks[0]["devices"].append(device)
        return device["params"]

    def test_switch_that_moves_the_other_controls(self):
        self.add(self.live.sampler)
        value = lambda: {q["name"]: q["value"] for q in self.live.sampler["params"]}
        before = value()
        self.ok("set", "Kick", "Sampler", "Osc On=On", "Volume=-12 dB", "Decay=100 ms")
        self.assertEqual((value()["Volume"], value()["Decay"], value()["O Volume"]), (0.5, 0.1, 0.1))
        self.ok("undo")
        self.assertEqual(value(), before)
        self.assertIn("3 parameters", self.ok("learn", "Kick", "Sampler"))
        self.assertEqual(value(), before)

    def test_restore_when_positions_changed(self):
        self.add(self.live.sampler)
        value = lambda: {q["name"]: q["value"] for q in self.live.sampler["params"]}
        self.ok("set", "Kick", "Sampler", "Osc On=On", "Decay=100 ms")
        before = value()
        file = str(self.home / "copy.json")
        self.ok("backup", file)
        self.ok("set", "Kick", "Sampler", "O Volume=80 %", "Decay=900 ms")
        self.ok("set", "Kick", "Sampler", "Osc On=Off")
        self.assertIn("2 changes; 1 parameters in the backup are not in the same place", self.ok("diff", file))
        self.ok("restore", file)
        self.assertEqual(value(), before)

    def test_plugin_that_gives_live_no_units(self):
        mix = self.add(self.live.audio_unit)[1]
        self.assertIn("5.0 %", self.ok("params", "Kick", "Raum"))
        self.ok("set", "Kick", "Raum", "Mix=40 %")
        self.assertAlmostEqual(mix["value"], 0.4)
        self.fails("no units", "learn", "Kick", "Raum")
        self.live.audio_unit["name"] = "Unknown Plugin"
        self.fails("no units", "set", "Kick", "Unknown", "Mix=40 %")
        self.assertAlmostEqual(mix["value"], 0.4)

    def test_load_prefers_vst3(self):
        self.ok("load", "Kick", "Raum")
        self.assertIn(("load", "query:Plugins#VST3:NI:Raum"), self.live.log)
        self.assertIn("(VST)", self.ok("load", "Kick", "Old Echo"))

    def test_wrong_scale_does_not_decide(self):
        """A scale measured in another mode must not change what Live is asked for."""
        folder = self.home / "scales"
        folder.mkdir()
        (folder / "echo.json").write_text(json.dumps(dict(device="Echo", params=[
            dict(name="L Time", steps=0, points=[[0, "0 ms"], [1, "10 ms"]])])), encoding="utf-8")
        self.ok("set", "Pad", "Echo", "L Time=8 ms")
        self.assertAlmostEqual(self.pad("L Time"), 0.008)

    def test_return_device(self):
        self.ok("set", "A-Reverb", "Reverb", "Decay=2.5 s")
        self.assertIn("2.5 s", self.ok("params", "A-Reverb", "Reverb"))
        self.ok("undo")
        self.assertEqual(self.value(self.live.returns[0], 0, "Decay"), 0.5)

    def test_mixer(self):
        self.ok("mix", "Kick", "vol=-6", "pan=10L", "B=-12", "mute=on")
        t = self.live.tracks[0]
        self.assertEqual((t["volume"], t["pan"], t["mute"]), (-6, -0.2, True))
        self.assertAlmostEqual(t["sends"][1], 0.7)
        self.ok("undo")
        self.assertEqual((t["volume"], t["pan"], t["mute"], t["sends"]), (0, 0, False, [0, 0]))
        self.ok("mix", "main", "vol=-3")
        self.assertEqual(self.live.main["volume"], -3)

    def test_mixer_rejects_bad_values_before_writing(self):
        for text, value in (("-60 to 6 dB", "vol=9"), ("not a valid pan", "pan=80L"), ("on or off", "mute=yes"),
                            ("Sends accept", "A=3"), ("not a level", "vol=loud")):
            self.fails(text, "mix", "Kick", "pan=5R", value)
        self.ok("mix", "Kick", "vol=-6", "--dry-run")
        self.assertEqual((self.live.log, self.undo_files()), ([], []))

    def test_find_and_plugins(self):
        self.assertIn("query:AudioFx#Echo", self.ok("find", "echo", "--category", "audio_effects"))
        self.ok("load", "Kick", "Folder Synth")

    def add_racks(self):
        """A mastering rack: a gain, a rack inside with a limiter, and a return chain."""
        level = lambda v: f"{v * 24 - 12:.1f} dB"
        self.gain = dict(name="Gain", class_name="StereoGain", params=[param("Output", 0.5, level), param("Width", 0.5, enabled=False)])
        self.limiter = dict(name="Limiter", class_name="Limiter", params=[param("Input", 0.5, level)])
        self.echo = dict(name="Hidden Echo", params=[param("Mix", 0.5)])
        self.outer = rack("Master Chain", [self.gain, rack("Loud", [], [self.limiter])], returns=[[self.echo]])
        self.live.main["devices"] += [dict(name="Tuner", params=[param("Device On", 1.0)]), self.outer]

    def test_devices_inside_racks(self):
        self.add_racks()
        self.assertIn("1 Master Chain  (rack: Gain, Loud, Limiter, Hidden Echo)", self.ok("map"))
        self.assertIn("1/0/1/1/0 Limiter", self.ok("map", "--racks"))
        self.assertIn("1/0/0 Master Chain › Gain", self.ok("params", "main", "gain"))
        self.ok("set", "main", "limiter", "Input=3 dB")
        self.assertAlmostEqual(self.limiter["params"][0]["value"], 0.625)
        self.ok("set", "main", "1/0/0", "Output=-6 dB")
        self.assertAlmostEqual(self.gain["params"][0]["value"], 0.25)
        self.ok("undo")
        self.ok("undo")
        self.assertEqual((self.gain["params"][0]["value"], self.limiter["params"][0]["value"]), (0.5, 0.5))
        self.fails("move the macro", "set", "main", "gain", "Width=0.2")
        for wrong in ("1/0/9", "Hidden"):              # the return chain of a rack is out of reach
            self.fails("1/0/1/1/0:Limiter", "params", "main", wrong)

    def test_names_repeated_inside_racks(self):
        self.add_racks()
        self.live.main["devices"].append(dict(name="Limiter", params=[param("Input", 0.1)]))
        self.assertIn("2 Limiter", self.ok("params", "main", "limiter"))            # the outer one keeps its name
        self.live.main["devices"].pop()
        self.outer["chains"][0]["devices"].append(dict(name="Limiter", params=[param("Input", 0.1)]))
        self.fails("1/0/1/1/0:Master Chain › Loud › Limiter", "params", "main", "limiter")

    def test_backup_covers_racks(self):
        self.add_racks()
        file = str(self.home / "copy.json")
        self.ok("backup", file)
        self.limiter["params"][0]["value"], self.gain["params"][1]["value"], self.echo["params"][0]["value"] = 0.9, 0.9, 0.9
        self.outer["chains"][0]["volume"] = 0.7
        out = self.ok("diff", file)
        for text in ("Main › Master Chain › Loud › Limiter (1/0/1/1/0) › Input", "Main › Master Chain › Gain (1/0/0) › Width",
                     "Main › Master Chain › Hidden Echo (1/r0/0) › Mix", "chain Chain 1 › internal volume: 0.8500 → 0.7000", "4 changes"):
            self.assertIn(text, out)
        out = self.ok("restore", file)
        self.assertEqual([d["params"][0]["value"] for d in (self.limiter, self.gain, self.echo)], [0.5, 0.5, 0.9])
        self.assertEqual(self.gain["params"][1]["value"], 0.9)                       # it follows its macro
        self.assertIn("in a return chain of a rack", out)
        self.assertIn("internal volume", out)
        self.live.main["devices"].pop()
        self.assertIn("\n1 changes", self.ok("diff", file))                          # one line for the whole rack

    def test_restore_to_reaches_racks_and_the_main_track(self):
        self.add_racks()
        file = str(self.home / "copy.json")
        self.ok("backup", file)
        self.live.tracks[0]["devices"] = self.live.main["devices"]
        self.live.main["devices"] = []
        self.gain["params"][0]["value"], self.limiter["params"][0]["value"] = 0.9, 0.9
        for name in ("main", "master"):
            self.assertIn("2 parameters to restore", self.ok("restore", file, "--track", name, "--to", "Kick", "--dry-run"))
        self.ok("restore", file, "--track", "main", "--to", "Kick")
        self.assertEqual([d["params"][0]["value"] for d in (self.gain, self.limiter)], [0.5, 0.5])

    def test_undo_inside_a_rack_refuses_when_it_changed(self):
        self.add_racks()
        self.ok("set", "main", "gain", "Output=3 dB")
        self.outer["chains"][0]["devices"].insert(0, dict(name="Other", params=[param("Output", 0.5)]))
        self.live.log.clear()
        self.fails("The set changed", "undo")
        self.assertEqual(self.live.log, [])

    def test_learn_refuses_inside_a_rack(self):
        self.live.tracks[0]["devices"].append(rack("Chain", [self.live.audio_unit]))
        self.fails("outside the rack", "learn", "Kick", "Raum")

    def test_listen_plays_reads_and_stops(self):
        self.live.marker = 64.0
        out = self.ok("listen", "--bars", "0.5", "--at", "17")
        self.assertIn("Bars 17.0 to 17.", out)
        self.assertRegex(out, r"2 Drum Bus +0\.20 +0\.20 +0\.20 +0\.10")
        self.assertRegex(out, r"Main +0\.60")
        self.assertEqual((self.live.log, self.live.playing), (["play", "stop"], False))

    def test_listen_stops_in_the_wrong_place(self):
        self.fails("started at bar 1.0, not 17", "listen", "--at", "17")
        self.assertEqual((self.live.log, self.live.playing), (["play", "stop"], False))

    def test_listen_leaves_the_playback_of_others(self):
        self.live.playing, self.live.began = True, time.monotonic()
        self.fails("already playing", "listen", "--at", "1")
        self.assertIn("goes on", self.ok("listen", "--bars", "0.2"))
        self.assertEqual((self.live.log, self.live.playing), ([], True))

    @unittest.skipIf(os.name == "nt", "Windows ends a process without telling it")
    def test_listen_stops_when_interrupted(self):
        env = dict(os.environ, ABLETON_LIVE_PORT=str(self.port), ABLETON_LIVE_SKILL_HOME=str(self.home))
        p = subprocess.Popen([sys.executable, "-B", str(SCRIPT), "listen", "--bars", "60"], env=env,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8")
        for _ in range(100):
            if self.live.playing:
                break
            time.sleep(0.05)
        time.sleep(0.2)
        p.terminate()
        _, err = p.communicate(timeout=20)
        self.assertIn("interrupted", err)
        self.assertEqual((self.live.log, self.live.playing), (["play", "stop"], False))

    def test_listen_when_live_does_not_start(self):
        self.live.deaf = True
        self.fails("did not start", "listen", "--bars", "0.2")
        self.assertEqual(self.live.log, ["play"])

    def test_raw(self):
        self.assertEqual(json.loads(self.ok("raw", "get_session_info"))["tempo"], 120)
        self.fails("Unknown command", "raw", "nope")


del Case, Shared                      # only the two versions run

if __name__ == "__main__":
    unittest.main()
