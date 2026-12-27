import unittest
from pathlib import Path
import uuid
from core import Pairing


class DeviceTests(unittest.TestCase):
    def device_path(self):
        directory = Path.cwd() / (".test-devices-" + uuid.uuid4().hex)
        directory.mkdir()
        path = directory / "devices.json"
        def cleanup():
            path.unlink(missing_ok=True)
            path.with_suffix(".tmp").unlink(missing_ok=True)
            (directory / "login.json").unlink(missing_ok=True)
            (directory / "login.tmp").unlink(missing_ok=True)
            directory.rmdir()
        self.addCleanup(cleanup)
        return path

    def test_remember_restart_and_revoke(self):
        path = self.device_path()
        first = Pairing(store=path)
        token = first.pair(first.code(), remember=True, name="Android")
        self.assertTrue(first.valid(token))
        self.assertNotIn(token, path.read_text(encoding="utf-8"))
        second = Pairing(store=path)
        self.assertTrue(second.valid(token))
        device = second.list_devices()[0]
        self.assertEqual(device["name"], "Android")
        second.revoke(device["id"])
        self.assertFalse(second.valid(token))
        self.assertFalse(Pairing(store=path).valid(token))

    def test_pause_revokes_remembered_devices(self):
        path = self.device_path()
        pairing = Pairing(store=path)
        token = pairing.pair(pairing.code(), remember=True)
        pairing.pause(True)
        self.assertFalse(Pairing(store=path).valid(token))

    def test_password_login_and_rotation(self):
        path = self.device_path()
        pairing = Pairing(store=path)
        password = "a long test password"
        pairing.set_password(password)
        self.assertNotIn(password, path.with_name("login.json").read_text(encoding="utf-8"))
        restarted = Pairing(store=path)
        self.assertIsNone(restarted.login("wrong"))
        token = restarted.login(password, remember=True, name="Phone")
        self.assertTrue(Pairing(store=path).valid(token))
        restarted.set_password("another long password")
        self.assertFalse(restarted.valid(token))
        self.assertIsNone(restarted.login(password))

    def test_login_throttle(self):
        pairing = Pairing(store=self.device_path())
        pairing.set_password("a long test password")
        for _ in range(5):
            self.assertIsNone(pairing.login("wrong"))
        self.assertIsNone(pairing.login("a long test password"))

    def test_password_minimum(self):
        pairing = Pairing(store=self.device_path())
        with self.assertRaises(ValueError):
            pairing.set_password("1234567")
        pairing.set_password("12345678")
        self.assertIsNotNone(pairing.login("12345678"))
