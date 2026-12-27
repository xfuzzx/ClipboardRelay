import http.client
import queue
import ssl
import unittest
import uuid
from pathlib import Path

from core import History, Pairing
from server import Relay
from tls_setup import ensure_tls


class TLSTests(unittest.TestCase):
    def test_https_with_local_ca(self):
        directory = Path.cwd() / (".test-tls-" + uuid.uuid4().hex)
        directory.mkdir()
        def cleanup():
            for name in ("ca.pem", "ca-key.pem", "ClipboardRelay-CA.cer", "relay.pem", "relay-key.pem"):
                (directory / name).unlink(missing_ok=True)
                (directory / (name + ".tmp")).unlink(missing_ok=True)
            directory.rmdir()
        self.addCleanup(cleanup)
        cert, key, public = ensure_tls("127.0.0.1", directory)
        self.assertTrue(public.is_file())
        relay = Relay(History(), Pairing(), queue.Queue())
        relay.start("127.0.0.1", 0, cert, key)
        try:
            context = ssl.create_default_context(cafile=str(directory / "ca.pem"))
            client = http.client.HTTPSConnection("127.0.0.1", relay.httpd.server_port,
                                                  context=context, timeout=5)
            client.request("GET", "/")
            self.assertEqual(client.getresponse().status, 200)
            client.close()
        finally:
            relay.stop()
