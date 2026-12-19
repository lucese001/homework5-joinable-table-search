"""Exercise the real browser on an isolated copy: never votes in the source queue.

Windows/Edge smoke check, no extra packages. The source server need not be running.
"""
import argparse
import base64
from contextlib import closing
import json
from pathlib import Path
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
from urllib.request import urlopen

import websocket


def run(queue, output):
    edge = Path("C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe")
    if not edge.is_file():
        raise FileNotFoundError(edge)
    output.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory(prefix="mentor-ui-") as temp:
        temp = Path(temp)
        copied = temp / "simulation.sqlite"
        with closing(sqlite3.connect(f"file:{queue.resolve().as_posix()}?mode=ro", uri=True)) as source:
            with closing(sqlite3.connect(copied)) as target:
                source.backup(target)
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        url = f"http://127.0.0.1:{port}"
        startup = subprocess.STARTUPINFO()
        startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        server = subprocess.Popen([sys.executable, "-m", "demo.human_review", "--queue", str(copied),
            "--port", str(port)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, startupinfo=startup)
        browser = None
        ws = None
        try:
            for _ in range(100):
                try:
                    with urlopen(url, timeout=1): break
                except OSError: time.sleep(.1)
            else: raise RuntimeError("Simulation server did not start")
            profile = temp / "edge"
            browser = subprocess.Popen([str(edge), "--headless=new", "--disable-gpu", "--no-first-run",
                "--no-default-browser-check", "--remote-debugging-port=0", f"--user-data-dir={profile}",
                "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, startupinfo=startup)
            active = profile / "DevToolsActivePort"
            for _ in range(100):
                if active.exists(): break
                time.sleep(.1)
            debug_port = active.read_text().splitlines()[0]
            with urlopen(f"http://127.0.0.1:{debug_port}/json/list") as response:
                target = next(t for t in json.load(response) if t["type"] == "page")
            ws = websocket.create_connection(target["webSocketDebuggerUrl"], suppress_origin=True, timeout=20)
            counter = 0
            def cdp(method, params=None):
                nonlocal counter
                counter += 1
                ws.send(json.dumps({"id": counter, "method": method, "params": params or {}}))
                while True:
                    message = json.loads(ws.recv())
                    if message.get("id") == counter:
                        if "error" in message: raise RuntimeError(message["error"])
                        return message.get("result", {})
            def js(expression):
                result = cdp("Runtime.evaluate", {"expression": expression, "returnByValue": True, "awaitPromise": True})
                if "exceptionDetails" in result: raise RuntimeError(result["exceptionDetails"])
                return result["result"].get("value")
            def wait(expression):
                for _ in range(300):
                    if js(expression): return
                    time.sleep(.1)
                (output / "failure.png").write_bytes(base64.b64decode(cdp("Page.captureScreenshot", {"format": "png"})["data"]))
                raise AssertionError(expression + ": " + str(js("document.body.innerText")))
            cdp("Emulation.setDeviceMetricsOverride", {"width": 1440, "height": 1100, "deviceScaleFactor": 1, "mobile": False})
            cdp("Page.navigate", {"url": url})
            wait("document.querySelector('#annotator') !== null")
            assert js("document.querySelector('#yes').disabled")
            js("document.querySelector('#annotator').value='Luca';document.querySelector('#annotator').dispatchEvent(new Event('change'))")
            wait("document.querySelectorAll('article').length===2 && !document.querySelector('#yes').disabled")
            before = js("document.querySelector('#progress').textContent")
            pair = js("pair.task_id")
            assert js("document.querySelectorAll('.key').length > 2")
            (output / "desktop.png").write_bytes(base64.b64decode(cdp("Page.captureScreenshot", {"format": "png"})["data"]))
            js("document.querySelector('article button').click()")
            wait("document.querySelector('dialog').open && document.querySelector('#table-page table') !== null")
            assert js("document.querySelectorAll('dialog[open]').length === 1")
            js("document.querySelector('#close').click()")
            js("document.querySelector('#yes').click();document.querySelector('#yes').click()")
            wait(f"pair !== null && pair.task_id !== {json.dumps(pair)} && !document.querySelector('#yes').disabled")
            with closing(sqlite3.connect(copied)) as db:
                assert db.execute("SELECT count(*) FROM judgments").fetchone()[0] == 1
            after = js("document.querySelector('#progress').textContent")
            cdp("Page.reload")
            wait("document.querySelectorAll('article').length===2 && !document.querySelector('#yes').disabled")
            assert js("document.querySelector('#progress').textContent") == after
            # A failing evidence request must disable both votes and offer a reload.
            js("window.fetch=async()=>new Response(JSON.stringify({message:'Errore simulato'}),{status:503,headers:{'Content-Type':'application/json'}});document.querySelector('#retry').click()")
            wait("document.querySelector('#yes').disabled && !document.querySelector('#retry').hidden")
            assert js("document.querySelector('#no').disabled")
            cdp("Page.reload")
            wait("document.querySelectorAll('article').length===2 && !document.querySelector('#yes').disabled")
            cdp("Emulation.setDeviceMetricsOverride", {"width": 390, "height": 844, "deviceScaleFactor": 1, "mobile": True})
            (output / "mobile.png").write_bytes(base64.b64decode(cdp("Page.captureScreenshot", {"format": "png"})["data"]))
            report = {"browser": cdp("Browser.getVersion")["product"], "status": "passed",
                "isolated_queue": True, "simulated_votes": 1, "before": before, "after": after,
                "checks": ["two_columns", "highlighted_keys", "internal_table", "duplicate_click",
                    "persistent_resume", "failed_load_blocks_votes", "desktop_and_mobile_render"]}
            (output / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
            print(json.dumps(report))
            cdp("Browser.close")
        finally:
            if ws: ws.close()
            if browser:
                try: browser.wait(timeout=10)
                except subprocess.TimeoutExpired: browser.terminate(); browser.wait(timeout=10)
            server.terminate()
            server.wait(timeout=10)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--queue", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    run(args.queue, args.output)
