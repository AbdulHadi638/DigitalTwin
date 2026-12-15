"""One-command launcher for the whole digital twin (Windows / macOS / Linux).

    python launch.py                 start everything, then plug in / power the ESP32
    python launch.py --gateway       ...and also run the USB-serial gateway (ESP32 on USB, no Wi-Fi)
    python launch.py --gateway COM5  ...with an explicit port
    python launch.py --replay        ...and also start the replay device (demo without hardware)
    python launch.py --reset         wipe generated data and re-import the real captures first

Starts, in order: MQTT broker (Mosquitto if installed, else Aedes) -> IPFS Kubo (if installed)
-> Hardhat chain -> contract deployment -> FastAPI backend -> Node.js dashboard -> browser.
Ctrl+C stops everything.
"""
from __future__ import annotations

import argparse
import os
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LOGS = ROOT / "logs"
LOGS.mkdir(exist_ok=True)
IS_WIN = os.name == "nt"
COLORS = {"broker": "35", "ipfs": "36", "chain": "33", "deploy": "33", "backend": "34", "dashboard": "32",
          "gateway": "96", "replay": "92", "launcher": "97"}
procs: list[tuple[str, subprocess.Popen]] = []
if IS_WIN:
    os.system("")  # enable ANSI colours in the Windows console


def say(name, text):
    print(f"\033[{COLORS.get(name, '37')}m[{name:9}]\033[0m {text}", flush=True)


def port_open(port, host="127.0.0.1"):
    with socket.socket() as s:
        s.settimeout(0.4)
        return s.connect_ex((host, port)) == 0


def wait_port(port, name, timeout=90):
    t = time.time()
    while time.time() - t < timeout:
        if port_open(port):
            return True
        time.sleep(0.5)
    say("launcher", f"\033[31m{name} did not open port {port} within {timeout}s - see logs/{name}.log\033[0m")
    return False


def npx():
    return "npx.cmd" if IS_WIN else "npx"


def start(name, cmd, quiet=False, cwd=ROOT):
    log = open(LOGS / f"{name}.log", "w", encoding="utf-8", errors="replace")
    flags = subprocess.CREATE_NEW_PROCESS_GROUP if IS_WIN else 0
    p = subprocess.Popen(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                         encoding="utf-8", errors="replace", creationflags=flags, env={**os.environ, "PYTHONUNBUFFERED": "1"})
    procs.append((name, p))

    def pump():
        for line in p.stdout:
            log.write(line)
            log.flush()
            if not quiet or any(k in line.lower() for k in ("error", "warn", "fail", "listening", "deployed")):
                say(name, line.rstrip())
    threading.Thread(target=pump, daemon=True).start()
    return p


def stop_all(*_):
    say("launcher", "stopping all services ...")
    for name, p in reversed(procs):
        if p.poll() is None:
            try:
                if IS_WIN:
                    subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True)
                else:
                    p.terminate()
            except Exception:
                pass
    sys.exit(0)


def ensure_venv():
    """Re-run this script with the project's .venv interpreter if it was started with another Python."""
    vpy = ROOT / ".venv" / ("Scripts/python.exe" if IS_WIN else "bin/python")
    if vpy.exists() and Path(sys.prefix).resolve() != (ROOT / ".venv").resolve():
        sys.exit(subprocess.call([str(vpy), str(ROOT / "launch.py"), *sys.argv[1:]]))


def main():
    ensure_venv()
    ap = argparse.ArgumentParser()
    ap.add_argument("--gateway", nargs="?", const="auto", help="start USB serial gateway (optional COM port)")
    ap.add_argument("--replay", action="store_true", help="start the replay device (virtual ESP32)")
    ap.add_argument("--reset", action="store_true", help="wipe generated data and re-import the captures")
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args()
    signal.signal(signal.SIGINT, stop_all)

    if not (ROOT / "node_modules").exists():
        say("launcher", "node_modules missing - run:  npm install"); sys.exit(1)
    if not (ROOT / ".env").exists():
        shutil.copy(ROOT / ".env.example", ROOT / ".env")
        say("launcher", "created .env from .env.example")
    py = sys.executable
    if a.reset:
        subprocess.run([py, "-c", "from backend.bootstrap import reset; reset()"], cwd=ROOT)
        (ROOT / "data" / "readings.csv").unlink(missing_ok=True)
        say("launcher", "generated data wiped - the backend will re-import the real captures")

    # 1. MQTT broker
    mosq = shutil.which("mosquitto") or next((p for p in [r"C:\Program Files\mosquitto\mosquitto.exe"] if Path(p).exists()), None)
    if port_open(1883):
        say("broker", "an MQTT broker is already running on :1883 - using it")
    elif mosq:
        start("broker", [mosq, "-c", str(ROOT / "config" / "mosquitto.conf"), "-v"], quiet=True)
        say("broker", f"Mosquitto started ({mosq})")
    else:
        start("broker", ["node", "broker/broker.js"])
    wait_port(1883, "broker", 20)

    # 2. IPFS (optional)
    if port_open(5001):
        say("ipfs", "IPFS Kubo API already running on :5001")
    elif shutil.which("ipfs"):
        start("ipfs", ["ipfs", "daemon", "--init"], quiet=True)
        say("ipfs", "IPFS Kubo daemon starting ...")
    else:
        say("ipfs", "Kubo not installed - archives use the local content-addressed store with identical CIDs (see README)")

    # 3. blockchain + deployment
    if not port_open(8545):
        start("chain", [npx(), "hardhat", "node"], quiet=True)
        if not wait_port(8545, "chain", 90):
            stop_all()
    else:
        say("chain", "a chain is already running on :8545 - using it")
    r = subprocess.run([npx(), "hardhat", "run", "scripts/deploy.cjs", "--network", "localhost"], cwd=ROOT,
                       capture_output=True, text=True, shell=False)
    for line in (r.stdout + r.stderr).splitlines():
        say("deploy", line)
    if r.returncode != 0:
        say("launcher", "\033[31mcontract deployment failed\033[0m"); stop_all()

    # 4. backend
    start("backend", [py, "-m", "uvicorn", "backend.app:app", "--host", "127.0.0.1", "--port", "8000", "--log-level", "warning"])
    if not wait_port(8000, "backend", 60):
        stop_all()

    # 5. dashboard
    start("dashboard", ["node", "dashboard/server.js"])
    wait_port(3000, "dashboard", 30)

    if a.gateway:
        start("gateway", [py, "-m", "gateway.serial_gateway"] + ([] if a.gateway == "auto" else ["--port", a.gateway]))
    if a.replay:
        time.sleep(2)
        start("replay", [py, "-m", "tools.replay_device", "--loop"], quiet=True)

    say("launcher", "\033[1mAll services up.  Dashboard -> http://127.0.0.1:3000   (API docs -> http://127.0.0.1:8000/docs)\033[0m")
    say("launcher", "Press Ctrl+C to stop everything.")
    if not a.no_browser:
        webbrowser.open("http://127.0.0.1:3000")
    while True:
        time.sleep(1)
        for name, p in procs:
            if p.poll() is not None and name in ("backend", "chain", "dashboard"):
                say("launcher", f"\033[31m{name} exited (code {p.returncode}) - see logs/{name}.log\033[0m")
                procs.remove((name, p))


if __name__ == "__main__":
    main()
