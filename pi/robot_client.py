"""Helpers for the robot's own code to talk to camera_server.py.

    from robot_client import syrup_done, snapshot

    ... robot finishes drawing ...
    syrup_done()                     # displays take the photo and show the topping guide
    jpeg = snapshot()                # the robot can also grab a photo itself (e.g. for the ILC loop)

Standard library only. Run it directly to send one "syrup done" signal:

    python3 pi/robot_client.py [http://localhost:8000]
"""
import json
import sys
import urllib.request

DEFAULT_URL = "http://localhost:8000"


def syrup_done(base=DEFAULT_URL, timeout=3.0):
    """Tell every connected display that the syrup is finished. Returns the signal count."""
    req = urllib.request.Request(base.rstrip("/") + "/api/syrup-done", data=b"", method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)["syrup_done"]


def snapshot(base=DEFAULT_URL, timeout=5.0):
    """One fresh JPEG (bytes) from the overhead camera."""
    with urllib.request.urlopen(base.rstrip("/") + "/api/snapshot.jpg", timeout=timeout) as r:
        return r.read()


if __name__ == "__main__":
    url = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_URL
    try:
        print("syrup done signal #%d sent" % syrup_done(url))
    except OSError as e:                     # URLError, connection refused, timeout
        sys.exit(f"Could not reach the camera server at {url} ({getattr(e, 'reason', e)}).\n"
                 "This script is a client: start the camera server first, e.g. "
                 "python3 pi/camera_server.py --camera file,\n"
                 "or give the address of the computer it runs on, e.g. "
                 "python3 pi/robot_client.py http://raspberrypi.local:8000")
