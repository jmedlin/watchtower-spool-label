#!/usr/bin/env bash
# One-time setup: creates .venv, installs dependencies, and creates .env from .env.example.
set -euo pipefail
cd "$(dirname "$0")"
PY="${PYTHON:-python3}"
[ -d .venv ] || "$PY" -m venv .venv
.venv/bin/pip install --upgrade pip >/dev/null
.venv/bin/pip install -r requirements.txt
if [ ! -f .env ]; then
  cp .env.example .env
  chmod 600 .env
  echo "Created .env: fill in WATCHTOWER_URL, WATCHTOWER_API_KEY and PRINTER_URI."
fi
command -v snmpget >/dev/null || echo "Note: label.py media needs snmpget (net-snmp; built into macOS, 'apt install snmp' on Debian/Ubuntu)."
echo "Ready. Try: .venv/bin/python print_label.py --spool-id 42 --manufacturer Panchroma --material PLA --variant Matte --color Black --preview /tmp/label.png --dry-run"
