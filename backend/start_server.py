"""Helper to start the backend with a port check.

This script ensures that port 8000 is not already in use before
launching uvicorn.  It helps avoid the `[Errno 10048]` error
that you saw when multiple uvicorn instances were running.

Usage:
    python start_server.py   # same as invoking uvicorn directly

You can also modify the PORT variable or pass arguments through to
uvicorn by changing ``cmd`` below.
"""
import os
import socket
import subprocess
import sys
import shutil
import time
from pathlib import Path

# allow configuration via environment, default 8000
PORT = int(os.getenv("PORT", "8000"))
HOST = "127.0.0.1"


def is_port_open(host: str, port: int, timeout: float = 1.0) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(timeout)
        return s.connect_ex((host, port)) == 0


def start_local_mongod_if_needed():
    mongo_url = os.getenv("MONGO_URL", "mongodb://localhost:27017")
    if "localhost:27017" not in mongo_url and "127.0.0.1:27017" not in mongo_url:
        return

    if is_port_open("127.0.0.1", 27017):
        return

    db_dir = Path(__file__).resolve().parents[1] / "data" / "db"
    if not db_dir.exists():
        print(f"MongoDB local data dir not found at {db_dir}, cannot start mongod automatically.")
        return

    mongod_exe = shutil.which("mongod")
    if not mongod_exe:
        print("mongod executable not found on PATH; please install MongoDB or set MONGO_URL to a reachable database.")
        return

    cmd = [
        mongod_exe,
        "--dbpath",
        str(db_dir),
        "--bind_ip",
        "127.0.0.1",
        "--port",
        "27017",
        "--quiet",
    ]

    creationflags = 0
    if os.name == "nt":
        creationflags = 0x08000000  # CREATE_NO_WINDOW

    print(f"Démarrage automatique de mongod local avec dbpath={db_dir}")
    try:
        subprocess.Popen(
            cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=creationflags,
        )
    except Exception as exc:
        print(f"Impossible de démarrer mongod automatiquement : {exc}")
        return

    for _ in range(10):
        if is_port_open("127.0.0.1", 27017, timeout=0.5):
            print("mongod a démarré avec succès.")
            return
        time.sleep(0.5)

    print("mongod n'a pas répondu sur le port 27017 après tentative de démarrage.")

# helper that returns a free port (starting at start_port, up to max_port)
def find_free_port(start_port: int = 8000, max_port: int = 8100) -> int:
    for p in range(start_port, max_port + 1):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if s.connect_ex((HOST, p)) != 0:
                return p
    raise RuntimeError(f"no free port found in range {start_port}-{max_port}")

# determine actual port to use
free_port = find_free_port(PORT)
if free_port != PORT:
    print(f"port {PORT} is in use, falling back to {free_port}")
    PORT = free_port

# attempt a local MongoDB startup when the app is launched through this helper
start_local_mongod_if_needed()

# if frontend lives next door, adjust its .env to point to correct port
frontend_env = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "frontend", ".env"))
if os.path.exists(frontend_env):
    try:
        with open(frontend_env, "r+") as f:
            text = f.read()
            new_line = f"BACKEND_URL=http://{HOST}:{PORT}"
            if "BACKEND_URL" in text:
                import re
                text = re.sub(r"BACKEND_URL=.*", new_line, text)
            else:
                text += "\n" + new_line
            f.seek(0)
            f.write(text)
            f.truncate()
        print(f"Updated frontend .env with BACKEND_URL to http://{HOST}:{PORT}")
    except Exception as exc:
        print(f"Warning: failed to update frontend .env: {exc}")

cmd = [
    sys.executable,
    "-m",
    "uvicorn",
    "app.main:app",
    "--port",
    str(PORT),
]
if os.name != "nt":
    cmd.insert(-2, "--reload")

print("Starting backend server with:\n    " + " ".join(cmd))
try:
    process = subprocess.Popen(cmd)
    process.wait()
except KeyboardInterrupt:
    print("KeyboardInterrupt reçu — arrêt propre du serveur backend.")
    if process.poll() is None:
        print("Arrêt du processus uvicorn...")
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            print("Le processus uvicorn ne répond pas à terminate, kill en cours...")
            process.kill()
            process.wait()
    sys.exit(0)
