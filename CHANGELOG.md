# Changelog

## Unreleased

- Include the app's MIT license in the Windows installer payload and verify the staged license, README, and requirements hashes.
- Add a GitHub Actions workflow for isolated native setup, FFmpeg regression tests and an actual clean source-UI screenshot; validation and public binary redistribution review are tracked in Issues #2 and #3.
- Clarify v1.6.0 release availability, backup limits and credential portability in the README and Windows guide.
- Load Windows export filter graphs from a file so timelines with many cuts do not exceed the Windows command-line limit.

## 1.6.0

- Put source intake, caption previews, and live processing on one Studio screen.
- Add project grid and list views, source duplicate indicators, segment playback, and a source clip map.
- Add an editor clip rail, adjustable inspector, safe-zone overlay, and speech markers.
- Save Assistant conversations locally and add an Automation view for real worker states and publishing policy.
- Add platform, date and measurement-window filters to performance charts and a weekly publishing calendar.
- Show verified account sync times and local system readings. Protect newly saved Windows credentials with DPAPI.

## 1.5.0

- Add a source canvas, a scrub-and-trim timeline and a live composition preview to the clip editor.
- Frame separate camera and gameplay regions, adjust the camera share and render portrait or landscape MP4s.
- Keep captions, edits and saved previews available on older clips.
- Reuse eligible local YouTube sources from previous projects. Preserve partial transfers for retry.

## 1.4.0

- Use the FreeLLMAPI desktop endpoint on port 31415. Recognize the former loopback preset for saved desktop profiles while keeping custom endpoints editable.
- Add ClipsAI-compatible local discovery and Hybrid editorial review. Reuse timestamped transcripts and retain edited clips when analysis modes change.
- Add optional speaker-aware cropping with a fixed-crop fallback.
- Fix the Windows startup deadlock by replacing the worker's standard-input parent watch with a Windows process handle.
- Extract remaining audio once and commit speech chunks in timeline order. Display saved word counts, phase timings and decoding speed.
- Retain a durable source link in each project, normalize YouTube URL variants, and protect referenced project files during cache cleanup.
- Add direct YouTube OAuth, private drafts, resumable uploads, scheduling, status checks and available video counters. Keep the existing Buffer connection for YouTube and TikTok.
- Verify pinned dependency archives, support offline Windows preparation, and resume transfers with validated HTTP byte ranges.
