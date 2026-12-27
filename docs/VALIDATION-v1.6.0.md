# MindCut Studio v1.6.0 validation — December 27, 2026

## Windows package and native media checks

[GitHub Actions run #1](https://github.com/Xeno-ksu/mind-studio/actions/runs/52047719014) passed the Windows package job and the source-preview job.

- Tested commit: `3e6296e627f1328cc89b0b94deecbde69228f0ad` (before the subsequent documentation and screenshot commits).
- Host: hosted Windows Server 2022 x64; NSIS compiler and pinned dependency archives.
- Bundled runtime: Python 3.14.10 x64; FFmpeg and ffprobe 9.1 Gyan essentials; Deno 2.9.8.
- The generated Setup EXE (262,712,044 bytes) passed PE/payload hash/NSIS CRC verification. Its SHA-256 was `b6a18d1fb0396389dfc2e85e73d510db9fa7fde17c0c575e87e26a8019e101e8`. This build hash identifies a test artifact, not a public release download. The NSIS launch stub is 32-bit; its bundled Python and media runtime are verified AMD64.
- Actual isolated Setup returned success and checked Windows Forms, WebView2 assemblies, native Python modules, bundled timezone data, and write/read in separate processes using dummy model and Buffer credentials.
- All 14 processor tests passed on the bundled Windows runtime. This included a real synthetic multi-cut captioned 1080×1920 export, decode/quality checks, waveform, blurred-background preview, and the file-backed graph argument regression for a generated string over the Windows command-line limit. The rendered source itself was short, not a 1,500-cut export.
- [Downloadable build receipt and install log](https://github.com/Xeno-ksu/mind-studio/actions/runs/52047719014/artifacts/17950753684) are temporary Actions evidence, not the installer. No real social-provider requests or personal keys were used.

## Source UI screenshot

The separate Linux source-preview job started the actual application with a fresh test profile, verified HTTP 200, and captured the Studio screen in Chromium at 1440×1000. [Screenshot](screenshots/studio-v1.6.0.png). This shows the source UI, not the native Windows window or a real project. The FFmpeg readiness banner is visible because the isolated preview was not configured as a desktop installation.

## Previous source regression

The December 10 v1.6.0 source update passed 228 Python tests (including one Windows-only skip) and 78 JavaScript tests on Linux, plus a real captioned portrait export.

## Remaining release gates

- [#2](https://github.com/Xeno-ksu/mind-studio/issues/2): open and test the normal installed shortcut on a fresh Windows 11 desktop; import a local recording and imported timings in Manual mode, inspect the clip and timeline after restart, and exercise a genuinely dense native render.
- [#3](https://github.com/Xeno-ksu/mind-studio/issues/3): review the corresponding source and redistribution terms for bundled dependencies and complete distribution notices before publishing the executable.
- [#4](https://github.com/Xeno-ksu/mind-studio/issues/4): test actual Settings/Accounts key paste/autosave/navigation on Windows and real provider authentication separately with authorized account credentials.
- The binary has not been published. No Windows 11 interactive desktop, live YouTube download, live API authentication, publishing, or real-world viral-performance guarantee is established by this run.
