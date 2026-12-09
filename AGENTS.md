# MindCut Studio

MindCut is a per-user Windows desktop app backed by a loopback FastAPI service, SQLite, FFmpeg, Faster Whisper and an optional OpenAI-compatible API. Use the existing source tree and keep user data under the configured data directory.

## Development

- Start the installed app through its launcher. For source development, run `python serve.py --preview` and use the URL it prints.
- Run `python -m pytest tests` and `node --test tests/*.mjs`. Put the bundled `runtime/bin` on PATH to exercise the FFmpeg integration tests.
- Use `MINDCUT_DATA_DIR` and `HF_HOME` pointing to isolated writable directories for tests. Keep downloaded media, transcripts, publishing receipts and credentials out of review output and release archives.
- The desktop FreeLLMAPI preset is `http://127.0.0.1:31415/v1` with model `auto`. Settings can select another endpoint. Use only the app's private settings interfaces for credentials.
- Native discovery uses Scout and Critic. ClipsAI mode uses local transcript segments. Hybrid feeds local candidates to the existing Critic. Keep selection mode and caption styling out of the ASR cache key.
- Preserve published post IDs and uncertain upload states. Use fixture or test accounts for publishing tests and get authorization before performing any real upload.
- OpenCode and other coding agents can read this file in the source workspace. The installed app has no OpenCode dependency.

## Release

Use Windows and the native NSIS compiler. Run `windows/packaging/build_windows.py prepare --offline` with a populated, verified cache, then `assemble` and `verify` with the same Python interpreter and build directory. See the packaging README for network and prerequisite behavior. Use `version.py` as the application version and update the npm manifest, NSIS include and input lock together.
