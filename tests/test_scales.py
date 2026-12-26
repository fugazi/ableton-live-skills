"""The measured scales are valid, and every labelled point converts to itself."""
import json
import sys
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent / "skills" / "ableton-live"
sys.path.insert(0, str(SKILL / "scripts"))
sys.dont_write_bytecode = True
import live  # noqa: E402


class Scales(unittest.TestCase):
    def test_files(self):
        files = sorted((SKILL / "assets" / "scales").rglob("*.json"))
        self.assertTrue(files)
        for file in files:
            scale = json.loads(file.read_text(encoding="utf-8"))
            for entry in scale["params"]:
                positions = [x for x, _ in entry["points"]]
                with self.subTest(device=scale["device"], parameter=entry["name"]):
                    self.assertEqual(positions, sorted(positions))
                    if "class" not in scale:              # plugins go from 0 to 1; Live's devices have their own limits
                        self.assertTrue(0 <= positions[0] and positions[-1] <= 1)
                    for _, label in entry["points"]:
                        self.assertEqual(live.to_display(entry, live.to_raw(entry, label)).lower(), label.lower())

    def test_units(self):
        self.assertEqual(live.quantity("1.2 kHz"), (1200, "hz"))
        self.assertEqual(live.quantity("0.3 s"), (300, "ms"))
        self.assertEqual(live.quantity("-3 dB"), (-3, "db"))
        self.assertEqual(live.quantity(".3"), (0.3, ""))
        self.assertEqual(live.quantity("4.00 : 1"), live.quantity("4:1"))
        self.assertIsNone(live.quantity("Repro"))

    def test_sends(self):
        self.assertEqual([round(live.send_value(x), 3) for x in ("-12", "0", "-24 dB", "off")], [0.7, 1.0, 0.4, 0.0])


if __name__ == "__main__":
    unittest.main()
