"""End-to-end run of the page in headless Chromium: fake camera, position and orientation events.

Usage: python tests/browser.py [screenshot.png]. Needs chromium and node on PATH.
"""
import subprocess
import sys
import tempfile
from pathlib import Path

import support

srv, data = support.start()
profile = tempfile.mkdtemp()
chrome = subprocess.Popen(
    ["chromium", "--headless=new", "--remote-debugging-port=0", f"--user-data-dir={profile}",
     "--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream", "--no-first-run", "about:blank"],
    stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
try:
    for line in chrome.stderr:
        if line.startswith("DevTools listening on "):
            port = line.split(":")[2].split("/")[0]
            break
    result = subprocess.run(["node", str(Path(__file__).with_name("browser.js")), port,
                             f"http://localhost:{srv.server_port}", support.token(), *sys.argv[1:2]], timeout=90)
    for path in sorted((data / "inbox").glob("*.json")):
        print(path.read_text())
    sys.exit(result.returncode)
finally:
    chrome.terminate()
    srv.shutdown()
