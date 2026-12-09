# Validation record

Validation was performed on **November 26, 2026**, in a Linux development environment. The evidence below separates actual local execution from mocked service responses and unexecuted platform checks. It is not a throughput benchmark or a guarantee of editorial quality.

## Version 1.2.2 key, icon and preview update — November 27, 2026

The full Python suite passed **199 tests** in **10.810 seconds** under Python **3.12.14** on Linux. The JavaScript suite passed **61 tests**. Exact current output is in `validation-results.txt`; version 1.2.1 output is preserved in `validation-1.2.1-results.txt`.

The isolated browser exercise used the actual application API, temporary data and unusable fixture credentials. The saved model configuration deliberately contained an obsolete Whisper compute value and an invalid audience timezone. Pasting a unified key succeeded, showed a separate masked receipt and retained that receipt after reload. The unrelated invalid saved values did not block the connection-only write. Buffer autosave succeeded while its storage URL field held an invalid value. A rapid replacement, immediate navigation to Settings and reload retained the newer Buffer key. A fresh Python process subsequently loaded both exact expected fixture credentials and confirmed both persisted flags without printing the keys.

Both credential stores now read back and compare the persisted content before returning success. Regression tests cover failed/no-op writes, legacy-invalid unrelated settings, server-owned timestamps, public settings roundtrips, endpoint-bound model credentials, revision races, environment-only keys, failed removal confirmation, drafts and masked receipts. Buffer remains in its encrypted local store; model credentials remain in the private local settings file. Provider acceptance and local persistence are separate checks; no real account credentials or publishing requests were used.

The Studio source card fetched the live title **YouTube Developers Live: Embedded Web Player Customization**, channel **Google for Developers** and thumbnail for the official embed-documentation example. A separate bounded metadata request returned the graceful unavailable fallback. This demonstrates both paths in the environment, not guaranteed metadata availability for every video. The new player also played the original local sample through repeated 1.5-second project polling updates, advancing past 8 seconds without restarting. The project fixture explicitly used our own sample for this playback check; it was not a downloaded YouTube video. A detected thumbnail/text overlap was corrected and remeasured at zero overlap in the real browser. Remote YouTube embedded playback and a new full YouTube transfer were not tested in this release.

Preview tests verify canonical URL handling, fixed-origin bounded oEmbed requests, aborts/stale responses, text-only metadata, click-only players, same-origin local media and player preservation. Integration tests execute the actual renderer and verify that the preview and iframe remain continuously connected while the rest of a project refreshes. Switching sources or projects disposes the prior controller.

The bundled pywebview WinForms implementation was inspected: without an explicit icon it extracts the icon from the runtime executable. The desktop now supplies the bundled MindCut icon through the supported API and sets a stable Windows AppUserModelID before creating the UI. Setup applies the same ID to its shortcuts and reads it back. The installer self-check performs real temporary model/Buffer saves and a separate-process reload, forces timezone lookup through bundled tzdata, and checks the icon on Windows. Its isolated credential/timezone path ran successfully on Linux with system timezone paths disabled. Native Windows APIs have ABI/lifecycle mocks in this suite; actual Windows installation, taskbar presentation and live account authentication were **not** executed here.

## Version 1.2.1 key-saving update — November 27, 2026

The complete Python suite passed **174 tests** in **9.981 seconds** under Python **3.12.14** on Linux. The JavaScript suite passed **36 tests**. That release's output is now in `validation-1.2.1-results.txt`; the earlier Windows-runtime compatibility run is retained in `validation-1.2.0-results.txt`.

Actual browser checks used the application API with isolated data and nonfunctional test credentials. The FreeLLMAPI key saved despite an invalid, unrelated audience timezone. An immediate Save settings saved the model connection while reporting the invalid defaults separately. The Buffer key saved despite an invalid, unrelated storage URL. Both fields showed their saved state after a page reload.

A rapid Buffer key edit, navigation to Settings, and immediate reload initially exposed a pending-write loss. Navigation now awaits the key write, and unload protection starts pending local writes. Repeating the same browser sequence preserved the newest key. A fresh Python process then read both exact test credentials from disk, while public settings omitted the secret values and the Buffer file remained encrypted.

Automated regressions also cover save failures and retries, navigation drafts, blank-key preservation, stale responses, edits during a save, key normalization, provider-boundary use of the newly stored credential, and retention after a fresh process starts. Provider HTTP calls in those tests use explicit mocks. This update does not establish that a user's real FreeLLMAPI or Buffer credentials are accepted, and native Windows installation was not executed in this environment.

## Environment actually used

