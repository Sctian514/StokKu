"""Run StokKu using the Windows development tools in this workspace."""

import os
import socket
import subprocess
import sys
import tempfile
from pathlib import Path

import environ

ROOT = Path(__file__).resolve().parents[1]
BIN = ROOT / ".venv/pg-tools/node_modules/@embedded-postgres/windows-x64/native/bin"
STATE = Path(os.environ["LOCALAPPDATA"]) / "StokKu" / "dev"
DATA = STATE / "postgres"


def manage(*args: str, **kwargs) -> None:
    subprocess.run([sys.executable, "manage.py", *args], cwd=ROOT, check=True, **kwargs)


def main() -> None:
    if not (BIN / "initdb.exe").is_file():
        sys.exit("PostgreSQL lokal proyek belum tersedia. Gunakan petunjuk Docker di README.")
    environ.Env.read_env(ROOT / ".env")
    os.environ.update(POSTGRES_HOST="127.0.0.1", POSTGRES_PORT="55473",
                      DJANGO_SETTINGS_MODULE="config.settings.dev")
    STATE.mkdir(parents=True, exist_ok=True)
    ctl = [str(BIN / "pg_ctl.exe"), "-D", str(DATA)]
    if not (DATA / "PG_VERSION").exists():
        with tempfile.NamedTemporaryFile(dir=STATE, delete=False) as pw:
            pw.write(os.environ["POSTGRES_PASSWORD"].encode())
        try:
            subprocess.run([BIN / "initdb.exe", "-D", DATA, "-U", os.environ["POSTGRES_USER"],
                            "--pwfile", pw.name, "-A", "scram-sha-256", "--locale=C", "-E", "UTF8"], check=True)
        finally:
            Path(pw.name).unlink(missing_ok=True)
    if subprocess.run([*ctl, "status"], stdout=subprocess.DEVNULL).returncode:
        subprocess.run([*ctl, "-l", STATE / "postgres.log", "-o", "-h 127.0.0.1 -p 55473", "-w", "start"], check=True)
    import psycopg
    from psycopg import sql

    with psycopg.connect(host="127.0.0.1", port=55473, user=os.environ["POSTGRES_USER"],
                         password=os.environ["POSTGRES_PASSWORD"], dbname="postgres", autocommit=True) as db:
        name = os.environ["POSTGRES_DB"]
        if not db.execute("SELECT 1 FROM pg_database WHERE datname = %s", [name]).fetchone():
            db.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    manage("migrate", "--noinput")
    with (STATE / "akun-demo.txt").open("a", encoding="utf-8") as output:
        manage("seed_demo", stdout=output)
    print(f"Akun demo: {STATE / 'akun-demo.txt'}", flush=True)
    with socket.socket() as probe:
        if probe.connect_ex(("127.0.0.1", 8000)) == 0:
            sys.exit("Port 8000 sedang dipakai. Periksa http://127.0.0.1:8000/login/")
    manage("runserver", "127.0.0.1:8000", "--noreload")


if __name__ == "__main__":
    main()
