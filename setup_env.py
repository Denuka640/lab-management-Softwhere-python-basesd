"""Automated Environment Setup Helper for Lab & Batch Timetable Management System.

Uses only the Python standard library so it can bootstrap a fresh host machine:
1. Verifies Python 3.10+
2. Creates/repairs a local virtual environment (.venv)
3. Installs dependencies from requirements.txt into .venv
4. Checks MySQL on 127.0.0.1:3306 and auto-starts XAMPP MySQL if found
5. Initializes lab_timetable_db, tables, and the default admin user
"""

import os
import socket
import subprocess
import sys
import time
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
VENV_DIR = BASE_DIR / ".venv"
VENV_PYTHON = VENV_DIR / "Scripts" / "python.exe" if os.name == "nt" else VENV_DIR / "bin" / "python"
REQ_FILE = BASE_DIR / "requirements.txt"

DB_HOST = os.getenv("DB_HOST", "127.0.0.1")
DB_PORT = int(os.getenv("DB_PORT", "3306"))


def step(msg: str) -> None:
    print(f"\n[SETUP] {msg}")


def ok(msg: str) -> None:
    print(f"  [OK] {msg}")


def warn(msg: str) -> None:
    print(f"  [WARN] {msg}")


def fail(msg: str, code: int = 1) -> None:
    print(f"  [ERROR] {msg}")
    sys.exit(code)


def check_python_version() -> None:
    step("Checking Python version (3.10+ required)...")
    if sys.version_info < (3, 10):
        fail(f"Python 3.10+ is required, but found {sys.version.split()[0]}.")
    ok(f"Python {sys.version.split()[0]} detected ({sys.executable}).")


def ensure_venv() -> None:
    step("Checking virtual environment (.venv)...")
    if not VENV_PYTHON.exists():
        print("  Creating .venv...")
        subprocess.check_call([sys.executable, "-m", "venv", str(VENV_DIR)])
        ok(f"Created virtual environment at {VENV_DIR}")
    else:
        ok(f"Virtual environment already exists at {VENV_DIR}")


def ensure_dependencies() -> None:
    step("Verifying Python packages in .venv...")
    check_cmd = [
        str(VENV_PYTHON),
        "-c",
        "import fastapi, uvicorn, pymysql, bcrypt, itsdangerous, jinja2, pydantic",
    ]
    if subprocess.call(check_cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) == 0:
        ok("All required packages are already installed in .venv.")
        return

    if not REQ_FILE.exists():
        fail(f"Missing {REQ_FILE}")

    print("  Installing packages from requirements.txt...")
    subprocess.check_call([str(VENV_PYTHON), "-m", "pip", "install", "--upgrade", "pip", "--quiet"])
    subprocess.check_call([str(VENV_PYTHON), "-m", "pip", "install", "-r", str(REQ_FILE)])
    ok("All dependencies installed successfully.")


def is_port_open(host: str, port: int, timeout: float = 1.5) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(timeout)
        return sock.connect_ex((host, port)) == 0


def find_xampp_mysqld() -> Path | None:
    candidates = [
        Path("C:/xampp/mysql/bin/mysqld.exe"),
        Path("D:/xampp/mysql/bin/mysqld.exe"),
        Path("E:/xampp/mysql/bin/mysqld.exe"),
    ]
    for path in candidates:
        if path.exists():
            return path
    return None


def ensure_mysql_running() -> None:
    step(f"Checking MySQL server on {DB_HOST}:{DB_PORT}...")
    if is_port_open(DB_HOST, DB_PORT):
        ok(f"MySQL is reachable at {DB_HOST}:{DB_PORT}.")
        return

    warn(f"MySQL is not responding on {DB_HOST}:{DB_PORT}. Attempting automatic startup...")

    if os.name == "nt":
        # Try Windows service first (if XAMPP MySQL was installed as a service)
        svc = subprocess.run(
            ["sc", "start", "mysql"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        if svc.returncode == 0:
            for _ in range(15):
                if is_port_open(DB_HOST, DB_PORT):
                    ok("Started Windows 'mysql' service.")
                    return
                time.sleep(1)

        mysqld = find_xampp_mysqld()
        if mysqld:
            my_ini = mysqld.parent / "my.ini"
            cmd = [str(mysqld)]
            if my_ini.exists():
                cmd.append(f"--defaults-file={my_ini}")
            print(f"  Launching {mysqld}...")
            creation_flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(
                subprocess, "CREATE_NEW_PROCESS_GROUP", 0
            )
            subprocess.Popen(
                cmd,
                cwd=str(mysqld.parent),
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=creation_flags,
            )
            for _ in range(15):
                if is_port_open(DB_HOST, DB_PORT):
                    ok("XAMPP MySQL started successfully.")
                    return
                time.sleep(1)

    fail(
        "Could not connect to or auto-start MySQL on 127.0.0.1:3306. "
        "Please install/open XAMPP Control Panel and start the MySQL module, then re-run setup."
    )


def initialize_database() -> None:
    step("Initializing database schema and default admin account...")
    subprocess.check_call(
        [str(VENV_PYTHON), "-c", "from database import init_database; init_database()"],
        cwd=str(BASE_DIR),
    )
    ok("Database 'lab_timetable_db', tables, and seed admin user are ready.")


def find_available_port(preferred: int = 8000) -> int:
    """Return the first TCP port on 127.0.0.1 that can be bound cleanly."""
    candidates = [preferred, *range(8001, 8020), 8080, 8081, 8090, 5000, 9000]
    seen: set[int] = set()
    for port in candidates:
        if port in seen:
            continue
        seen.add(port)
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            try:
                sock.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    return preferred


def main() -> None:
    if "--find-port" in sys.argv:
        print(find_available_port(8000))
        return

    print("============================================================")
    print("  LabSync - Automated Host Environment Setup")
    print("============================================================")
    check_python_version()
    ensure_venv()
    ensure_dependencies()
    ensure_mysql_running()
    initialize_database()
    print("\n============================================================")
    print("  Environment setup complete!")
    print("  Run start.bat or:")
    print(f"    {VENV_PYTHON} -m uvicorn main:app --host 127.0.0.1 --port 8000 --reload")
    print("============================================================")


if __name__ == "__main__":
    main()
