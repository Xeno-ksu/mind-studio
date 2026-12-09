"""Launch the local application; --preview is reserved for the managed QA preview."""
import os
import sys
import webbrowser
import threading
import argparse

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--preview", action="store_true")
    parser.add_argument("--open", action="store_true")
    parser.add_argument("--host")
    parser.add_argument("--port", type=int)
    parser.add_argument("--strictPort", action="store_true")
    options = parser.parse_args()
    preview = options.preview
    from config import ROOT  # Load .env before reading the local port.
    port = options.port or int(os.environ.get("PORT" if preview else "MINDCUT_PORT", "8000"))
    if preview:
        # The preview daemon supplies its private proxy host. Ordinary startup stays loopback-only.
        os.environ["MINDCUT_ALLOWED_HOSTS"] = "*"
    if options.open and not preview:
        threading.Timer(1.5, lambda: webbrowser.open(f"http://127.0.0.1:{port}")).start()
    import uvicorn
    uvicorn.run("main:app", host=(options.host or "127.0.0.1") if preview else "127.0.0.1", port=port, log_level="info", workers=1)
