import io
import shutil
import subprocess
import unittest
from pathlib import Path

import qrcode


@unittest.skipUnless(shutil.which("node"), "Node is optional for QR decoder tests")
class QRTests(unittest.TestCase):
    def test_pc_code_decodes(self):
        qr = qrcode.QRCode(version=5, error_correction=qrcode.constants.ERROR_CORRECT_L, mask_pattern=0)
        url = "http://192.168.1.20:8765/#pin=12345678"
        qr.add_data(qrcode.util.QRData(url, mode=qrcode.util.MODE_8BIT_BYTE))
        qr.make(fit=False)
        image = qr.make_image().convert("RGBA")
        script = """
        const fs=require('fs'), vm=require('vm');
        vm.runInThisContext(fs.readFileSync('web/qr.js','utf8'));
        const data=fs.readFileSync(0), width=Math.sqrt(data.length/4);
        process.stdout.write(decodeRelayQR({width,height:width,data}) || '');
        """
        result = subprocess.run(["node", "-e", script], input=image.tobytes(),
                                capture_output=True, check=True, cwd=Path(__file__).resolve().parents[1])
        self.assertEqual(result.stdout.decode(), url)
