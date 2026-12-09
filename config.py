"""Local configuration. Secrets stay in the backend and are never returned to UI."""
from __future__ import annotations

import base64
import json
import os
import tempfile
import threading
from datetime import datetime, timezone
from pathlib import Path
from schemas import Settings
from model_endpoint import FREELLMAPI_BASE_URL, desktop_mode, validate_model_url
from version import VERSION
from windows_secrets import protect, unprotect

ROOT = Path(__file__).resolve().parent
_SETTINGS_LOCK = threading.RLock()
MODEL_FIELDS = {"provider", "base_url", "model", "api_key", "clear_api_key", "response_mode", "timeout", "max_tokens", "temperature"}
PUBLIC_RUNTIME_FIELDS = {"api_key_configured", "api_key_persisted", "api_key_saved_at", "local_mode"}


def _load_env():
    try:
        from dotenv import load_dotenv
        load_dotenv(ROOT / ".env", override=False)
    except ImportError:
        pass


_load_env()
DATA_DIR = Path(os.environ.get("MINDCUT_DATA_DIR", str(ROOT / "data"))).expanduser().resolve()
MAX_UPLOAD_BYTES = int(os.environ.get("MINDCUT_MAX_UPLOAD_MB", "4096")) * 1024 * 1024
MAX_SOURCE_SECONDS = int(os.environ.get("MINDCUT_MAX_SOURCE_MINUTES", "240")) * 60


