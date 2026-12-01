# Runs main.py on the Pico and forwards its posts from USB to the local server.
# Usage, from the parking-sensor folder: python tools/bridge.py
# Lines starting with PREFIX are posted; everything else is echoed as-is.
# Starts mpremote itself, since PowerShell pipes hold the output back.

import os
import subprocess
import sys
import urllib.error
import urllib.request

SERVER_URL = "http://localhost:3000/api/sensor-data"
PREFIX = "POST "  # must match BRIDGE_PREFIX in main.py
TIMEOUT_S = 2
MAIN_PY = os.path.join(os.path.dirname(__file__), "..", "main.py")


def post(body):
    req = urllib.request.Request(
        SERVER_URL,
        data=body.encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_S) as r:
            print("bridge: posted", r.status, flush=True)
    except urllib.error.HTTPError as e:
        print("bridge: server said", e.code, flush=True)
    except (urllib.error.URLError, OSError) as e:
        print("bridge: post failed:", e, flush=True)


# -u: unbuffered, so each line arrives as soon as the Pico prints it
pico = subprocess.Popen(
    [sys.executable, "-u", "-m", "mpremote", "run", MAIN_PY],
    stdout=subprocess.PIPE,
    text=True,
    errors="replace",
)
try:
    for line in pico.stdout:
        line = line.rstrip("\r\n")
        if line.startswith(PREFIX):
            post(line[len(PREFIX):])
        else:
            print(line, flush=True)
except KeyboardInterrupt:
    pass
finally:
    pico.terminate()