| Component | Observed version/configuration |
| --- | --- |
| Python | 3.12.14 |
| FFmpeg / ffprobe | 7.1.5; H.264, AAC, libass and flite available |
| FastAPI | 0.141.1 |
| Uvicorn | 0.52.1 |
| Pydantic | 2.13.4 |
| faster-whisper | 1.2.1 |
| PyAV | 16.1.0 after the compatibility repair below |
| CTranslate2 | 4.9.1 |
| yt-dlp | 2026.11.23; real metadata lookup succeeded, full transfer was refused by YouTube |
| YouTube helpers | yt-dlp-ejs 0.8.0 and packaged Deno 2.9.8 |
| Publishing dependencies | boto3 1.44.12 and cryptography 47.0.0 |
| httpx | 0.28.1 |
| Actual speech model | `tiny.en`, CPU, `int8` |

The shipped defaults use Whisper `base`; the measured ASR exercise deliberately used the smaller English model above. No GPU measurements were made.

## Dependency issue found by real execution

An initial genuine transcription attempt failed because the environment's configured SOCKS proxy required the `socksio` transport helper. The helper was installed and the configured proxy was retained.

Model weights then downloaded, but faster-whisper 1.2.1 failed while decoding audio. Its `av.open(..., metadata_errors="ignore")` call was incompatible with the installed **PyAV 19.0.2**. One concrete dependency repair installed **PyAV 16.1.0**, after which genuine inference succeeded. `requirements.txt` therefore constrains PyAV to **`av>=14,<17`**. This is an observed compatibility result for these versions, not a claim that all future combinations are incompatible.

## Real ASR exercise

FFmpeg/flite generated an original spoken script about pausing before reacting and checking assumptions. The source was a **25.4-second 1280×720 H.264/AAC MP4**, approximately 562 KB. No copyrighted recording, imported transcript, or artificial word timings were used for the recognition result.

`processor.transcribe` with `tiny.en`, CPU, and int8 produced **80 timestamped words in 6.64 seconds** during the successful isolated run. The result then passed the application's transcript validator and the `new_clip` / `transcript_for_clip` / edit-plan schema integration checks.

Those elapsed seconds describe this short synthetic voice fixture in this environment. They are not an estimate for a long podcast, different hardware, another language, or the complete editorial workflow.

## YouTube dependency review

The source workflow supports dropping a YouTube link to create a URL job and start the download. Dependency inspection of installed **yt-dlp 2026.11.23** confirmed that its `default` extra requests **yt-dlp-ejs 0.8.0**, while its `deno` extra provides the JavaScript runtime. The requirements were updated to `yt-dlp[default,deno]>=2026.11.23`; runtime discovery checks the project's Python environment as well as PATH. This addresses a concrete missing dependency found during build review. Dependency and code inspection do not by themselves establish that a live YouTube transfer succeeded.

A real metadata-only lookup of Blender's public Creative Commons Big Buck Bunny video succeeded: title **Big Buck Bunny**, duration **597 seconds**, and **36 available formats** were returned by yt-dlp. The first application-path attempt exposed an unconditional raw DNS preflight that was incompatible with the environment's configured transport. The fix canonicalizes a strictly validated known YouTube video URL before invoking yt-dlp, retaining the configured transport and certificate checks. Other direct-video hosts keep the original public-address and pinned-IP controls.

Four new source tests cover valid YouTube URL forms, 23 unsafe/ambiguous inputs, canonical-only downloader input, and preservation of the ordinary direct-download guard. A bounded full transfer after the correction was **refused by YouTube after 15.71 seconds**. The app returned its actionable refusal message; no proxy, DNS, certificate, cookie or access-control workaround was attempted. **A successful live full YouTube download is not established by this validation.**

## Real API and worker workflow

A separate isolated data directory and `TestClient(app)` exercised the actual REST endpoints and child-process worker. No preview server or fake worker was substituted. This run uploaded the spoken MP4 **without a transcript attachment**, so it performed speech recognition through the real application path.

| Check | Observed result |
| --- | --- |
| Upload and source inspection | Accepted the spoken MP4 and stored its real media properties. |
| Local speech recognition | Saved 80 words with origin `faster-whisper`; source duration 25.4 seconds. |
| Waveform | Generated 159 real envelope bins. |
| Manual clip creation | Selected actual source-word IDs to make a 9.58-second clip. |
| Style and metadata edits | Saved crop position, zoom, captions, hook overlay, normalization, and platform copy. |
| Preview | Rendered and verified a 360×640 MP4. |
| Final render | Rendered a 1080×1920, 30 fps, H.264/AAC MP4 with audio. |
| Output QA | Passed actual full audio/video decoding, dimensions, codec, and expected-duration checks. |
| HTTP byte range | Returned `206` with the correct 1,024-byte body and `Content-Range`. |
| ZIP contents | Included MP4, SRT, ASS, edit-recipe JSON, copy JSON, copy text, and project manifest. |
| Caption revision | Incremented the current clip revision and marked preview/export stale. |
| Stale protection | The prior final-video URL and stale-only bundle returned `409`. |
| Prior export retention | The earlier file remained present with the same SHA-256 digest. |
| Queued cancellation | A second project was observed queued, then cancelled. |
| Running cancellation | An active render was cancelled; an earlier completed export remained downloadable. |
| Running resume | The cancelled render resumed and completed with passing output QA. |
| Queued resume | The cancelled queued project resumed and reached review with 80 words. |

