"""Private, local publishing configuration; credentials never enter UI responses."""
from __future__ import annotations

import ipaddress
import json
import os
import re
import tempfile
import threading
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from config import DATA_DIR

_LOCK = threading.RLock()
SECRET_FIELDS = {"buffer_api_key", "storage_access_key", "storage_secret_key"}
DEFAULTS = {
    "buffer_api_key": "",
    "storage_endpoint": "",
    "storage_region": "auto",
    "storage_bucket": "",
    "storage_access_key": "",
    "storage_secret_key": "",
    "storage_public_url": "",
    "timezone": "Asia/Manila",
    "min_gap_hours": 24,
    "experiment_hours": [12, 18, 21],
    "metric_window_hours": 48,
    "autopilot_enabled": False,
    "autopilot_account_ids": [],
    "autopilot_consent": False,
    "autopilot_payload": {},
    "autopilot_enabled_at": None,
    "buffer_key_saved_at": None,
}
PUBLIC_DERIVED = {"buffer_configured", "buffer_key_persisted", "buffer_key_saved_at", "storage_configured", "autopilot_ready", "accounts_invalidated"}


def _private_write(path: Path, data: bytes):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix=".secret-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temp, 0o600)
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def _cipher(create=False):
    from cryptography.fernet import Fernet
    from windows_secrets import PREFIX, protect, unprotect
    path = DATA_DIR / "publishing.key"
    if not path.exists():
        if not create:
            return None
        _private_write(path, protect(Fernet.generate_key()))
    try:
        stored = path.read_bytes()
        secret = unprotect(stored)
        if create and os.name == "nt" and not stored.startswith(PREFIX):
            _private_write(path, protect(secret))
        return Fernet(secret)
    except (ValueError, OSError) as exc:
        raise ValueError("The local publishing key is unavailable. Restore publishing.key with its matching settings file from your backup.") from exc


def get_config():
    with _LOCK:
        config = deepcopy(DEFAULTS)
        path = DATA_DIR / "publishing.enc"
        if path.exists():
            cipher = _cipher()
            if cipher is None:
                raise ValueError("Publishing settings need their matching publishing.key file. Restore both files from your backup.")
            try:
                saved = json.loads(cipher.decrypt(path.read_bytes()))
            except Exception as exc:
                raise ValueError("Publishing settings could not be unlocked. Restore publishing.enc and publishing.key together.") from exc
            config.update({key: value for key, value in saved.items() if key in DEFAULTS})
        return config


def configured(config):
    return bool(config.get("buffer_api_key")), all(config.get(key) for key in (
        "storage_bucket", "storage_access_key", "storage_secret_key", "storage_public_url",
    ))


def public_config(config=None):
    value = deepcopy(config if config is not None else get_config())
    buffer_ok, storage_ok = configured(value)
    for field in SECRET_FIELDS:
        value.pop(field, None)
    value.update(buffer_configured=buffer_ok, storage_configured=storage_ok,
                 buffer_key_persisted=bool(buffer_ok and (DATA_DIR / "publishing.enc").is_file()),
                 autopilot_ready=bool(buffer_ok and storage_ok and value.get("autopilot_account_ids") and value.get("autopilot_consent")))
    return value


def _https(value: str, label: str):
    if not value:
        return ""
    try:
        parsed = urlsplit(value)
        if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment or parsed.port not in (None, 443):
            raise ValueError
        host = parsed.hostname.lower()
        if host == "localhost" or host.endswith((".localhost", ".local", ".internal")) or "." not in host:
            raise ValueError
        try:
            address = ipaddress.ip_address(host)
        except ValueError:
            address = None
        if address is not None and not address.is_global:
            raise ValueError
    except ValueError as exc:
        raise ValueError(f"{label} must be a public HTTPS URL without credentials, query parameters or a custom port.") from exc
    return value.rstrip("/")


