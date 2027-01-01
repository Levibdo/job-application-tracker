"""Real HTTP smoke, independent disposable directory; never touches the default DB."""
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from urllib.request import Request, build_opener, ProxyHandler
from urllib.error import HTTPError, URLError

class LoopbackTest(unittest.TestCase):
    def test_cli_and_real_http(self):
        with tempfile.TemporaryDirectory() as d:
            db=Path(d)/"demo.sqlite3"
            command=[sys.executable,"-m","tracker","--db",str(db)]
            subprocess.run([*command,"init"],check=True,capture_output=True,timeout=10)
            with socket.socket() as s:
                s.bind(("127.0.0.1",0)); port=s.getsockname()[1]
            base=f"http://127.0.0.1:{port}"
            opener=build_opener(ProxyHandler({}))
            with subprocess.Popen([*command,"serve","--port",str(port)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL) as proc:
                try:
                    for _ in range(100):
                        if proc.poll() is not None: self.fail("CLI exited")
                        try:
                            with opener.open(base+"/health",timeout=1) as r:
                                self.assertEqual(json.load(r),{"status":"ok"}); break
                        except (URLError,TimeoutError): time.sleep(.05)
                    else: self.fail("Server did not start")
                    with opener.open(base+"/api/session",timeout=2) as r: token=json.load(r)["csrf_token"]
                    req=Request(base+"/api/opportunities",data=b'{"company":"Synthetic CLI","title":"Demo Role"}',headers={"Content-Type":"application/json","Origin":base,"X-CSRF-Token":token})
                    with opener.open(req,timeout=2) as r: self.assertEqual(r.status,201)
                    with self.assertRaises(HTTPError) as cm: opener.open(Request(base+"/health",headers={"Host":"example.invalid"}),timeout=2)
                    self.assertEqual(cm.exception.code,403)
                finally:
                    proc.terminate()
                    try: proc.wait(timeout=5)
                    except subprocess.TimeoutExpired: proc.kill(); proc.wait(timeout=5)