The complete verification script took **40.47 seconds**. That includes the short fixture, API operations, multiple renders, and cancellation/resume checks. The result establishes that this path ran successfully; it is not a production performance comparison.

This was explicitly a **manual-selection project**. It verified local speech recognition, editing, media generation, and recovery. It did not test a real model's editorial selection or posting advice.

## Automated test coverage

The repository's `unittest` suites exercise these distinct categories:

| Suite | What is verified | Service/fixture status |
| --- | --- | --- |
| `tests/test_processor.py` | Timestamp remapping after multiple cuts, preserving whole words, explicit exclusions, invalid references/times, subtitle markup escaping, private-source URL rejection, and real final/preview renders. | Deterministic word fixtures for timeline unit tests; actual FFmpeg encoding/decoding, waveform and sidecars for integration. |
| `tests/test_engine.py` | Grounded word IDs/evidence, chunk coverage, deduplication, rejection and shortfall behavior, metadata constraints, posting references/timezones/observation windows, bounded retries, compatibility handling, and secret-safe errors. | Explicit mocked editorial/provider responses. No claims of live LLM quality. |
| `tests/test_api.py` | Request guards, validated manual ranges, score absence for manual clips, render invalidation, immutable running projects, word-correction constraints, secret omission, checkpoints/restart recovery, and observation validation. | Isolated store and API fixtures; worker/provider behavior is substituted where the test specifies it. |
| `tests/test_workflow.py` | Metadata provenance, edited-context handoffs, render invalidation, preserving user edits, and parent process disconnection. | Mocked editorial/media boundaries where explicit; a real POSIX worker and descendant termination check. |
| `tests/test_publishing.py` | Transactional batching/claims, duplicate prevention, ambiguous mutation/restart handling, cancellation races, current-file hash/QA, timing evidence isolation, autopilot eligibility/error isolation, and bounded metrics/status polling. | Isolated SQLite stores, deliberate crash simulations and mocked provider operations. |
| `tests/test_publishing_provider.py` | Verified GraphQL request shapes, supported platform metadata, strict copy limits, confirmed receipts, no blind mutation retries, nullable metrics, exact S3 bytes and anonymous media checks. | HTTP and S3 boundary mocks; no real cloud account or publication. |
| `tests/test_publishing_api.py` / `test_publishing_config.py` | Consent and audience requirements, account selection, stale export rejection, secret omission/encryption, configuration recovery, truthful worker status and valid observation times. | Isolated local API/configuration fixtures. |
| `tests/test_link_import.mjs` / `test_publishing_ui.mjs` | Link parsing, scheduling and autopilot consent, stale exports, audience choices, disclosure, unknown engagement, worker errors and cancellation controls. | Node-based UI logic fixtures, separate from browser inspection. |

Run the current complete suite with:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

The earlier version 1.2.0 desktop update's automated execution passed **163 Python tests** and **18 Node tests**. The Python run used **Python 3.14.10** on Linux with the packaging constraints and took **9.466 seconds**, including actual FFmpeg integration tests. `validation-1.2.0-results.txt` preserves that earlier release test output. Counts describe this release; the suites can grow as the project changes.

## Windows desktop update

The desktop package uses a private Python runtime and a native pywebview EdgeChromium window. It starts the existing API automatically on a retained, dynamically allocated loopback socket. Users do not start a server or open a browser address. This internal transport remains HTTP on loopback; it is not a claim that the application has no local listener.

The updated automated checks include 26 model-configuration tests, 14 desktop lifecycle tests, three interpreter-selection tests, and two transaction-lifetime tests. Desktop tests include an actual loopback HTTP request through Uvicorn and verified startup/shutdown lifespan events. Native window calls and the Windows mutex are mocked; the Windows UI was not run here. The FreeLLMAPI tests use explicit provider fixtures and verify saved credentials, real request serialization, response-format compatibility, model availability filtering, and bounded synthetic JSON generation.

The update also fixes project database connections so successful and failed transactions close their file handles explicitly. This was found by running the suite under Python 3.14. Console-free Windows workers select the bundled normal `python.exe` with hidden-window flags, preserving the parent-watch pipe. The desktop launcher and worker use the same source application; no fabricated successful model or publishing states are inserted.

