# Windows installer build

This directory builds the Windows x64 runtime and NSIS installer on Windows. Setup vendors its private Python and pinned wheels.

## Rebuild from the locked inputs

Install the native Windows NSIS compiler. Use `MINDCUT_MAKENSIS` for a nondefault compiler path. Supply the same `--build-dir` to each command. The default workspace-local build folder is `..desktop-build`.

```powershell
python windows/packaging/build_windows.py prepare --offline
python windows/packaging/build_windows.py assemble
python windows/packaging/build_windows.py verify
```

Use network preparation without `--offline` for missing official archives. With network preparation you can set `--download-timeout` and `--download-attempts`. Keep `downloads` and `wheels` in the build directory between runs. Offline preparation verifies both the length and SHA-256 of every required archive. A complete verified `.part` can be promoted into the cache.

`prepare` verifies/downloads input archives, extracts the private Python runtime, vendors wheels, relocates wheel script binaries into `runtime/bin`, writes `python314._pth`, and retains dependency licenses and provenance. `assemble` refreshes the application source, compiles the named launcher and installer, generates the exact uninstall manifest, and verifies the staged hashes and Windows PE headers.

For an application-only update with an already verified build directory, run only `assemble`. It reuses the bundled Windows runtime, wheels, media tools and NSIS compiler; no dependency downloads are needed. Versioned notices, the install marker, launcher metadata and installer metadata are refreshed. The source-freshness check includes the settings and publishing JavaScript along with their backend configuration files.

The resulting files are:

- `desktop-build/MindCut-Studio-Setup.exe`: installer to deliver.
- `desktop-build/stage/MindCut-Studio.exe`: installed launcher; it requires the adjacent `app` and `runtime` folders and is not a standalone copy.
- `desktop-build/build-receipt.json`: actual compiler output identity and static verification.
- `desktop-build/stage/dependency-origins.json`: sources, package versions, download sizes and SHA-256 hashes.
- `desktop-build/stage/installed-files.json`: exact payload file hashes.

`windows-dependencies.lock` records all resolved versions. `tested-constraints.txt` retains the main application versions exercised in the Python 3.14 validation environment. `requirements-windows.txt` also explicitly declares Windows-only dependencies that a Linux pip resolver would otherwise omit.

The sole locally built wheel is the pure Python `proxy_tools` dependency; its PyPI source archive and hash are recorded. The exact preload wheel is preferred. If missing, the builder reconstructs a deterministic wheel from the SHA-256-pinned PyPI source archive and checks the reconstructed wheel digest and size.

## Windows installation behavior

The install location is fixed at `%LOCALAPPDATA%\Programs\MindCut Studio`. A shared `Local\MindCutStudio` mutex prevents the app, installer and uninstaller from modifying the installation concurrently. The installer releases it before allowing the app to launch.

Setup extracts and validates the new application in an installation staging directory before replacing managed files. If activation fails, it moves the previous files back into place. After a successful update, the installer details report the `Previous` directory retained from that transaction. It contains application files and runtime dependencies. Projects and credentials live in the separate user data directory.

The installer includes an unmodified Microsoft WebView2 bootstrapper and offers its interactive installation only when the runtime is absent. It does not include third-party extracted Microsoft Visual C++ runtime DLLs. When the actual native dependency check indicates a missing C++ component, it asks before downloading Microsoft's current x64 redistributable directly. It verifies a valid Microsoft Authenticode signature and opens Microsoft's interactive installer so the user controls license acceptance and any administrator prompt. PowerShell is invoked with an inline command; execution policy, signature validation and certificate validation are not changed.

Before Setup reports completion, the bundled Python runs `validate_install.py`. This loads actual native processing modules, Python.NET, Windows Forms and both WebView2 assemblies, and runs the FFmpeg, ffprobe and Deno version commands. It makes no AI or social-service requests. Failure stops Setup with a log path. Microsoft prerequisite installation can require an administrator even though MindCut itself installs per user.

The check also decodes the actual MindCut icon, writes deliberately unusable model and Buffer fixture keys through the application's real save functions, then starts a second Python process to verify that both keys and their saved timestamps survive a restart. Both processes use a new temporary directory, with explicit environment isolation; existing user settings and credentials are never loaded or modified by this check. The temporary data is removed afterward. System timezone paths are disabled for the check so `Asia/Manila`, UTC and daylight-saving rules must load from the bundled `tzdata` package.

`desktop.py` sets the stable `MindCut.Studio.Desktop` AppUserModelID before UI startup and passes the bundled `.ico` through `webview.start(icon=...)`. In the pinned pywebview 6.2.1 WinForms backend, that option sets `Form.Icon` during native construction on its GUI thread. Without it, that backend extracts the icon from `sys.executable`, which is the private `pythonw.exe`. The launcher also sets the same process ID. Setup applies it to both existing `.lnk` files through the documented Shell `IPropertyStore`, commits them and reads them back before completion. Python binaries are not renamed or modified. See Microsoft's [AppUserModelID guidance](https://learn.microsoft.com/en-us/windows/win32/shell/appids) and [process identity API](https://learn.microsoft.com/en-us/windows/win32/api/shobjidl_core/nf-shobjidl_core-setcurrentprocessexplicitappusermodelid).

Uninstallation uses a generated list of installed files and nonrecursive directory removal. It verifies the installation marker/path and preserves `%LOCALAPPDATA%\MindCut Studio`, including projects, credentials, models and logs. Python launches use `-B` to avoid creating bytecode files under the installation folder.

## Validation limits

The build receipt verifies PE headers, x64 runtime binaries, staged payload hashes and NSIS archive checksums. Refer to the test report for separate Windows execution evidence. Setup accepts `/S /ISOLATED /D=<absolute test directory>` for an isolated payload and runtime check without registering shortcuts or an uninstaller. Put `/D` last.

FFmpeg source/build and license information is copied into the installed `licenses` directory. All package license metadata is retained. Verify the applicable terms before redistributing the installer outside its intended personal use.
