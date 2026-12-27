# MindCut Studio for Windows

MindCut opens as a normal Windows application. Run **MindCut-Studio-Setup.exe** once, then launch **MindCut Studio** from its shortcut. The installed executable is **MindCut-Studio.exe**.

The desktop package includes its Python runtime, video tools, and application packages. You do not need to install Python, FFmpeg, or Ollama separately to use this package with your existing FreeLLMAPI router. The installer checks the Microsoft WebView2 and Visual C++ runtimes and can offer their official installers if needed. Both MindCut and FreeLLMAPI Desktop can run directly on Windows with Docker stopped.

## Install and open

1. Run **MindCut-Studio-Setup.exe** on 64-bit Windows.
2. Follow the per-user installer. The default installation folder is `%LOCALAPPDATA%\Programs\MindCut Studio`.
3. If **Microsoft Edge WebView2 Runtime** or the **Microsoft Visual C++ x64 Runtime** is missing, the installer offers to download and launch the corresponding official Microsoft installer. This needs an internet connection and your confirmation. Review the Microsoft installer's terms and prompts. It may request administrator permission, even though MindCut itself installs for your Windows account.
4. Open **MindCut Studio** from the Start menu or the shortcut created by the installer.

The app opens its own window. It starts its internal processing service automatically on a private loopback port; there is no browser-address or terminal step. The port is selected automatically for each launch and is not exposed to other computers.

WebView2 draws the app's interface; the Visual C++ runtime supports compiled processing dependencies. Microsoft documents these prerequisites in its [WebView2 deployment guide](https://learn.microsoft.com/en-us/microsoft-edge/webview2/concepts/distribution) and [Visual C++ Redistributable download page](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist?view=msvc-170). The installer obtains any missing Microsoft prerequisites from their official download locations.

## Update an existing installation

