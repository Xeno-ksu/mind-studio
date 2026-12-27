# MindCut Studio

A personal, local video clipping studio for psychology, persuasion, cognitive biases, emotional control, and self-mastery content. **Drag a YouTube video link into Studio to start downloading it automatically**, then find or select a passage, edit its framing and captions, and export a clean vertical MP4 with separate TikTok and YouTube Shorts copy. Pasting a link and uploading an existing local file are also supported.

**Open MindCut as a Windows app with `MindCut-Studio.exe`.** The desktop installer includes its Python runtime and media tools, opens a dedicated app window, and starts its private processing service automatically. Video processing and transcription run locally. Connect your existing **FreeLLMAPI** router for editorial AI; **manual mode works without an editorial LLM**. YouTube and TikTok scheduling use your connected Buffer channels, with an optional autopilot for new projects.

Maintained by [Xeno-ksu on GitHub](https://github.com/Xeno-ksu). Report bugs in [MindCut Studio Issues](https://github.com/Xeno-ksu/mind-studio/issues).

![MindCut Studio v1.6.0 workspace with source intake, processing stages, and caption preview](docs/screenshots/studio-v1.6.0.png)

*Actual v1.6.0 source UI captured in an isolated Linux browser smoke test. The first-run setup banner reflects the clean test environment, not a Windows installer screenshot. No personal projects or credentials are shown.*

## Latest update — v1.6.0

MindCut Studio now has a unified Studio workspace, a richer editor, and more transparent local processing.

- **Studio:** source intake, caption preview, processing progress, project grid/list, duplicate-source indicators and clip map.
- **Editor:** clip rail, adjustable inspector, safe-zone overlay, speech markers and word-level caption editing.
- **Assistant and automation:** saved local conversations, actual worker states, and explicit publishing policy.
- **Performance:** platform/date/measurement-window filters and weekly calendar.
- **Windows reliability:** newly saved keys use Windows DPAPI; the FFmpeg edit graph is read from a file on Windows to avoid the command-length limit.

**Validation:** the December 10 source patch passed 228 Python tests and 78 JavaScript tests on Linux, including a real captioned portrait export. On December 27, the [Windows installer validation workflow](https://github.com/Xeno-ksu/mind-studio/actions/runs/52047719014) built the x64 payload, completed isolated Setup on Windows Server 2022, verified bundled FFmpeg 9.1 and fixture-key persistence, and passed all 14 processor tests (including a real captioned portrait export). See [the test report](docs/VALIDATION-v1.6.0.md) for the exact tested revision and limits. The interactive Windows 11 desktop check and dependency redistribution review remain open; the source preview is not a downloadable installer.

### Known issues and release checklist

- [#2 Windows x64 installer and native export validation](https://github.com/Xeno-ksu/mind-studio/issues/2)
- [#3 Third-party redistribution review](https://github.com/Xeno-ksu/mind-studio/issues/3)
- [#4 Windows model and Buffer key UI persistence](https://github.com/Xeno-ksu/mind-studio/issues/4)

See [the changelog](CHANGELOG.md) for prior fixes and [Windows setup and backup](docs/WINDOWS_APP.md) for the correct data paths.

## Start with the Windows app

**v1.6.0 source snapshot.** This repository does not include a prebuilt v1.6.0 Windows installer. Use [Windows source setup](#optional-windows-source-setup) or see [how to build the installer](windows/packaging/README.md).

1. Run **`MindCut-Studio-Setup.exe`**. It installs MindCut for your Windows account. It checks Microsoft Edge WebView2 and the Visual C++ x64 Runtime, and offers their official installers with your confirmation if needed. Those Microsoft prerequisite installers may request administrator permission.
2. Open **MindCut Studio** from its shortcut. The installed executable is **`MindCut-Studio.exe`**.
3. Keep your existing FreeLLMAPI service running. In MindCut **Settings**, choose **Use FreeLLMAPI**, enter your unified key from FreeLLMAPI’s **Keys** tab, and **Save settings**. The standard native Windows connection is `http://localhost:31415/v1`, route `auto`, response mode **JSON object**; change the port if you published a different one.
4. Run **Test saved connection**, then **Test saved generation**. Drop a YouTube link into **Studio** to begin.

The Windows app includes Python and FFmpeg, so these do not need separate installation. No browser-address or terminal step is required. Docker is not required for the Windows app. Use FreeLLMAPI Desktop for editorial AI, or choose Manual mode without an LLM. Whisper model weights download on first use.

Read [Windows app setup](docs/WINDOWS_APP.md) for the full guide, backup locations, and closing behavior. The installer is unsigned. The v1.5.0 launcher, bundled media pipeline, and composition exports were tested on Windows.

## What is included

| Area | Working behavior |
| --- | --- |
| Windows desktop | Per-user installer, dedicated application window, bundled runtime and media tools, automatic internal startup, and persistent user data. |
| Sources | Drag or paste a YouTube link to start its download; or upload an existing MP4, MKV, MOV, WebM, M4V, or AVI. The backend also supports public direct-video URLs. |
| Editorial workflow | Psychology Scout, Editorial Critic, Hook & Metadata Writer, and Publishing Strategist, coordinated by ordinary application code. |
| Transcript editor | Select boundaries by actual words, correct individual caption words, remove selected words, inspect the source, and see a real audio waveform. |
| Video editor | Source canvas, scrub-and-trim timeline, live composition preview, adjustable crop and blur, and separate camera and gameplay regions. Includes pause trimming, caption styling, a hook overlay, and speech loudness normalization. |
| Studio and projects | Import, watch processing and preview captions in one place. Switch between grid and list views, spot duplicate sources, and inspect clips on the source timeline. |
| Assistant and automation | Resume locally saved Assistant conversations, monitor active jobs, and review the publishing policy before enabling autopilot. |
| Performance and calendar | Filter results by platform, date and measurement window; review scheduled posts on the weekly calendar. |
| Reusable styles | Three built-in presets and saved personal presets. |
| Exports | Verified portrait (1080×1920) and landscape (1920×1080) H.264/AAC MP4, ASS and SRT subtitles, platform copy, and edit recipe. The app adds no watermark. |
| Recovery | Project history, persistent checkpoints, real progress, per-clip errors, cancel, retry, resume, and stale-export protection. |
| Connected accounts | Sync your real YouTube and TikTok channels through your personal Buffer API key. Account authorization takes place in Buffer's platform connection flow. |
| Automatic scheduling | Upload approved final clips to your configured media storage, then hand a timed post to Buffer's cloud queue. Current-revision checks, durable receipts, cancellation, and duplicate protection. |
| Autopilot | Explicitly opt in to automatically schedule verified exports from projects created after you enable it. Choose the channels and publishing defaults first. |
| Timing | Compare observations for the same channel and measurement window. Rotate honest timing experiments while data is limited. Optional Buffer metrics collection checks freshness; manual observations remain available. |

The Viral Score is an editorial heuristic, not a probability of going viral. The app can return fewer clips than requested when the source lacks enough distinct qualifying moments. Fixed crop and blurred background are implemented; speaker tracking is not.

## Updating v1.6.0

This source update fixes exports with many cuts on Windows: FFmpeg reads the edit timeline from a file instead of receiving it as one long command. See the [changelog](CHANGELOG.md) for the v1.6.0 features and subsequent fixes.

- **Working from a Git clone:** Close MindCut and back up your [project data](#files-history-and-backup). In a clean checkout of `main`, run `git pull --ff-only origin main`. If Git reports local changes or diverged history, save your work before resolving it; do not reset or delete your checkout.
- **Using an installed EXE:** A Git pull does not update the installed app. A new Setup EXE must be built and tested separately. The source update passed automated tests and a captioned export on Linux; the updated Windows installer has not been verified.

## Optional Docker setup

The source package also includes Docker configuration for users who prefer to run MindCut in a container. This is a separate launch option from the Windows app. With Docker Desktop running, extract the source package and run **`Start-Docker.bat`**; use **`Stop-Docker.bat`** to stop it while preserving its volumes. The Docker edition opens its browser interface and connects to an existing host-published FreeLLMAPI router through `host.docker.internal`.

Follow [Docker and FreeLLMAPI setup](docs/DOCKER_SETUP.md) for its environment settings, persistent volumes, startup, and troubleshooting.

## Optional Windows source setup

Use this section when running the Python source directly rather than using the packaged Windows app. The source launcher opens **http://127.0.0.1:8000** in your browser; it uses the local environment's initial model settings.

### 1. Install Python and FFmpeg

Install **64-bit Python 3.12 or 3.11** from [Python's Windows downloads](https://www.python.org/downloads/windows/). Enable the Python launcher or add Python to PATH during installation.

Use the Windows executable-build links on the [official FFmpeg download page](https://ffmpeg.org/download.html). Extract the build to a stable folder, such as `C:\ffmpeg`, and add its `bin` folder to your **user PATH**. Both `ffmpeg.exe` and `ffprobe.exe` must be available. Use a modern build supporting file-backed FFmpeg filter graphs (the installer pins FFmpeg 9.1), H.264 encoding, and the ASS/libass subtitle filter.

Open a new PowerShell window and verify:

```powershell
py -3.12 --version
ffmpeg -version
ffprobe -version
```

If using Python 3.11, replace `-3.12` with `-3.11`.

### 2. Install the project dependencies

Clone the project from GitHub in a writable folder:

```powershell
git clone https://github.com/Xeno-ksu/mind-studio.git
cd mind-studio
```

If you downloaded a source ZIP, extract it and open the extracted folder instead. Double-click **`Setup-MindCut.bat`** or run this command in PowerShell:

```powershell
.\Setup-Windows.ps1
```

The script creates `.venv`, installs `requirements.txt`, and creates `.env` from `.env.example` if needed. The requirements include yt-dlp's matching YouTube helper scripts and a packaged **Deno JavaScript runtime**. The script checks for FFmpeg and Ollama; it does not install those applications or download model weights.

If your PowerShell policy prevents running the script, these equivalent commands install the application without changing that policy:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Skip the last command if you already have a configured `.env`.

**Compatibility:** keep the `av>=14,<17` requirement. Real transcription was verified with **faster-whisper 1.2.1 and PyAV 16.1.0**. PyAV 19.0.2 removed an argument used by that faster-whisper release and failed in the actual integration check. Details are in [Validation](docs/VALIDATION.md).

### 3. Configure local editorial AI

Install Ollama using its [official Windows instructions](https://docs.ollama.com/windows), then download the configured default model:

```powershell
ollama pull llama3.2:3b
```

The model is listed in the [official Ollama model library](https://ollama.com/library/llama3.2:3b). In MindCut's **Settings**, use:

| Setting | Value |
| --- | --- |
| Provider | Ollama |
| Base URL | `http://127.0.0.1:11434` |
| Model | `llama3.2:3b` |
| API key | Empty for a normal local Ollama installation |

Use **Test connection**. Ollama's Windows application normally runs in the background; a CLI-only installation can be started with `ollama serve`. The same configured model serves all four editorial roles. A successful connection check establishes availability, not editorial quality; review the resulting clips and copy.

You can skip this step initially and select **manual mode** when creating a project.

### 4. Launch

Double-click **`Start-MindCut.bat`**. It starts the local server and opens the studio in your browser. Keep its console open while processing. Stop it with `Ctrl+C` in the console.

To launch directly:

```powershell
.\.venv\Scripts\python.exe serve.py --open
```

If port 8000 is occupied, change `MINDCUT_PORT` in `.env` and restart. The normal launcher binds only to your computer's loopback interface.

**No separate Node installation or frontend build is required.** `package.json` supports the development preview environment. YouTube extraction uses the Deno runtime and matching `yt-dlp-ejs` scripts installed by `yt-dlp[default,deno]`. The downloader finds the runtime inside the project's environment without requiring environment activation; it can also use an installed Node.js 22+ runtime. Settings shows YouTube dependency readiness. The [official yt-dlp EJS guide](https://github.com/yt-dlp/yt-dlp/wiki/EJS) explains these dependencies.

## Make your first clip

1. Open **Settings** and confirm the FFmpeg, ffprobe, and transcription checks. Keep Whisper on **CPU / int8** to start. The default speech model is `base`; its weights download on first use.
2. In **Studio**, choose the target clip count, duration preference, style, and whether you want AI selection or **manual mode**. Choose a short public YouTube source for the first link test.
3. **Drag the YouTube video link into the link drop area.** Dropping it creates the project and starts the download using your current settings. There is no separate manual download/upload step. You can instead paste the link and submit it, or choose local upload when the video is already on your computer. The worker downloads and transcribes while the page displays actual progress; manual mode still downloads/transcribes but leaves passage selection to you.
4. Review the project. In manual mode, add a clip by selecting its first and last transcript words. AI-selected clips also remain editable.
5. Open the clip editor. Check the source context; adjust boundaries, caption words, framing, hook, and platform copy. **Save edits** before rebuilding the preview or rendering.
6. Build or refresh the preview. Check caption readability, pacing, and framing; an old preview is labeled stale after relevant edits.
7. Use the clean MP4 render control or render the batch. The app verifies the actual output before making the export available.
8. Use **Schedule** on a current final export, choose your connected accounts, check the copy and publishing choices, and let MindCut choose the time. You can also download individual files or the export ZIP.

Changing a title or description does not retranscribe or rerender the video. Changing captions, cuts, framing, or a visible hook invalidates the affected render. A stale final export cannot be downloaded as the current version; its previous file is retained on disk.

## Connect YouTube and TikTok, then schedule automatically

Open **Accounts** in the app. Connect the intended channels through [Buffer's channel settings](https://publish.buffer.com/settings/channels), create your personal key in [Buffer's API settings](https://publish.buffer.com/settings/api), save it in MindCut, and sync your channels. MindCut lists only the real accounts returned by Buffer. Use an owner/publishing role and automatic publishing; paused channels and reminder-only configuration are not silently treated as automatic posting.

Buffer's API retrieves videos through a public HTTPS media URL. Configure an S3-compatible bucket and a public media base URL in Accounts. MindCut uploads the selected finished MP4 automatically when it processes a publishing request. You do not manually download, re-upload, or host the original YouTube source. The final MP4 becomes publicly retrievable at an unpredictable media path as part of the requested publishing handoff. Keep that asset available through publication. The app does not expose your local server or delete cloud assets automatically.

The complete storage setup is in [Publishing setup](docs/PUBLISHING_SETUP.md). A normal Buffer account and media storage configuration are necessary for these live integrations; no account is connected by default.

### One clip or autopilot

For one clip, render a verified final export, click **Schedule**, select the accounts, review the platform copy, choose the YouTube audience setting when applicable, and confirm permission to publish. Automatic timing selects an available slot; custom timing is also available. Publishing snapshots that revision and copy. Later editor changes do not alter a cloud-scheduled post: cancel the existing schedule before submitting a replacement.

For continuous use, enable **Autopilot** after choosing its channels and publishing defaults. It applies only to projects created after enablement and only to verified current exports. Turn on **auto-render** when creating a new project if you want the whole link → transcription → AI clips → final renders → scheduled posts sequence to run automatically. Autopilot does not retroactively publish your existing project library. Disable it to stop new automatic submissions; already queued or cloud-scheduled posts have separate cancellation controls.

Keep MindCut running until a post shows **Scheduled** with a real provider receipt. Once Buffer accepts the cloud schedule, it handles the posting time while your computer is off. A local **Queued** or **Uploading** status has not yet reached that point. Provider limits, revoked authorization, or processing failures can still prevent publication; inspect the status after the due time.

### How the time is chosen

Each channel has its own evidence. MindCut compares views at the configured measurement age (48 hours initially), requires enough comparable observations before ranking tested hours, and maintains the configured gap between posts. Until then it rotates the initial hours **12:00, 18:00 and 21:00** in the configured audience timezone, initially **Asia/Manila**. These are editable starting experiments, not a guaranteed universal best time or a follower activity heatmap.

Buffer's metrics are collected only when the API returns the required values and an appropriate actual refresh timestamp. Daily metric refreshes can make a precise observation unavailable; the app records that limitation instead of treating an old lifetime total as a fresh 48-hour result. You can enter a real timed observation in Publishing. Content quality and topic still confound posting-time comparisons; recommendations remain tentative.

See [Buffer's scheduling documentation](https://developers.buffer.com/guides/posts-and-scheduling.html) and [its API overview](https://support.buffer.com/en-us/articles/using-buffers-api-GtIYIQilz5) for service capabilities and plan limits. This implementation uses Buffer's supported connection path instead of presenting a private TikTok developer app as a ready public uploader.

### Captions and cuts

Each transcript word keeps its original source timing and stable ID. When silence or explicit word removals create cuts, the media pipeline remaps every retained word onto the edited timeline. Captions, zoom, and overlays use that same output timeline.

Caption spelling corrections must remain a single word so timing stays meaningful. To remove speech, use the removal control rather than replacing a word with a blank. The original transcript remains unchanged. Silence trimming only cuts eligible gaps between spoken words, using audio silence detection when available. Review the result because natural pauses and emphasis can still matter.

### Manual mode and imported word timings

Manual mode transcribes the source and lets you choose clips without an editorial model. It does not invent Viral Scores or automatically create a posting strategy. You can fill copy yourself, or configure an LLM and explicitly regenerate metadata later.

You may also supply a UTF-8 JSON transcript with existing **word-level source timestamps** during project creation. It replaces speech recognition for that job. A top-level array or an object with a `words` array is accepted:

```json
{
  "words": [
    {"id": "w000001", "start": 0.30, "end": 0.65, "text": "Pause"},
    {"id": "w000002", "start": 0.70, "end": 1.05, "text": "before"},
    {"id": "w000003", "start": 1.10, "end": 1.30, "text": "you"},
    {"id": "w000004", "start": 1.35, "end": 1.80, "text": "react."}
  ]
}
```

The example illustrates the format; replace it with timings that match your actual audio. IDs must be unique, timestamps ordered and within the source, and each end greater than its start. Plain text and SRT files are not accepted as word-aligned imports.

## Settings and optional providers

Settings saved in the dashboard override initial `.env` defaults. New project defaults affect new projects; existing clips retain their saved settings.

- **Speech recognition:** choose Whisper model, device, compute type, and optional source language. CPU/int8 is the default. For NVIDIA acceleration, install the dependencies described in the [faster-whisper GPU instructions](https://github.com/SYSTRAN/faster-whisper#gpu), then select `cuda` with a compatible compute type. GPU execution was not tested for this release.
- **OpenAI-compatible models:** select the compatible provider and enter its actual base URL, model name, and optional backend API key. A local server commonly exposes a `/v1` base URL. Remote endpoints must use HTTPS. The implementation supports chat completions and validated JSON responses; provider compatibility varies.
- **Local versus remote:** source processing and transcription remain local. Choosing a remote editorial provider sends the text required by that stage to that provider. Scheduling sends the chosen final MP4 to your configured storage and its URL/copy to Buffer. The UI does not receive saved keys. Editorial provider keys reside in backend settings on disk. Publishing credentials use authenticated encryption with a separate local key; someone who can read both local files can recover them, so keep the data folder and backups private.
- **Posting experiments:** creator and audience timezones are separate. Both initially use `Asia/Manila`; the audience timezone is explicitly unconfirmed until you confirm it. Posting windows and spacing are editable experiments, not proven reach rules.
- **Performance:** the original Performance view records manual platform observations. Publishing keeps channel-specific timed observations for automatic scheduling and attempts supported, fresh Buffer metric reads. Neither is a live follower activity heatmap, and there is no live topic research adapter.

## Files, history, and backup

The Windows desktop app stores projects and settings in `%LOCALAPPDATA%\MindCut Studio\data`, with model downloads in its sibling `models` folder and the desktop log in `logs\desktop.log`. Its installed program files live separately under `%LOCALAPPDATA%\Programs\MindCut Studio`. The Docker edition uses persistent named volumes. The direct Python source setup defaults to `data` beside the application. These data folders contain `studio.sqlite3`, saved settings, transcript cache, and project folders with sources, transcripts, previews, renders, and edit plans. An absolute `MINDCUT_DATA_DIR` environment setting can choose another location before first launch.

For backup, stop the app and copy the **entire data folder**, plus your `.env` if you use it. Include `publishing.sqlite3`, `publishing.enc` and its matching `publishing.key`. Restore it to the original configured location. Existing source records use absolute paths; moving an established data folder to a different path is not yet an automatic migration. Keep configuration backups private because they contain API credentials. On recovery, an uncertain cloud submission is flagged for review rather than automatically sent again.

The export ZIP contains current verified MP4s, SRT/ASS subtitles, copy in JSON and text, edit recipes, and `project.json`; a generated posting plan is included when available. It omits stale exports and does not contain the original source video. The manifest is an edit recipe, not a one-click project restoration/import feature.

## Recovery and practical limits

| Situation | What to do |
| --- | --- |
| FFmpeg or ffprobe missing | Install both, reopen the terminal so PATH updates apply, and restart the app. |
| Model unavailable | Check Settings, start the model server, and test the connection. Existing transcripts remain available for manual selection. |
| Malformed editorial response | The client tries at most three times per call. Try a model with stronger structured output or adjust the model timeout/output budget. |
| Interrupted or cancelled job | Resume it from the project controls. Completed checkpoints and successful exports are kept. |
| Render failed | Inspect the clip error, adjust the relevant edit, and retry that clip. Other verified exports remain usable. |
| YouTube dependency missing | Rerun setup so the matched EJS scripts and Deno runtime are installed; refresh Settings readiness. |
| YouTube unavailable | Check that the video is public and accessible; update the project's downloader dependencies when the site changes. Restricted or unavailable sources produce a clear error. No automatic sign-in or cookie extraction is performed. |
| Caption alignment needs improvement | Correct individual text, change boundaries, or use better word timings; do not invent timing for replacement sentences. |

Default upload limit: **4 GiB**. Direct-download limit: **8 GiB**. Source processing limit: **four hours**. The dashboard/API accepts clip selections up to **three minutes**, with a default editorial preference of **20–60 seconds**. AI requests target **1–10** clips; a project can hold up to **30** manual/approved clips, while a generated posting plan supports up to **10**. One heavyweight job runs at a time. These are application limits, not statements of TikTok or YouTube platform limits.

Live streams, background-music mixing, speaker tracking, arbitrary webpage extraction, and shared multi-user hosting are not implemented. Public automatic publishing needs the configured Buffer and media-storage services. The app adds no watermark and does not remove one already present in the source.

To update YouTube support while keeping its helper versions matched:

```powershell
.\.venv\Scripts\python.exe -m pip install --upgrade "yt-dlp[default,deno]"
```

## Development and validation

Install `pytest` in the project environment and run the Python and JavaScript suites from the project folder. Keep FFmpeg and FFprobe on PATH for the integration tests.

```powershell
$env:MINDCUT_DATA_DIR = Join-Path $env:TEMP ("mindcut-tests-" + [guid]::NewGuid())
$env:HF_HOME = Join-Path $env:MINDCUT_DATA_DIR "models"
.\.venv\Scripts\python.exe -m pip install pytest
.\.venv\Scripts\python.exe -m pytest tests
node --test tests/*.mjs
```

On macOS/Linux, install Python and FFmpeg, then run `bash start.sh`; use `.venv/bin/python` for the equivalent commands. The tested development environment was Linux with Python 3.12. Windows launch scripts are provided but were not executed on Windows during this build.

Read [Architecture](docs/ARCHITECTURE.md) for module boundaries and job behavior, and [Validation](docs/VALIDATION.md) for exactly what was exercised. The version 1.2.1 key-saving update passes 174 Python tests and 36 Node tests; actual browser and fresh-process checks confirm credential persistence. The earlier validation also includes genuine local ASR and a complete manual upload-to-export flow with cancellation/resume. Live YouTube metadata lookup succeeded, but the full transfer was refused from this test environment. Editorial responses and publishing-service boundaries use explicit mocks; live model quality and live social publication require your configured services. You can try the local editor with your own video using [the manual editing walkthrough](examples/README.md).
