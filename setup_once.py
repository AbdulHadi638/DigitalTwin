"""One-time setup (run once after unzipping):   py -3.11 setup_once.py

  1. npm install                (Hardhat, Aedes broker, Express dashboard, Chart.js)
  2. python venv  .venv         + pip install -r requirements.txt
  3. compile + test the Solidity contract (npx hardhat test)
  4. run the Python test-suite  (pytest)
"""
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
WIN = os.name == "nt"
VPY = ROOT / ".venv" / ("Scripts/python.exe" if WIN else "bin/python")


def run(title, cmd):
    print(f"\n=== {title} ===\n$ {' '.join(map(str, cmd))}", flush=True)
    r = subprocess.run(cmd, cwd=ROOT)
    if r.returncode != 0:
        print(f"\n!!! step failed: {title}. Fix the error above and run setup_once.py again.")
        sys.exit(1)


if sys.version_info < (3, 10):
    sys.exit("Python 3.10+ required (3.11 recommended): py -3.11 setup_once.py")
run("1/4 Node.js packages", ["npm.cmd" if WIN else "npm", "install", "--no-audit", "--no-fund"])
if not VPY.exists():
    run("2/4 Python virtual environment", [sys.executable, "-m", "venv", ".venv"])
run("2/4 Python packages", [str(VPY), "-m", "pip", "install", "-r", "requirements.txt"])
run("3/4 Smart contract compile + tests", ["npx.cmd" if WIN else "npx", "hardhat", "test"])
run("4/4 Python tests", [str(VPY), "-m", "pytest", "-q"])
print("\nSetup complete.  Start everything with:\n   .venv\Scripts\python launch.py --gateway      (ESP32 on USB)\n"
      "   .venv\Scripts\python launch.py --replay       (demo without hardware)")
