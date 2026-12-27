import os
from pathlib import Path
import tempfile
import unittest

from preferences import NETBIRD_MODE, Preferences


class PreferenceTests(unittest.TestCase):
    def setUp(self):
        fd, name = tempfile.mkstemp(dir=Path(__file__).parent, suffix=".json")
        os.close(fd)
        self.path = Path(name)
        self.addCleanup(self.path.unlink, missing_ok=True)
        self.addCleanup(self.path.with_suffix(".tmp").unlink, missing_ok=True)

    def test_lan_and_netbird_roundtrip(self):
        prefs = Preferences(self.path)
        prefs.save("lan", "192.168.50.20")
        self.assertEqual(Preferences(self.path).selected_host("fallback"), "192.168.50.20")
        prefs.save("netbird", "100.64.0.2")
        self.assertEqual(Preferences(self.path).selected_host("fallback"), NETBIRD_MODE)
        self.assertEqual(Preferences(self.path).default["address"], "100.64.0.2")
        prefs.save()
        self.assertEqual(Preferences(self.path).selected_host("fallback"), "fallback")

    def test_invalid_settings_are_ignored(self):
        self.path.write_text('{"mode":"lan","address":"0.0.0.0"}', encoding="utf-8")
        self.assertIsNone(Preferences(self.path).default)
        with self.assertRaises(ValueError):
            Preferences(self.path).save("lan", "0.0.0.0")
