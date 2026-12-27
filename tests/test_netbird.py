import http.client
import ipaddress
import queue
import unittest

from core import History, Pairing
from netbird import parse_status
from server import Relay


class NetBirdTests(unittest.TestCase):
    def test_status_requires_connected_management_and_address(self):
        status = "Management: Connected to https://api.netbird.io\nNetBird IP: 100.64.0.2/16\n"
        self.assertEqual(str(parse_status(status)), "100.64.0.2/16")
        self.assertIsNone(parse_status(status.replace("Connected", "Disconnected")))
        self.assertIsNone(parse_status("Daemon status: NeedsLogin"))
        self.assertIsNone(parse_status(status.replace("100.64.0.2/16", "127.0.0.1/8")))

    def test_peer_network_restricts_requests(self):
        relay = Relay(History(), Pairing(), queue.Queue())
        relay.start("127.0.0.2", 0, peer_network=ipaddress.ip_network("127.0.0.2/32"))
        try:
            client = http.client.HTTPConnection("127.0.0.2", relay.httpd.server_port, timeout=5)
            client.request("GET", "/")
            self.assertEqual(client.getresponse().status, 403)
            client.close()
        finally:
            relay.stop()
