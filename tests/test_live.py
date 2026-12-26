"""Runs live.py as an agent would, as a command, against a simulated Live."""
import json
import os
import socket
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from fake_live import FakeLive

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

    def test_newer_features_explain_the_requirement(self):
        self.fails("1.9 or later", "mix", "Kick")
        self.fails("1.9 or later", "find", "Echo", "--category", "audio_effects")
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

    def test_raw(self):
        self.assertEqual(json.loads(self.ok("raw", "get_session_info"))["tempo"], 120)
        self.fails("Unknown command", "raw", "nope")


del Case, Shared                      # only the two versions run

if __name__ == "__main__":
    unittest.main()