Close MindCut Studio and make a private backup before updating. The current v1.6.0 repository is a source snapshot; a new verified Setup EXE is not yet published. When a verified installer is listed on [GitHub Releases](https://github.com/Xeno-ksu/mind-studio/releases), download the named **MindCut-Studio-Setup.exe**, verify its SHA-256 against the release notes, then run Setup. It updates the existing per-user installation; you do not need to uninstall the previous version first. Do not confuse source ZIPs or the installed launcher with the Setup installer.

Projects, settings, saved keys, publishing state and downloaded models remain in the separate `%LOCALAPPDATA%\MindCut Studio` folder. After opening the updated app, use Settings and Accounts to save any keys that the previous version did not successfully retain.

The updated desktop window uses the MindCut icon and a stable Windows application identity. Setup refreshes the desktop and Start menu shortcuts with the matching identity. If an old Python shortcut remains pinned on your taskbar, unpin that old item and pin the updated **MindCut Studio** shortcut from Start. An existing pinned shortcut can retain its previous Windows icon information.

## Connect your existing FreeLLMAPI

Keep FreeLLMAPI running. In MindCut, open **Settings** and click **Use FreeLLMAPI**. This fills the standard connection details; confirm the published port if you changed it in your own installation.

| MindCut setting | Value for a standard local FreeLLMAPI installation |
| --- | --- |
| Provider | OpenAI-compatible API |
| Base URL | `http://127.0.0.1:31415/v1` |
| Model name or route | `auto` |
| API key | Your **unified key** from FreeLLMAPI's **Keys** tab |
| JSON response mode | JSON object |

The address in this settings field is the connection to FreeLLMAPI. You continue working inside the MindCut desktop window.

The documented FreeLLMAPI API port is `31415`. If you published a different Docker host port, use that port in the base URL. For example, a router published on host port `4010` uses `http://localhost:4010/v1` from this Windows app. `host.docker.internal` is used by the optional MindCut Docker edition; the native Windows app reaches the host through `localhost`.

Copy the unified key from FreeLLMAPI rather than entering an individual provider key into MindCut. The `auto` route follows your active fallback chain and routing choices in FreeLLMAPI. To use a specific model or named chain, choose an identifier returned by **Load provider models**. These behaviors are described in the [FreeLLMAPI API reference](https://github.com/tashfeenahmed/freellmapi/blob/main/docs/en/api/01-rest-api.md).

Choose **Use FreeLLMAPI** and check the connection address before pasting the unified key. The model connection saves after a short pause when you paste or change the key. Wait for **KEY SAVED** and “Saved on this computer. Your key is applied to new model requests.” You can also click **Save model connection** beside the key to save explicitly. The password field clears only after a successful save; MindCut never displays the saved key back in the form.

Version 1.2.2 reads the saved settings back from disk before confirming success and records when the key was saved. Saving the model connection no longer revalidates unrelated older transcription or project-default settings. Reopening Settings reports whether the currently applied key is saved on this computer.

**Test connection**, **Test generation**, and **Load provider models** first apply any pending model connection changes. The generation test checks whether the selected route can produce a schema-valid JSON response; it sends a small synthetic prompt and uses a small amount of your provider quota. A local saved status confirms the settings were stored; the connection and generation tests separately check the provider. Use **Save settings** for the other processing and interface defaults.

The JSON response mode is configurable because the models behind a router can differ. MindCut validates the returned data locally in every mode. A successful generation test verifies a small response; it does not measure the quality of a complete editorial review.

Changing the provider or destination requires a replacement key or an explicit choice to clear the previous key. The FreeLLMAPI preset marks a previous key for clearing when it changes the destination.

## Create your first clip

1. Confirm **Settings → System readiness** shows the media tools are available.
2. Keep transcription on **CPU / int8** initially. The `base` Whisper model downloads its weights on first use, then reuses the saved model cache.
3. Return to **Studio**, select the clip count and style, then drag a YouTube video link into the drop area. Pasting a link is also supported.
4. Watch the actual download, transcription, and editorial progress. You can cancel, retry, or resume a project from its controls.
5. Review the proposed clips, edit captions or framing, and build a preview.
6. Render the final clips. Use **Schedule** to connect them to your configured publishing workflow.

Pasting or typing a valid YouTube link now shows a source card with the thumbnail, title and channel when YouTube supplies that information. Click **Preview video** to play it before starting the import. Dropping a YouTube link still starts the automatic download; the preview card remains available while the job runs. **Open on YouTube** provides a fallback when a creator or YouTube blocks embedded playback. A preview lookup failure does not prevent importing the link.

After the source download is ready, the next preview opens the imported video file from your computer. An already-open YouTube preview is left playing until you close or reopen it. This feature previews linked YouTube sources; it does not change the file-upload workflow.

The original source video, transcription, and rendering stay on your computer. Editorial requests send the required transcript text to FreeLLMAPI, which may route that text to its configured cloud providers.

For a local editing check, choose a video on your computer. Manual mode lets you select passages without using an editorial model. See the [manual editing walkthrough](../examples/README.md).

## YouTube and TikTok publishing

Open **Accounts** and connect the intended channels through Buffer. Paste your personal API key into **Buffer connection**. A paste saves immediately; typing saves after a short pause. Check the status below the key for confirmation. **Save API key** saves or retries explicitly, and **Sync connected accounts** first saves the current key before contacting Buffer. Saving a key works even when the final-clip storage fields are unfinished.

Saved secrets are not displayed back in the form. A blank key field after reopening Accounts keeps the saved key. If saving fails, the key stays available in the current form so you can correct the problem and retry. The saved status confirms local storage; a successful account sync separately confirms Buffer accepts the key.

Version 1.2.2 decrypts and reads back the saved Buffer configuration before confirming success, records when the key was saved, and lets a key-only save proceed independently of unrelated existing scheduling, storage or autopilot settings.

Follow the built-in setup guide to configure storage for the finished videos, then use **Save connections**. The app uploads approved final MP4s and submits their cloud schedules automatically.

Keep MindCut open until a post shows **Scheduled in cloud** with a provider receipt. Once Buffer has accepted the schedule, closing MindCut does not cancel that cloud schedule. A post still marked **Queued** or **Uploading** needs MindCut running to complete its handoff.

For new projects to run from source link through scheduled clips, configure the accounts, enable **Autopilot**, and choose **auto-render** when creating those projects. Autopilot starts off and does not automatically publish projects created before enablement.

See [Publishing setup](PUBLISHING_SETUP.md) for the account and storage configuration.

## Closing the app

Closing the window asks you to confirm. Confirming closes MindCut's internal service and stops local processing and its local publishing worker. Completed work remains saved. Reopen MindCut to inspect or resume an interrupted project.

Keep the app open during download, transcription, editing operations, rendering, and any unfinished publishing handoff. Closing MindCut does not close your separate FreeLLMAPI service or Docker Desktop.

## Files and backup

| Item | Default location |
| --- | --- |
| Installed app and bundled runtime | `%LOCALAPPDATA%\Programs\MindCut Studio` |
| Projects, settings, transcripts, exports, publishing state | `%LOCALAPPDATA%\MindCut Studio\data` |
| Downloaded model cache | `%LOCALAPPDATA%\MindCut Studio\models` |
| Desktop log | `%LOCALAPPDATA%\MindCut Studio\logs\desktop.log` |
| Embedded window profile | `%LOCALAPPDATA%\MindCut Studio\webview` |
| Installation check log | `%LOCALAPPDATA%\MindCut Studio\logs\install-check.log` |

The desktop launcher chooses these locations automatically. Advanced environment overrides can change the effective paths when explicitly configured.

Before making a backup, close MindCut and copy the entire `%LOCALAPPDATA%\MindCut Studio` folder. The data includes local API credentials and publishing encryption material, so store your backup privately. Restore to the original configured path; project records can contain absolute media paths. Copy any referenced source media outside this directory too. The project's export ZIP contains deliverables, not all source media or project state; it is not a full restore backup. Newly saved Windows credentials are protected with Windows DPAPI; keep the backup private, and plan to re-enter provider keys on a different computer or Windows identity if the saved keys cannot be decrypted.

The installer updates the application files separately from your data. Uninstalling the app preserves the separate project and model folders. It also leaves any accepted cloud publishing schedules intact; use the queue's cancellation controls for those schedules.

## Troubleshooting

| Symptom | Action |
| --- | --- |
| The desktop window cannot start because WebView2 is missing | Install Microsoft's WebView2 Runtime through the installer prompt, then reopen MindCut. |
| Windows reports a missing Visual C++ runtime or `MSVCP140` / `VCRUNTIME140` component | Run the MindCut installer again and complete its Microsoft Visual C++ x64 prerequisite step. Microsoft's installer may request administrator permission. |
| An old Python icon remains pinned after updating | Unpin the old item and pin **MindCut Studio** from the updated Start menu shortcut. Setup updates the desktop and Start menu icons; existing taskbar pins can retain old shortcut information. |
| FreeLLMAPI connection fails | Check that your router or its Docker container is running, that its port is published to the Windows host, and that the saved API address and unified key are correct. |
| The connection works but generation fails | Check available models, free-tier quotas, and the active routing chain in FreeLLMAPI. Try a capable model and repeat the generation test. |
| First transcription appears slow | The first use downloads model weights. Check progress and keep the app open; subsequent runs reuse the model cache. |
| A YouTube video is unavailable | Check the source's public availability. The app reports download failures; this package does not bypass service restrictions. |
| An operation stopped when you closed the app | Reopen the project and resume it. Verified completed outputs are retained. |
| A startup error needs investigation | Read `%LOCALAPPDATA%\MindCut Studio\logs\desktop.log`. Remove any sensitive information before sharing logs. |

## Build and validation status

This is an unsigned personal build. Windows may display an unrecognized-publisher notice.

Earlier packages were assembled and checked in development environments. The current Windows validation workflow separately exercises the installer and bundled media runtime; it does not prove that the desktop window works on every Windows 11 PC. See the current [validation issue](https://github.com/Xeno-ksu/mind-studio/issues/2) for remaining checks. Live FreeLLMAPI access, YouTube downloads, and social publication still depend on the configured services and their availability. See [Validation](VALIDATION.md) for the checks actually completed.
