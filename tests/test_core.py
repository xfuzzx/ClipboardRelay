import time
import unittest
from core import History, Pairing
from server import allowed_ip


class HistoryTests(unittest.TestCase):
    def test_ring_search_and_clear(self):
        h = History(2)
        h.add("Alpha")
        h.add("Beta")
        self.assertIsNone(h.add("Beta"))
        h.add("Gamma")
        self.assertEqual([x.text for x in h.search()], ["Gamma", "Beta"])
        self.assertEqual([x.text for x in h.search("BE")], ["Beta"])
        h.clear()
        self.assertEqual(h.search(), [])


class PairTests(unittest.TestCase):
    def test_pair_rotate_revoke(self):
        p = Pairing()
        pin = p.code()
        token = p.pair(pin)
        self.assertTrue(p.valid(token))
        p.pause(True)
        self.assertFalse(p.valid(token))
        self.assertIsNone(p.pair(p.code()))
        p.pause(False)
        self.assertFalse(p.valid(token))

    def test_expiry_and_limit(self):
        p = Pairing()
        for _ in range(10):
            self.assertIsNone(p.pair("wrong"))
        self.assertIsNone(p.pair(p.pin))
        p.code()
        p.expires = time.monotonic() - 1
        self.assertIsNone(p.pair(p.pin))

    def test_private_addresses(self):
        for ip in ("127.0.0.1", "192.168.1.2", "100.100.1.2"):
            self.assertTrue(allowed_ip(ip))
        for ip in ("0.0.0.0", "8.8.8.8", "::"):
            self.assertFalse(allowed_ip(ip))
