#!/home/ubuntu/auto/venv/bin/python3

"""
SAFEDB — Automated Database Backup Tool
by Amlan Das Karmakar

Backs up MySQL and MongoDB databases into .tar.zst archives
(Zstandard max compression) with configurable retention.

All configuration is loaded from a .env file.
See .env.example for available variables.

Run manually:
    ./venv/bin/python3 safedb.py

Cron (daily at 2 AM):
    0 2 * * * nice -n 10 ionice -c2 -n7 /path/to/safedb/venv/bin/python3 /path/to/safedb/safedb.py
"""

import os
import sys
import shutil
import subprocess
import tempfile
from pathlib import Path
from datetime import datetime, timedelta

from dotenv import load_dotenv

# =====================================================
# LOAD ENVIRONMENT
# =====================================================

# Look for .env in the same directory as this script
_SCRIPT_DIR = Path(__file__).resolve().parent
_ENV_FILE = _SCRIPT_DIR / ".env"

if not _ENV_FILE.is_file():
    print(
        f"[FATAL] .env file not found at {_ENV_FILE}\n"
        f"Copy .env.example to .env and fill in your values."
    )
    sys.exit(1)

load_dotenv(_ENV_FILE)

# =====================================================
# CONFIG (from .env)
# =====================================================

def _env(key, default=None, required=False):
    """Read an environment variable with optional default and validation."""
    value = os.getenv(key, default)
    if required and not value:
        print(f"[FATAL] Required environment variable '{key}' is not set in .env")
        sys.exit(1)
    return value


def _env_bool(key, default="true"):
    """Read an environment variable as a boolean (true/false)."""
    return _env(key, default).strip().lower() in ("true", "1", "yes")


def _env_int(key, default=None, required=False):
    """Read an environment variable as an integer."""
    raw = _env(key, default=str(default) if default is not None else None, required=required)
    try:
        return int(raw)
    except (TypeError, ValueError):
        print(f"[FATAL] Environment variable '{key}' must be an integer, got: '{raw}'")
        sys.exit(1)


# -- General --
BACKUP_PATH = _env("BACKUP_PATH", required=True)
BASE = Path(BACKUP_PATH).resolve()

# Safety: reject dangerous or shallow paths to prevent accidental deletions
_DANGEROUS_PATHS = {"/", "/bin", "/boot", "/dev", "/etc", "/home", "/lib",
                    "/lib64", "/opt", "/proc", "/root", "/run", "/sbin",
                    "/srv", "/sys", "/tmp", "/usr", "/var"}
if str(BASE) in _DANGEROUS_PATHS:
    print(f"[FATAL] BACKUP_PATH is set to a dangerous system directory: {BASE}")
    sys.exit(1)
if len(BASE.parts) < 3:
    print(
        f"[FATAL] BACKUP_PATH is too shallow ({BASE}). "
        f"Use a path at least 2 levels deep (e.g. /data/backups)."
    )
    sys.exit(1)

MYSQL_DIR = BASE / "mysql"
MONGO_DIR = BASE / "mongodb"
LOG_DIR = BASE / "logs"

RETENTION_DAYS = _env_int("RETENTION_DAYS", default=7)

# -- Feature toggles --
MYSQL_ENABLED = _env_bool("MYSQL_ENABLED", default="true")
MONGO_ENABLED = _env_bool("MONGO_ENABLED", default="true")

# -- MySQL (optional — falls back to system auth) --
MYSQL_USER = _env("MYSQL_USER")
MYSQL_PASS = _env("MYSQL_PASS")

# -- MongoDB --
MONGO_USER = _env("MONGO_USER")
MONGO_PASS = _env("MONGO_PASS")
MONGO_AUTH_DB = _env("MONGO_AUTH_DB", default="admin")
MONGO_HOST = _env("MONGO_HOST", default="127.0.0.1")
MONGO_PORT = _env_int("MONGO_PORT", default=27017)

MYSQL_IGNORE = {
    "mysql",
    "sys",
    "performance_schema",
    "information_schema"
}

MONGO_IGNORE = {
    "admin",
    "config",
    "local"
}

# =====================================================
# HELPERS
# =====================================================

def now():
    return datetime.now()


def stamp():
    return now().strftime("%Y-%m-%dT%H-%M")


def ensure_dirs():
    dirs = [LOG_DIR]
    if MYSQL_ENABLED:
        dirs.append(MYSQL_DIR)
    if MONGO_ENABLED:
        dirs.append(MONGO_DIR)
    for d in dirs:
        d.mkdir(parents=True, exist_ok=True)


def log(msg):
    line = f"[{now().strftime('%Y-%m-%d %H:%M:%S')}] {msg}"
    print(line)

    logfile = LOG_DIR / f"{now().strftime('%Y-%m-%d')}.log"
    with open(logfile, "a") as f:
        f.write(line + "\n")


def run(cmd):
    p = subprocess.run(
        cmd,
        shell=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True
    )

    if p.returncode != 0:
        raise RuntimeError(p.stderr.strip())

    return p.stdout.strip()


def binary(name):
    return shutil.which(name) is not None


