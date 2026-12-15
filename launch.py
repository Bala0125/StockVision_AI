"""Start the StockVision AI app and open it in the default web browser.

Used by run.bat / run.sh (after they have prepared the virtual environment), but it can
also be run directly:  python launch.py
"""
from __future__ import annotations

import os
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def free_port(start: int = 8501, tries: int = 50) -> int:
    """First free TCP port at or after ``start``."""
    for port in range(start, start + tries):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if s.connect_ex(("127.0.0.1", port)) != 0:
                return port
    raise RuntimeError("No free port found between 8501 and 8550.")


def open_when_ready(url: str, timeout: float = 120.0) -> None:
    """Poll Streamlit's health endpoint, then open the browser."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url + "/_stcore/health", timeout=2) as r:
                if r.status == 200:
                    print(f"\n  StockVision AI is running at {url}\n  (close this window or press Ctrl+C to stop)\n", flush=True)
                    if not os.environ.get("STOCKVISION_NO_BROWSER"):
                        webbrowser.open(url)
                    return
        except Exception:
            time.sleep(0.7)
    print(f"The app did not start within {timeout:.0f} s. Check the messages above.")


def main() -> int:
    port = free_port()
    url = f"http://localhost:{port}"
    cmd = [
        sys.executable, "-m", "streamlit", "run", str(ROOT / "app.py"),
        "--server.headless", "true", "--server.port", str(port),
        "--browser.gatherUsageStats", "false",
    ]
    print("Starting StockVision AI ... (first start can take ~20 seconds)", flush=True)
    threading.Thread(target=open_when_ready, args=(url,), daemon=True).start()
    proc = subprocess.Popen(cmd, cwd=str(ROOT))
    try:
        return proc.wait()
    except KeyboardInterrupt:
        proc.terminate()
        return 0


if __name__ == "__main__":
    sys.exit(main())
