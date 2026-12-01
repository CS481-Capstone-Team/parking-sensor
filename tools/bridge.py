# Forwards the Pico's posts from USB to the local server.
# Usage: mpremote run main.py | python tools/bridge.py
# Lines starting with PREFIX are posted; everything else is echoed as-is.

import sys
import urllib.error
import urllib.request

SERVER_URL = "http://localhost:3000/api/sensor-data"
PREFIX = "POST "  # must match BRIDGE_PREFIX in main.py
TIMEOUT_S = 2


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


try:
    for line in sys.stdin:
        line = line.rstrip("\r\n")
        if line.startswith(PREFIX):
            post(line[len(PREFIX):])
        else:
            print(line, flush=True)
except KeyboardInterrupt:
    pass
