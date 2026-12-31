"""Start the bundled app in one terminal using an isolated Python environment."""
from pathlib import Path
import argparse
import hashlib
import os
import subprocess
import sys
import venv

ROOT = Path(__file__).resolve().parent
BACKEND = ROOT / "backend"


def main():
    if sys.version_info < (3, 10):
        raise SystemExit("Use Python 3.10 or newer. This build was tested with Python 3.13.")
    if not (ROOT / "frontend" / "dist" / "index.html").is_file():
        raise SystemExit("Missing frontend build. Run npm ci and npm run build inside frontend first.")
    parser = argparse.ArgumentParser(description="Company AI with MySQL")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--seed", action="store_true", help="Index the fictional example documents.")
    mode.add_argument("--migrate-from", type=Path, metavar="V2_BACKEND",
                      help="Import a stopped v2 backend into a new MySQL installation.")
    args = parser.parse_args()
    env = BACKEND / ".venv"
    python = env / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if not python.exists():
        print("Creating a private environment in backend/.venv ...", flush=True)
        venv.EnvBuilder(with_pip=True).create(env)

    def run(*args):
        subprocess.run([str(python), *args], cwd=BACKEND, check=True)

    fingerprint = hashlib.sha256((BACKEND / "requirements.txt").read_bytes()).hexdigest()
    stamp = env / ".requirements-installed"
    if not stamp.exists() or stamp.read_text().strip() != fingerprint:
        print("Installing backend dependencies. First setup requires package downloads.", flush=True)
        run("-m", "pip", "install", "-r", "requirements.txt")
        stamp.write_text(fingerprint)
    run("setup_mysql.py")
    if args.migrate_from:
        run("migrate_v2.py", str(args.migrate_from.resolve()))
    run("setup_admin.py")
    if args.seed:
        run("seed_demo.py")
    port = str(int(os.getenv("PORT", "8000")))
    print(f"Once the server starts, open http://127.0.0.1:{port} in your browser.", flush=True)
    run("-m", "uvicorn", "main:app", "--host", "127.0.0.1", "--port", port)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
    except subprocess.CalledProcessError as err:
        raise SystemExit(err.returncode)
