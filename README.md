# SafeDB

[![Version](https://img.shields.io/badge/version-v1.0.0-blue.svg)](https://github.com/ItsAmlan/safedb)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.7+](https://img.shields.io/badge/Python-3.7+-3776AB?style=flat&logo=python&logoColor=white)](https://www.python.org/)
[![Platform](https://img.shields.io/badge/Linux-FCC624?style=flat&logo=linux&logoColor=black)](https://www.kernel.org)
[![MySQL](https://img.shields.io/badge/MySQL-00758F?style=flat&logo=mysql&logoColor=F29111)](#features)
[![MongoDB](https://img.shields.io/badge/MongoDB-47A248?style=flat&logo=mongodb&logoColor=white)](#features)
[![Compression](https://img.shields.io/badge/Compression-Zstandard-EC5026)](#features)

**Automated MySQL & MongoDB Backup Tool** (v1.0.0) with Zstandard compression, configurable retention, and `.env`-driven configuration.

SafeDB creates daily compressed archives of your MySQL and MongoDB databases, automatically purges backups older than a configurable retention period, and logs every operation.

---

## Features

- **MySQL + MongoDB** — backs up both engines in a single run
- **Per-engine toggles** — enable or disable MySQL/MongoDB backups independently
- **Zstandard compression** — `.tar.zst` archives at maximum compression (`zstd -19`)
- **Configurable retention** — automatically deletes backups older than *N* days
- **`.env` configuration** — all credentials and settings live outside the codebase
- **Structured logging** — daily log files with timestamped entries
- **Cron-friendly** — designed to run unattended via cron

---

## Requirements

### System

| Tool | Purpose |
|------|---------|
| `python3` (3.7+) | Runtime |
| `tar` | Archiving |
| `zstd` | Compression |
| `mysql` / `mysqldump` | MySQL backups (only if MySQL is enabled) |
| `mongosh` or `mongo` | MongoDB shell (only if MongoDB is enabled) |
| `mongodump` | MongoDB backups (only if MongoDB is enabled) |

### Python

| Package | Version |
|---------|---------|
| `python-dotenv` | `>=0.19` |

---

## Installation

```bash
# Clone the repository
git clone https://github.com/your-username/safedb.git
cd safedb

# Create a virtual environment and install dependencies
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# Create your environment file from the template
cp .env.example .env

# Edit .env with your actual credentials and settings
nano .env
```

> **⚠️ Important:** Never commit your `.env` file. It is already listed in `.gitignore`.

---

## Configuration

All configuration is done through the `.env` file. Copy `.env.example` to `.env` and customise:

### General

| Variable | Type | Default | Description |
|----------|------|---------|-------------|
| `BACKUP_PATH` | string | *(required)* | Base directory for backup archives and logs |
| `RETENTION_DAYS` | integer | `7` | Number of days to keep backup files before deletion |

### MySQL

| Variable | Type | Default | Description |
|----------|------|---------|-------------|
| `MYSQL_ENABLED` | bool | `true` | Set to `false` to skip MySQL backups entirely |
| `MYSQL_USER` | string | *(empty)* | MySQL username *(optional — omit to use system auth)* |
| `MYSQL_PASS` | string | *(empty)* | MySQL password *(optional — omit to use system auth)* |

> **Note:** If `MYSQL_USER` and `MYSQL_PASS` are left empty, `mysqldump` uses system-level authentication (e.g. `~/.my.cnf` or OS socket auth).

### MongoDB

| Variable | Type | Default | Description |
|----------|------|---------|-------------|
| `MONGO_ENABLED` | bool | `true` | Set to `false` to skip MongoDB backups entirely |
| `MONGO_USER` | string | *(empty)* | MongoDB username |
| `MONGO_PASS` | string | *(empty)* | MongoDB password |
| `MONGO_AUTH_DB` | string | `admin` | Authentication database |
| `MONGO_HOST` | string | `127.0.0.1` | MongoDB host |
| `MONGO_PORT` | integer | `27017` | MongoDB port |

### Special Characters in Values

The `#` character in `.env` files starts an inline comment. If your passwords or values contain `#`, wrap them in **single quotes** to preserve the full value:

```dotenv
# ❌ Wrong — everything after # is discarded
MONGO_PASS=aBc)(*&%#KJHhk

# ✅ Correct — single quotes preserve the entire value
MONGO_PASS='aBc)(*&%#KJHhk'
```

This also applies to any other values containing `#`, `$`, or whitespace.

---

## Usage

### Manual Run

```bash
# Activate the venv first
source venv/bin/activate
python3 safedb.py

# Or run directly with the venv Python (no activation needed)
./venv/bin/python3 safedb.py
```

### Cron Job (daily at 2:00 AM)

```bash
# Edit crontab
crontab -e

# Add this line (use the venv's Python — no activation needed):
0 2 * * * nice -n 10 ionice -c2 -n7 /path/to/safedb/venv/bin/python3 /path/to/safedb/safedb.py
```

The `nice` and `ionice` flags lower the CPU and I/O priority so backups don't interfere with production workloads.

---

## Output Structure

```
$BACKUP_PATH/
├── mysql/
│   ├── 2026-05-23T02-00.tar.zst
│   ├── 2026-05-24T02-00.tar.zst
│   └── ...
├── mongodb/
│   ├── 2026-05-23T02-00.tar.zst
│   ├── 2026-05-24T02-00.tar.zst
│   └── ...
└── logs/
    ├── 2026-05-23.log
    ├── 2026-05-24.log
    └── ...
```

- **`mysql/`** — one `.tar.zst` per run, containing individual `.sql` dumps
- **`mongodb/`** — one `.tar.zst` per run, containing `mongodump` output
- **`logs/`** — daily log files with timestamped entries

---

## Ignored Databases

The following system databases are excluded from backups by default:

**MySQL:** `mysql`, `sys`, `performance_schema`, `information_schema`

**MongoDB:** `admin`, `config`, `local`

---

## License

MIT License — see [LICENSE](LICENSE) for details.

---

## Author

**Amlan Das Karmakar**
