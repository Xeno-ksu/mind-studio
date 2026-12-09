# MindCut Studio release notes

## 1.5.0

Use the clip editor's source canvas and timeline to frame and trim a clip. Camera + gameplay arranges two crops from the same source. Portrait places the camera above gameplay and landscape places it on the left. Render a fresh preview to verify captions and cuts before exporting.

## 1.4.0

See the changelog and integration audit in the release bundle. The Windows package targets FreeLLMAPI Desktop on port 31415.

## 1.2.2 — Verified key saving, desktop icon and YouTube source preview

- FreeLLMAPI model-connection saves validate only that connection, so unrelated older transcription or project-default values cannot block the key save. The app reads the saved settings back from disk before confirming success and retains a saved timestamp.
- Buffer key-only saves work independently of existing storage, scheduling and autopilot configuration. The app decrypts and reads the saved configuration back before confirming success, and the saved key status and timestamp survive reopening Accounts.
- The native desktop window receives the bundled MindCut icon through pywebview's supported icon option. The launcher, running app, desktop shortcut and Start menu shortcut share one stable Windows application identity. Existing taskbar pins that still show Python should be unpinned and replaced with the updated MindCut shortcut.
- Valid pasted or typed YouTube links show a source card with a title, channel and thumbnail when available. **Preview video** opens a player only when clicked; **Open on YouTube** remains available if embedded playback is blocked. Dropped links still download automatically, and the preview stays available during import and processing. Once the imported source file is ready, opening the preview uses that local video.
- A failed YouTube metadata or embedded-player request does not block the import workflow.
- Before completing installation, Setup now exercises real model-key and Buffer-key saves using unusable fixture keys in a new temporary directory. A separate process verifies that they can be read back. Setup also checks the bundled timezone database and icon and verifies both shortcut identities. Existing user data is not loaded or modified by those self-checks.

Close MindCut Studio, extract the new ZIP, then run **MindCut-Studio-Setup.exe**. The installer updates the application while preserving the separate project, settings, credential and model folders. Save any keys that the previous version did not retain, wait for the saved confirmation, then reopen Settings or Accounts to confirm the status. Connection tests and account sync separately check acceptance by FreeLLMAPI or Buffer.

Source regression tests and package integrity checks run on Linux. Native Windows installation, taskbar appearance and live provider authentication require the Windows environment; they are not represented as completed native tests by this release's build receipt.

## 1.2.1 — API connection saving

- The FreeLLMAPI unified key saves after a short pause when entered, with a visible saved or failure status next to the model connection. **Save model connection** remains available for an explicit save or retry.
- Model connection tests, generation tests and loading provider models apply pending connection changes before using the provider.
- Pasting a Buffer personal API key saves it immediately; typing saves after a short pause. **Save API key** can save or retry explicitly. Account sync saves the current key before contacting Buffer.
- Buffer key saving is separate from final-clip storage settings, so incomplete storage setup does not block saving a key.
- Saved secrets remain hidden. A blank secret field keeps the existing saved key, and a failed save reports the problem without discarding the entered key.
- Pending key changes are protected during quick navigation. Reloading or closing the page while a key save is pending triggers an unsaved-change warning; wait for the saved confirmation before closing the app.
- Setup updates the existing per-user installation and keeps the separate projects, settings, saved credentials and downloaded model folders.

Close MindCut, extract the new ZIP, and run **MindCut-Studio-Setup.exe**. Open Settings and Accounts after updating to save any keys the previous version did not retain. A saved status confirms local persistence; use the connection test or account sync to check that the service accepts the key.

The package is built on Linux with Windows binaries and packages. Installer archive, payload and source checks are separate from native Windows execution; this build environment does not perform a Windows installation test.