def validate_config(values: dict, current: dict):
    if not isinstance(values, dict):
        raise ValueError("Publishing settings must be an object.")
    values = deepcopy(values)
    for key in PUBLIC_DERIVED:
        values.pop(key, None)
    values.pop("autopilot_enabled_at", None)
    clears = {f"clear_{key}" for key in SECRET_FIELDS}
    unknown = set(values) - (set(DEFAULTS) | clears)
    if unknown:
        raise ValueError(f"Unknown publishing settings: {', '.join(sorted(unknown))}")
    key_only = bool(values) and set(values) <= {"buffer_api_key", "clear_buffer_api_key"}
    for field in SECRET_FIELDS:
        clearing = values.pop(f"clear_{field}", False)
        if type(clearing) is not bool:
            raise ValueError(f"Remove {field} must be selected or unselected.")
        if clearing:
            current[field] = ""
        if field in values:
            if not isinstance(values[field], str) or len(values[field]) > 4096:
                raise ValueError(f"{field} must be text of at most 4,096 characters.")
            values[field] = values[field].strip()
            if field == "buffer_api_key" and any(char.isspace() or ord(char) < 32 or ord(char) == 127 for char in values[field]):
                raise ValueError("The Buffer API key contains invalid whitespace. Paste only your personal API key.")
            # A visually empty password field always means keep the stored key.
            if not values[field]:
                values.pop(field)
    current.update(values)
    # A Buffer credential can be repaired independently of an older storage or
    # timing configuration. Those fields are validated when they are edited or
    # used. Autopilot changes still require the full validation below.
    if key_only:
        return current
    for key in ("buffer_api_key", "storage_endpoint", "storage_region", "storage_bucket", "storage_access_key", "storage_secret_key", "storage_public_url", "timezone"):
        if not isinstance(current[key], str) or len(current[key]) > 4096:
            raise ValueError(f"{key} must be text of at most 4,096 characters.")
        current[key] = current[key].strip()
    current["storage_endpoint"] = _https(current["storage_endpoint"], "Storage endpoint")
    current["storage_public_url"] = _https(current["storage_public_url"], "Media base URL")
    if current["storage_bucket"] and not re.fullmatch(r"[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]", current["storage_bucket"]):
        raise ValueError("Use a bucket name of 3–63 lowercase letters, digits, dots and hyphens.")
    if not re.fullmatch(r"[A-Za-z0-9-]{1,40}", current["storage_region"]):
        raise ValueError("Enter a storage region, or auto for Cloudflare R2.")
    try:
        ZoneInfo(current["timezone"])
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise ValueError("Enter a valid audience timezone, such as Asia/Manila.") from exc
    if type(current["min_gap_hours"]) not in (int, float) or not 1 <= current["min_gap_hours"] <= 168:
        raise ValueError("Keep between 1 and 168 hours between posts on the same channel.")
    hours = current["experiment_hours"]
    if not isinstance(hours, list) or not 1 <= len(hours) <= 12 or any(type(h) is not int or h < 0 or h > 23 for h in hours):
        raise ValueError("Choose 1–12 experiment hours, each an integer from 0 to 23.")
    current["experiment_hours"] = sorted(set(hours))
    if type(current["metric_window_hours"]) is not int or current["metric_window_hours"] not in (24, 48, 72, 168):
        raise ValueError("Compare results after 24, 48, 72 or 168 hours.")
    ids = current["autopilot_account_ids"]
    if not isinstance(ids, list) or len(ids) > 20 or any(not isinstance(i, str) or not 1 <= len(i) <= 200 for i in ids):
        raise ValueError("Choose valid accounts for autopilot.")
    current["autopilot_account_ids"] = list(dict.fromkeys(ids))
    for key in ("autopilot_enabled", "autopilot_consent"):
        if type(current[key]) is not bool:
            raise ValueError(f"{key} must be true or false.")
    if not isinstance(current["autopilot_payload"], dict):
        raise ValueError("Autopilot publishing choices must be an object.")
    payload = current["autopilot_payload"]
    allowed = {"privacy", "made_for_kids", "is_ai_generated", "category_id"}
    if set(payload) - allowed:
        raise ValueError("Unknown autopilot publishing choice.")
    if payload.get("privacy", "public") != "public":
        raise ValueError("Automatic cross-platform publishing currently supports public posts.")
    for key in ("made_for_kids", "is_ai_generated"):
        if key in payload and type(payload[key]) is not bool:
            raise ValueError(f"{key} must be true or false.")
    if "category_id" in payload and not re.fullmatch(r"\d{1,3}", str(payload["category_id"])):
        raise ValueError("YouTube category must be a valid numeric category ID.")
    if current["autopilot_enabled"]:
        buffer_ok, storage_ok = configured(current)
        if not buffer_ok or not storage_ok or not ids or not current["autopilot_consent"]:
            raise ValueError("Connect accounts, configure media storage, choose channels and confirm publishing permission before enabling autopilot.")
    return current


def save_config(values):
    with _LOCK:
        previous = get_config()
        current = validate_config(values, deepcopy(previous))
        if current["buffer_api_key"] != previous["buffer_api_key"] and current["autopilot_enabled"]:
            raise ValueError("Turn off autopilot before changing the Buffer key, then sync and choose the accounts authorized by your new key.")
        targets_changed = current["autopilot_account_ids"] != previous["autopilot_account_ids"]
        if current["autopilot_enabled"] and (not previous["autopilot_enabled"] or targets_changed):
            current["autopilot_enabled_at"] = datetime.now(timezone.utc).isoformat()
        if current["buffer_api_key"] != previous["buffer_api_key"] or bool(values.get("buffer_api_key", "").strip()):
            current["buffer_key_saved_at"] = datetime.now(timezone.utc).isoformat() if current["buffer_api_key"] else None
        try:
            _private_write(DATA_DIR / "publishing.enc", _cipher(create=True).encrypt(json.dumps(current, ensure_ascii=False).encode("utf-8")))
        except OSError as exc:
            raise ValueError("MindCut could not save the Buffer key or connection settings on this computer. Check free disk space and access to the app data folder, then use Save API key to retry.") from exc
        try:
            persisted = get_config()
        except (OSError, ValueError) as exc:
            raise ValueError("Publishing settings could not be read back from this computer. Your Buffer key is not confirmed saved. Use Save API key to retry.") from exc
        if persisted != current:
            raise ValueError("The saved publishing settings did not match the requested update. Your Buffer key is not confirmed saved. Use Save API key to retry.")
        return public_config(persisted)


def redact(message):
    value = str(message)
    try:
        config = get_config()
        for field in SECRET_FIELDS:
            secret = config.get(field)
            if secret:
                value = value.replace(secret, "[redacted]")
    except ValueError:
        pass
    value = re.sub(r"(?i)(bearer\s+)[^\s,\"'}]+", r"\1[redacted]", value)
    return value[:1200]
