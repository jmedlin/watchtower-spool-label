"""Shared configuration for the Watchtower spool and Brother label scripts.

Settings come from the environment, or from a `.env` file in this folder
(environment variables win). Nothing here has a built-in server URL, API key or
printer address: each script asks only for what it needs and exits with a clear
message when something is missing. Standard library only.

  WATCHTOWER_URL      e.g. https://watchtower.example.com (also the QR base URL)
  WATCHTOWER_API_KEY  Watchtower public API key (submit scope + filament.write)
  PRINTER_URI         tcp://<printer-ip>:9100  (or set PRINTER_HOST [+ PRINTER_PORT])
  PRINTER_MODEL       default QL-820NWB
  LABEL_SIZE          default 62x29 (the spool label layout is made for 62x29 die-cut)
  DEFAULT_LOCATION    optional Watchtower location for new spools
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ENV_FILE = HERE / ".env"
API_PATH = "/api/public/v1"

_loaded = False


def load_env() -> None:
    """Read KEY=VALUE lines from .env into os.environ without overriding real env vars."""
    global _loaded
    if _loaded:
        return
    _loaded = True
    if not ENV_FILE.is_file():
        return
    for line in ENV_FILE.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k = k.strip()
        if k.startswith("export "):
            k = k[len("export "):].strip()
        os.environ.setdefault(k, v.strip().strip('"').strip("'"))


def get(name: str, default: str | None = None) -> str | None:
    load_env()
    v = os.environ.get(name, "").strip()
    return v or default


def missing(*names: str) -> None:
    hint = ("copy .env.example to .env (./setup.sh does this) and fill it in"
            if not ENV_FILE.is_file() else f"fill it in {ENV_FILE.name}")
    sys.exit(f"error: missing configuration: {', '.join(names)}. Set {"them" if len(names) > 1 else "it"} in the environment or "
             f"{hint}. See README.md.")


def watchtower_url() -> str:
    url = get("WATCHTOWER_URL")
    if not url:
        missing("WATCHTOWER_URL")
    if not url.startswith(("http://", "https://")):
        sys.exit(f"error: WATCHTOWER_URL must start with http:// or https:// (got {url!r})")
    return url.rstrip("/")


def watchtower() -> tuple[str, str]:
    """(api_base, api_key), e.g. ('https://wt.example.com/api/public/v1', 'wt_...')."""
    need = [n for n in ("WATCHTOWER_URL", "WATCHTOWER_API_KEY") if not get(n)]
    key = get("WATCHTOWER_API_KEY", "")
    if key.lower().startswith("paste"):
        need.append("WATCHTOWER_API_KEY")
    if need:
        missing(*need)
    return watchtower_url() + API_PATH, key


def printer_uri() -> str | None:
    """tcp://host:port from PRINTER_URI, or from PRINTER_HOST/PRINTER_PORT. None if unset."""
    uri = get("PRINTER_URI")
    if uri:
        return uri
    host = get("PRINTER_HOST")
    if host:
        return f"tcp://{host}:{get('PRINTER_PORT', '9100')}"
    return None


def require_printer_uri() -> str:
    uri = printer_uri()
    if not uri:
        missing("PRINTER_URI (or PRINTER_HOST)")
    return uri


def printer_host_port() -> tuple[str, int]:
    """Network printer host and port; exits if the printer is not a tcp:// address."""
    uri = require_printer_uri()
    if not uri.startswith("tcp://"):
        sys.exit(f"error: this needs a network printer (PRINTER_URI=tcp://<ip>:9100), got {uri!r}")
    host, _, port = uri[len("tcp://"):].partition(":")
    return host, int(port or 9100)


def printer_model() -> str:
    return get("PRINTER_MODEL", "QL-820NWB")


def label_size() -> str:
    return get("LABEL_SIZE", "62x29")


def default_location() -> str | None:
    return get("DEFAULT_LOCATION")