def cleanup(folder, allowed_extensions):
    """Delete files older than RETENTION_DAYS, but ONLY if they match
    one of the allowed extensions. This prevents accidental deletion
    of unrelated files that may have been placed in the directory."""
    cutoff = now() - timedelta(days=RETENTION_DAYS)

    for file in folder.glob("*"):
        try:
            if not file.is_file():
                continue

            # Only touch files with expected extensions
            if file.suffix not in allowed_extensions:
                log(f"Skipped unrecognised file during cleanup: {file.name}")
                continue

            dt = datetime.fromtimestamp(file.stat().st_mtime)
            if dt < cutoff:
                file.unlink()
                log(f"Deleted old file: {file}")
        except Exception:
            pass

# =====================================================
# MYSQL
# =====================================================

def _mysql_auth_args():
    """Build MySQL authentication arguments if credentials are provided."""
    args = ""
    if MYSQL_USER:
        args += f" --user='{MYSQL_USER}'"
    if MYSQL_PASS:
        args += f" --password='{MYSQL_PASS}'"
    return args


def mysql_dbs():
    auth = _mysql_auth_args()
    out = run(f"mysql{auth} -N -e 'SHOW DATABASES;'")
    dbs = []

    for db in out.splitlines():
        db = db.strip()
        if db and db not in MYSQL_IGNORE:
            dbs.append(db)

    return dbs


def mysql_backup():
    if not binary("mysql") or not binary("mysqldump"):
        log("MySQL tools missing.")
        return

    dbs = mysql_dbs()

    if not dbs:
        log("No MySQL DBs found.")
        return

    archive = MYSQL_DIR / f"{stamp()}.tar.zst"
    auth = _mysql_auth_args()

    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)

        for db in dbs:
            sql = tmp / f"{db}.sql"

            try:
                run(
                    f"mysqldump{auth} "
                    f"--single-transaction "
                    f"--quick "
                    f"--routines "
                    f"--triggers "
                    f"{db} > '{sql}'"
                )

                log(f"MySQL dumped: {db}")

            except Exception as e:
                log(f"MySQL failed {db}: {e}")

        run(
            f"tar -I 'zstd -19 -T0' "
            f"-cf '{archive}' "
            f"-C '{tmp}' ."
        )

    cleanup(MYSQL_DIR, allowed_extensions={".zst"})
    log(f"MySQL archive created: {archive.name}")

# =====================================================
# MONGODB
# =====================================================

def mongo_shell():
    if binary("mongosh"):
        return "mongosh"
    if binary("mongo"):
        return "mongo"
    return None


def _mongo_auth_args():
    """Build MongoDB authentication arguments if credentials are provided."""
    args = f"--host {MONGO_HOST} --port {MONGO_PORT}"
    if MONGO_USER:
        args += f' -u "{MONGO_USER}"'
    if MONGO_PASS:
        args += f' -p "{MONGO_PASS}"'
    if MONGO_AUTH_DB:
        args += f' --authenticationDatabase "{MONGO_AUTH_DB}"'
    return args


def mongo_dbs():
    shell = mongo_shell()

    if not shell:
        return []

    js = "db.adminCommand('listDatabases').databases.forEach(d=>print(d.name))"
    auth = _mongo_auth_args()

    cmd = f'{shell} --quiet {auth} --eval "{js}"'

    out = run(cmd)

    dbs = []

    for db in out.splitlines():
        db = db.strip()
        if db and db not in MONGO_IGNORE:
            dbs.append(db)

    return dbs


def mongo_backup():
    if not binary("mongodump"):
        log("mongodump missing.")
        return

    dbs = mongo_dbs()

    if not dbs:
        log("No MongoDB DBs found.")
        return

    archive = MONGO_DIR / f"{stamp()}.tar.zst"
    auth = _mongo_auth_args()

    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)

        for db in dbs:
            try:
                run(
                    f'mongodump {auth} '
                    f'--db "{db}" '
                    f'--out "{tmp}"'
                )

                log(f"Mongo dumped: {db}")

            except Exception as e:
                log(f"Mongo failed {db}: {e}")

        run(
            f"tar -I 'zstd -19 -T0' "
            f"-cf '{archive}' "
            f"-C '{tmp}' ."
        )

    cleanup(MONGO_DIR, allowed_extensions={".zst"})
    log(f"Mongo archive created: {archive.name}")

# =====================================================
# MAIN
# =====================================================

def main():
    ensure_dirs()

    log("===== BACKUP STARTED =====")
    log(f"Backup path: {BASE}")
    log(f"Retention: {RETENTION_DAYS} days")
    log(f"MySQL enabled: {MYSQL_ENABLED}")
    log(f"MongoDB enabled: {MONGO_ENABLED}")

    if MYSQL_ENABLED:
        try:
            mysql_backup()
        except Exception as e:
            log(f"MySQL global error: {e}")
    else:
        log("MySQL backup skipped (disabled).")

    if MONGO_ENABLED:
        try:
            mongo_backup()
        except Exception as e:
            log(f"Mongo global error: {e}")
    else:
        log("MongoDB backup skipped (disabled).")

    cleanup(LOG_DIR, allowed_extensions={".log"})

    log("===== BACKUP COMPLETED =====")

if __name__ == "__main__":
    main()