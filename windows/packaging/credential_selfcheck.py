"""Installer-only save/read check. Run in fresh processes using temporary data.

The fixtures below are deliberately unusable API keys. This program makes no
network calls and must never be pointed at a user's real MindCut data folder.
"""
from __future__ import annotations

from datetime import datetime, timedelta
import os
from pathlib import Path
import sys
from zoneinfo import ZoneInfo, reset_tzpath


MODEL_FIXTURE = "mindcut-installer-model-fixture-not-a-real-key"
BUFFER_FIXTURE = "mindcut-installer-buffer-fixture-not-a-real-key"


def require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def main() -> int:
    require(len(sys.argv) == 3 and sys.argv[1] in ("write", "read"), "Invalid installer self-check request.")
    phase, directory = sys.argv[1:]
    data = Path(directory).resolve()
    require(data.name == "data" and data.parent.name.startswith("mindcut-install-check-"),
            "Installer self-check requires its own temporary data directory.")
    require(os.environ.get("MINDCUT_INSTALL_SELF_CHECK") == str(data),
            "Installer self-check isolation was not established.")
    require(Path(os.environ.get("MINDCUT_DATA_DIR", "")).resolve() == data,
            "Installer self-check data path does not match its temporary directory.")

    # Windows normally has no system IANA database. Explicitly force the shipped
    # tzdata package even when the same check is run on a Linux build machine.
    reset_tzpath(())
    ZoneInfo.clear_cache()
    require(ZoneInfo("Asia/Manila").utcoffset(datetime(2026, 1, 1)) == timedelta(hours=8),
            "The bundled Manila timezone is unavailable.")
    require(ZoneInfo("UTC").utcoffset(datetime(2026, 1, 1)) == timedelta(0),
            "The bundled UTC timezone is unavailable.")
    new_york = ZoneInfo("America/New_York")
    require(new_york.utcoffset(datetime(2026, 1, 1)) == timedelta(hours=-5)
            and new_york.utcoffset(datetime(2026, 7, 1)) == timedelta(hours=-4),
            "The bundled daylight-saving timezone rules are unavailable.")

    # Import only configuration modules, never the app or its publishing worker.
    import config
    import publishing_config
    require(config.DATA_DIR == data and publishing_config.DATA_DIR == data,
            "Configuration modules did not use the isolated self-check directory.")
    if phase == "write":
        result = config.save_runtime({
            "provider": "openai_compatible", "base_url": "http://localhost:31415/v1",
            "model": "auto", "api_key": MODEL_FIXTURE, "response_mode": "json_object",
        })
        require(result.get("api_key_persisted") is True, "Model key did not report verified persistence.")
        result = publishing_config.save_config({"buffer_api_key": BUFFER_FIXTURE})
        require(result.get("buffer_key_persisted") is True, "Buffer key did not report verified persistence.")

    require(config.runtime_settings().get("api_key") == MODEL_FIXTURE,
            "The saved model key could not be read back.")
    require(publishing_config.get_config().get("buffer_api_key") == BUFFER_FIXTURE,
            "The saved Buffer key could not be decrypted and read back.")
    model_public = config.public_settings()
    buffer_public = publishing_config.public_config()
    require("api_key" not in model_public and model_public.get("api_key_persisted") is True,
            "Model key status or secret filtering failed.")
    require("buffer_api_key" not in buffer_public and buffer_public.get("buffer_key_persisted") is True,
            "Buffer key status or secret filtering failed.")
    require(bool(model_public.get("api_key_saved_at")) and bool(buffer_public.get("buffer_key_saved_at")),
            "Saved key timestamps were not retained.")
    print(f"Isolated credential {phase} check and bundled timezone checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