def atomic_json(path: Path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix=".write-", suffix=".json", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(data, stream, ensure_ascii=False, indent=2, allow_nan=False)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def read_json(path: Path, default=None):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default


def _saved_runtime(default=None):
    saved = read_json(DATA_DIR / "settings.json", default)
    if saved and "_api_key_dpapi" in saved:
        try:
            saved["api_key"] = unprotect(base64.b64decode(saved.pop("_api_key_dpapi"), validate=True)).decode()
        except (OSError, ValueError) as exc:
            raise ValueError("The saved model key is protected by the original Windows account. Restore access with that account.") from exc
    return saved


def runtime_settings() -> dict:
    provider = os.environ.get("LLM_PROVIDER", "ollama")
    base = {
        "provider": provider,
        "base_url": os.environ.get("LLM_BASE_URL", "http://127.0.0.1:11434" if provider == "ollama" else "https://api.openai.com/v1"),
        "model": os.environ.get("LLM_MODEL", "llama3.2:3b" if provider == "ollama" else "auto"),
        "api_key": os.environ.get("LLM_API_KEY", ""),
        "response_mode": os.environ.get("LLM_RESPONSE_MODE", "auto"),
        "timeout": int(os.environ.get("LLM_TIMEOUT", "180")),
        "max_tokens": int(os.environ.get("LLM_MAX_TOKENS", "4096")),
        "temperature": .2,
        "whisper_model": os.environ.get("WHISPER_MODEL", "base"),
        "whisper_device": os.environ.get("WHISPER_DEVICE", "cpu"),
        "whisper_compute_type": os.environ.get("WHISPER_COMPUTE_TYPE", "int8"),
        "defaults": Settings().model_dump(),
    }
    saved = _saved_runtime({})
    if (desktop_mode() and not saved.get("_explicit_model_endpoint")
            and saved.get("provider") == "openai_compatible" and saved.get("model") == "auto"
            and str(saved.get("base_url", "")).rstrip("/") in {"http://localhost:3001/v1", "http://127.0.0.1:3001/v1"}):
        # Migrate the former desktop preset within loopback, retaining the saved key.
        saved["base_url"] = FREELLMAPI_BASE_URL
    base.update(saved)
    return base


def validate_runtime(values: dict) -> dict:
    if not isinstance(values, dict):
        raise ValueError("Settings must be an object.")
    values = dict(values)
    for field in PUBLIC_RUNTIME_FIELDS:
        values.pop(field, None)
    allowed = {"provider", "base_url", "model", "api_key", "response_mode", "timeout", "max_tokens", "temperature", "whisper_model", "whisper_device", "whisper_compute_type", "defaults", "clear_api_key"}
    unknown = set(values) - allowed
    if unknown:
        raise ValueError(f"Unknown settings: {', '.join(sorted(unknown))}")
    current = runtime_settings()
    model_only = bool(values) and set(values) <= MODEL_FIELDS
    if "api_key" in values:
        if not isinstance(values["api_key"], str):
            raise ValueError("Enter the API key as plain text.")
        values["api_key"] = values["api_key"].strip()
        if len(values["api_key"]) > 8192 or any(char.isspace() or ord(char) < 32 or ord(char) == 127 for char in values["api_key"]):
            raise ValueError("The API key contains invalid whitespace or is too long. Copy only the unified key from your provider.")
    clearing_key = values.pop("clear_api_key", False)
    if not isinstance(clearing_key, bool):
        raise ValueError("Remove saved API key must be selected or unselected.")
    destination_changed = (
        values.get("provider", current["provider"]) != current["provider"]
        or str(values.get("base_url", current["base_url"])).strip().rstrip("/")
        != str(current["base_url"]).strip().rstrip("/")
    )
    if destination_changed and current.get("api_key") and not clearing_key and not values.get("api_key"):
        raise ValueError("Changing the provider or base URL requires a new API key or selecting Remove saved API key.")
    if clearing_key:
        current["api_key"] = ""
    if not values.get("api_key"):
        values.pop("api_key", None)
    current.update(values)
    if current["provider"] not in ("ollama", "openai_compatible"):
        raise ValueError("Choose Ollama or an OpenAI-compatible provider.")
    current["base_url"] = validate_model_url(current["base_url"])
    if current.get("response_mode", "auto") not in {"auto", "json_schema", "json_object", "prompt_json"}:
        raise ValueError("Choose automatic, JSON schema, JSON object, or prompt JSON response mode.")
    if not isinstance(current["model"], str) or not 1 <= len(current["model"].strip()) <= 150:
        raise ValueError("Enter a model name of 1 to 150 characters.")
    current["model"] = current["model"].strip()
    if not 10 <= float(current["timeout"]) <= 600:
        raise ValueError("Model timeout must be between 10 and 600 seconds.")
    if not 256 <= int(current["max_tokens"]) <= 16000:
        raise ValueError("Maximum model output must be 256 to 16,000 tokens.")
    # A connection-only save must not depend on an older project's defaults or
    # transcription choices. Preserve those values; validate them when edited.
    if not model_only:
        if current["whisper_device"] not in ("cpu", "cuda", "auto"):
            raise ValueError("Whisper device must be cpu, cuda or auto.")
        if current["whisper_compute_type"] not in ("int8", "float16", "float32", "int8_float16", "default", "auto"):
            raise ValueError("Unsupported Whisper compute type.")
        current["defaults"] = Settings.model_validate(current["defaults"]).model_dump()
    return current


def _public_runtime(current: dict, persisted: dict | None) -> dict:
    value = {key: item for key, item in current.items() if not key.startswith("_")}
    secret = value.pop("api_key", "")
    saved = isinstance(persisted, dict) and bool(secret) and persisted.get("api_key") == secret
    value["api_key_configured"] = bool(secret)
    value["api_key_persisted"] = bool(saved)
    value["api_key_saved_at"] = persisted.get("_api_key_saved_at") if saved else None
    return value


def public_settings() -> dict:
    with _SETTINGS_LOCK:
        return _public_runtime(runtime_settings(), _saved_runtime())


def save_runtime(values: dict) -> dict:
    # Serialize read/merge/write so a key autosave cannot overwrite a simultaneous
    # change to another setting. Readers see either complete atomic version.
    with _SETTINGS_LOCK:
        current = validate_runtime(values)
        previous = _saved_runtime({})
        if "base_url" in values:
            current["_explicit_model_endpoint"] = True
        if current.get("api_key") != previous.get("api_key") or bool(values.get("api_key", "").strip()):
            current["_api_key_saved_at"] = datetime.now(timezone.utc).isoformat() if current.get("api_key") else None
        try:
            disk_settings = current.copy()
            if os.name == "nt" and current.get("api_key"):
                disk_settings["_api_key_dpapi"] = base64.b64encode(protect(current["api_key"].encode())).decode()
                disk_settings["api_key"] = ""
            atomic_json(DATA_DIR / "settings.json", disk_settings)
        except OSError as exc:
            raise ValueError("MindCut could not save settings on this computer. Check available disk space and access to the app data folder, then try again.") from exc
        try:
            (DATA_DIR / "settings.json").chmod(0o600)
        except OSError:
            pass
        try:
            persisted = _saved_runtime()
        except (OSError, ValueError) as exc:
            raise ValueError("Settings could not be read back from this computer. Your key is not confirmed saved. Retry Save model connection.") from exc
        if persisted != current:
            raise ValueError("The saved settings did not match the requested update. Your key is not confirmed saved. Retry Save model connection.")
        return _public_runtime(current, persisted)


def job_directory(job_id: str) -> Path:
    if len(job_id) != 32 or any(c not in "0123456789abcdef" for c in job_id):
        raise ValueError("Invalid project ID.")
    return DATA_DIR / "jobs" / job_id


def redact_error(exc: Exception | str) -> str:
    message = str(exc)[:1200]
    secret = runtime_settings().get("api_key")
    if secret:
        message = message.replace(secret, "[redacted]")
    import re
    message = re.sub(r"(?i)(bearer\s+)[A-Za-z0-9_.-]+", r"\1[redacted]", message)
    return message
