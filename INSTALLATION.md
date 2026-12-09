# Install MindCut Studio 1.5.0

1. If you received the Windows ZIP, extract it. Keep `MindCut-Studio-Setup.exe` beside these instructions if you want to check the supplied hashes.
2. On Windows 10 or 11 x64, close MindCut Studio and run Setup. The installer can offer Microsoft WebView2 or the Visual C++ x64 Runtime if absent. MindCut installs per user under `%LOCALAPPDATA%\Programs\MindCut Studio`.
3. Launch MindCut Studio from Start. Projects, cached media, models, saved settings and publishing receipts belong to the separate `%LOCALAPPDATA%\MindCut Studio` folder. Keep that folder when upgrading or reinstalling.
4. Start FreeLLMAPI Desktop and open **Settings** in MindCut. Select the OpenAI-compatible provider, enter `http://127.0.0.1:31415/v1`, select `auto` and save the current unified key from FreeLLMAPI. Use **Test generation** to verify that the route returns valid JSON. The endpoint is editable.
5. Choose **ClipsAI** for entirely local transcript-based clip discovery or **Hybrid** for local candidates with FreeLLMAPI context review. First use of Faster Whisper may download the selected model.

The EXE includes its Python runtime, FFmpeg, ffprobe and Deno. Docker, WSL, separate Python, Node.js and a Postiz server are optional development or alternate deployment tools. Public publishing uses a properly authorized provider account. Direct YouTube uses a Google OAuth Desktop client and the YouTube Data API. TikTok remains available through the existing Buffer path when that account and delivery configuration allow it.

## Check the download

In PowerShell, run `Get-FileHash -Algorithm SHA256 .\MindCut-Studio-Setup.exe` and compare it with `SHA256SUMS.txt`. This setup is unsigned.

## Recover a previous installation

Retain a copy of the previous trusted installer or of the managed application payload before upgrading. Close MindCut Studio. To recover after an incomplete update, rerun Setup 1.5.0. To return to an older build, restore the previous managed application payload from a known-good backup. Keep a separate backup of the user-data directory before reverting. Older code may ignore features added by newer builds. Publishing credentials and their matching local key files belong together.