The native-mode Settings interface was inspected in the browser: the FreeLLMAPI preset, correct host endpoint, `auto` route, JSON object mode, settings persistence, desktop setup help and unsaved-generation guard were verified. This browser check verifies the interface, not Windows WebView2 installation or behavior.

A fresh actual transcription run under Linux **Python 3.14.10**, using the pinned Windows-package core versions, recognized the same original sample into **80 valid ordered words in 7.88 seconds** with `tiny.en`, CPU/int8. The build workspace needed the optional `socksio` dependency to use its existing configured proxy; no proxy or network settings were changed. This confirms the Linux recognition path with the newer Python runtime, not Windows execution. `desktop-asr-result.json` records the versions and result.

The Windows installer is cross-built with NSIS. Its PE format, packaged architecture, dependency inventory and manifests can be checked here. Its actual Windows installation, Microsoft prerequisite prompts, native window, downloads, media processing and connection to the user's router remain first-machine acceptance checks. See the installer build record under `windows/packaging` and [Windows setup](WINDOWS_APP.md).

## Browser validation

The real local application was inspected in the browser, including YouTube-first intake, project options, transcript selection, copy editing, saved settings, presets, preview playback, account setup, publishing readiness and the built-in setup guide. A source upload triggered genuine local speech recognition. The UI subsequently rendered a real 24.8-second final MP4 with a current revision, successful final QA, downloadable media/subtitles and an enabled Schedule action. Schedule correctly required account/storage setup when no accounts were connected.

Pasting a YouTube URL submitted a real URL job and displayed the actual download-stage error. Timing preferences saved through the real settings API. The finishing review found and repaired a null worker-error display, operation elapsed-time labeling and stale-post cancellation visibility. No fake connected accounts or synthetic successful publishing states were inserted into the application for screenshots.

## Evidence provenance

The development receipts were written to isolated scratch areas outside the deliverable source tree:

- `qa_media/asr_result.json`: actual ASR versions, word count, elapsed time, and schema integration result.
- `qa_media/real_transcript.json`: the actual 80-word inference output.
- `qa_media/original_script.txt` and `spoken_psychology.mp4`: original source fixture.
- `qa_flow/api_result.json`: structured results for the complete API/worker exercise.
- `qa_flow/run_api_flow.py`: the exercise script.

The successful API project IDs were `9a0db2b8419b41ee89a0c1b0a156c211` and `c95885ecd43f4f2a85d2dcc1a1b58f3f`. They identify development fixtures, not built-in application projects. The runtime does not ship fabricated clips, observations, or successful-job states.

## Not established by these checks

- Live Ollama or other model-server editorial behavior, hook quality, candidate quality, or posting-plan usefulness.
- Successful full YouTube/direct-source retrieval; the actual YouTube full-transfer attempt was refused, as described above.
- Live Buffer authorization, S3 upload, cloud schedule acceptance, YouTube/TikTok publication or actual account metric availability. Those integrations were verified at mocked boundaries and require the user's services for a live acceptance check.
- Windows installation, PowerShell/batch launcher execution, process-tree cancellation, or font rendering on an actual Windows machine.
- GPU execution, large models, long-form stress testing, low-memory behavior, or cross-platform font identity.
- Platform reach, ideal posting windows, calibrated viral probabilities, or improvement in audience outcomes.

Windows scripts and corresponding process-management code are included, but Linux execution does not verify Windows behavior. The remaining platform checks should be performed on the intended machine with a real source and chosen model.

## Recommended first-machine acceptance check

Install dependencies, verify FFmpeg/ffprobe, and run a short owned video in manual mode. Review source context and caption alignment, make one caption correction, confirm that the old render becomes stale, and render again. Then configure the chosen editorial model and test a short AI-selection project, inspecting its evidence and final clip content. Finally, cancel an active job and resume it before committing a long source.

## Primary documentation

- [FFmpeg downloads](https://ffmpeg.org/download.html) and [filter documentation](https://ffmpeg.org/ffmpeg-filters.html).
- [faster-whisper installation and API](https://github.com/SYSTRAN/faster-whisper).
- [PyAV documentation](https://pyav.org/docs/stable/).
- [Ollama structured outputs](https://docs.ollama.com/capabilities/structured-outputs) and [Windows setup](https://docs.ollama.com/windows).
- [yt-dlp dependencies and usage](https://github.com/yt-dlp/yt-dlp).
- [FastAPI lifespan](https://fastapi.tiangolo.com/advanced/events/).
- [Buffer publishing API](https://developers.buffer.com/guides/posts-and-scheduling.html), [media hosting](https://developers.buffer.com/guides/hosting-media.html), and [post metrics](https://developers.buffer.com/guides/post-metrics.html).
