"""check the original browser host and origin after loopback port forwarding."""
from http.client import HTTPConnection
from pathlib import Path
import os
import signal
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]


def post(port, host, origin):
    conn = HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        conn.request("POST", "/studio", b"{}", {
            "Content-Type": "application/json",
            "Origin": "http://" + origin,
            "Host": host,
        })
        result = conn.getresponse()
        result.read()
        return result.status
    finally:
        conn.close()


with tempfile.TemporaryDirectory() as home:
    for enabled in (False, True):
        args = [root / "launch", "--port", "0"]
        if enabled:
            args.extend(["--tunnel-port", "18765"])
        server = subprocess.Popen(args, cwd=home, stdout=subprocess.PIPE,
                                  env=dict(os.environ, LILIPLI_HOME=home))
        try:
            port = int(server.stdout.readline().rsplit(b":", 1)[1])
            local = f"127.0.0.1:{port}"
            tunnel = "127.0.0.1:18765"
            assert post(port, local, local) == 200
            assert post(port, tunnel, tunnel) == (200 if enabled else 403)
            assert post(port, tunnel, local) == 403
            assert post(port, local, tunnel) == 403
            for other in ("other.invalid:18765", "127.0.0.1:18766"):
                assert post(port, other, other) == 403
        finally:
            server.send_signal(signal.SIGINT)
            assert server.wait(timeout=8) == 0
print("direct and tunneled origins checked with forwarding off and on")
