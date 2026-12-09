# Third-party notices

MindCut Studio 1.4.0 uses separate third-party runtimes and tools. Exact dependency origins, archive lengths and SHA-256 digests are recorded in the distribution's `dependency-origins.json` and in the source lock at `windows/packaging/downloads.lock.json`.

- Python comes from Python.org. Its PSF license is included in the installed `licenses` directory.
- FFmpeg and ffprobe are the Gyan 9.1 Windows essentials executables. They are distributed separately from MindCut and invoked through subprocesses. The installer includes their license and source/build pointers. [Gyan build origin](https://www.gyan.dev/ffmpeg/builds/) · [FFmpeg source revision](https://github.com/FFmpeg/FFmpeg/commit/74e4393595).
- The private Python environment retains package metadata and license files in `runtime/Lib/site-packages`, including the packages that supply Faster Whisper, CTranslate2, pywebview, yt-dlp and Deno.
- The Faster Whisper base model is distributed separately from the installer. [Model source and license](https://huggingface.co/Systran/faster-whisper-base).
- The installed UI uses Microsoft WebView2. The setup package carries Microsoft's unmodified bootstrapper and uses Microsoft's official Visual C++ redistributable when required. [WebView2 distribution](https://learn.microsoft.com/en-us/microsoft-edge/webview2/concepts/distribution).
- ClipsAI is an MIT-licensed upstream reference. The shipped local discovery and optional OpenCV reframe are MindCut implementations and the installer carries no ClipsAI package or upstream model. [ClipsAI](https://github.com/ClipsAI/clipsai).
- Publishing uses an independent SQLite queue and official service APIs. Postiz App and Postiz Agent supplied workflow references. Their source code, binaries and server stack are absent from the package. [Postiz App](https://github.com/gitroomhq/postiz-app) · [Postiz Agent](https://github.com/gitroomhq/postiz-agent).
- NSIS compiles the launcher and installer. Its notice is included in the installed `licenses` directory. [NSIS](https://nsis.sourceforge.io/License).
