# Architecture

MindCut Studio is a single-user local FastAPI application with a vanilla HTML/CSS/JavaScript interface. Ordinary Python code owns state, files, media commands, and scheduling. Four bounded LLM roles make editorial decisions through one configured model client.

## Modules and responsibilities

| File | Responsibility |
| --- | --- |
| `serve.py` | Loopback launch, port selection, optional browser opening; separate development-preview mode. |
| `main.py` | REST API, request guards, uploads, settings, clip edits, media responses, presets, performance records, and ZIP packaging. |
| `workflow.py` | Bounded queue, worker process lifecycle, dependency order, checkpoints, cancellation, retry, resume, and render orchestration. |
| `job_store.py` | SQLite project records, events, presets, analytics, transactional updates, and restart recovery. |
| `schemas.py` | Pydantic contracts and validation for settings, word timings, edits, stage results, and observations. |
| `config.py` | Environment defaults, saved backend settings, atomic JSON persistence, paths, and error redaction. |
| `processor.py` | Downloads, media inspection, speech recognition, silence analysis, edit plans, captions, render commands, waveform, thumbnails, and decode verification. |
| `llm_client.py` | Ollama/OpenAI-compatible HTTP access, structured responses, schema validation, bounded attempts, and model health. |
| `psychology_engine.py` | Transcript chunking, source-grounded candidates, context review, deduplication, metadata, and posting plans. |
| `prompts.py` | Centralized niche-specific role instructions and prompt version. |
| `publishing.py` | Separate durable publishing queue, atomic claims, account-specific timing selection, explicit autopilot, provider receipts, and restart recovery. |
| `publishing_provider.py` | Verified Buffer GraphQL contracts, S3-compatible final-media handoff, cloud status/cancellation, and optional freshness-aware metrics. |
| `publishing_config.py` | Validated publishing settings, encrypted credential file, local key handling, redacted public configuration. |
| `publishing_api.py` | Same-origin account, scheduling, consent, timing, and observation endpoints. |
| `static/` | The dashboard and editor, with same-origin API requests and polling while work is active. |

## Execution and resources

The launcher uses one Uvicorn worker. A coordinator thread maintains a bounded queue and launches **one heavyweight child process at a time**. The child performs media work and editorial calls; these tasks do not occupy the HTTP event loop. Media subprocesses remain in the child's process tree so cancellation can terminate the whole operation.

SQLite uses WAL mode and explicit transactions for mutations. Media and stage artifacts live in the corresponding job folder. The frontend receives recorded status and actual processing callbacks, not simulated agent conversations or timed progress animations.

The primary intake accepts a dropped YouTube link and immediately submits a URL job; the backend downloads its source before transcription. Pasted URLs and local uploads enter the same job pipeline. The normal path is ingest, local transcription, scout, critic, metadata/previews, user review, final rendering, and verification. Manual projects branch after transcription into user selection. Auto-render is an explicit project setting; default behavior stops at review. Metadata can be regenerated independently of media rendering.

## Editorial contracts

| Role | Accepted contribution |
| --- | --- |
| Psychology Scout | Candidate word ranges, literal evidence, niche/theme, five score components, and explanations. |
| Editorial Critic | Contextual approval/rejection for known candidate IDs, with reasons. |
| Hook & Metadata Writer | Hook alternatives and platform-specific copy supported by the edited transcript. |
| Publishing Strategist | An ordering of approved clip IDs, rationale, assumptions, and a manual posting checklist. |

Transcript chunks overlap so relevant moments can cross chunk boundaries. Word references and evidence are validated in application code. Candidate timestamps come from actual transcript words. Deduplication combines source overlap, repeated ranges, and text similarity; it is conservative heuristic filtering rather than an embedding service.

Displayed scores sum validated components: hook 30, curiosity 20, emotion 20, clarity 15, and payoff 15, bounded to 1–100. Confidence is separate. Manual clips have no invented score. The requested count is a target; missing qualifying material produces an explained shortfall.

The shared LLM client allows at most **three attempts per call** and the workflow gives each explicitly requested run a total budget of **80 attempts**. Requests have configurable timeouts. Unsupported structured-response modes can fall back within that same attempt budget, and returned JSON still must pass validation. A failed call becomes an actionable error or a clearly reported missing optional result. There is no unbounded agent debate.

Ollama receives a JSON schema through its structured-output interface; see the [official documentation](https://docs.ollama.com/capabilities/structured-outputs). OpenAI-compatible mode uses chat completions and validates the result locally. The application does not give an LLM arbitrary filesystem, shell, browser, or publishing tools.

## Timeline and subtitle correctness

The source transcript contains immutable original text, stable word IDs, and source start/end times. A clip stores its boundary IDs, explicit excluded IDs, display-only word corrections, metadata, and rendering settings.

`build_edit_plan` produces retained source intervals and an output offset for each interval. For a source time `t` inside interval `i`, its edited time is:

```text
output_time = interval[i].output_start + t - interval[i].start
```

The output offset is the sum of preceding retained interval lengths. Every retained word is remapped through this calculation, preserving its spoken duration. The renderer consumes the same intervals for FFmpeg audio/video cuts and the same output word timings for ASS/SRT captions. Hooks and optional zoom run on the edited timeline.

Pause trimming only operates between complete spoken words. When audio silence spans are available, a cut must also lie within the detected silence. Explicit user word removal creates a cut independently. A small amount of neighboring silence is retained for natural pacing. Cuts that split a retained word are rejected.

The preview is 360×640; the final export is 1080×1920 with H.264/AAC, 30 fps, YUV420p, and fast-start metadata. Fixed crop and blurred-background layouts are real rendering operations. Zoom and optional speech normalization are actual filters. ASS text is escaped so caption content cannot introduce subtitle control markup.

Before release, the pipeline checks dimensions, audio, video codec, audio codec, expected duration, subtitle timing, and full decoder success. A temporary MP4 becomes the final file only after these checks pass. Subjective quality still requires the visible preview; the tests do not establish that every crop or silence cut will be aesthetically appropriate.

## Versions, cache, and recovery

Each clip has a current render revision plus separate preview/export revisions. Cut, caption, framing, style, or visible-hook changes advance the render revision. Ordinary platform-copy edits preserve it. Source words are not retranscribed for those edits. Relevant content edits also mark editorial context stale so the user knows to review the copy.

Transcript caches use the source content hash and transcription settings. Scout and critic checkpoints include relevant transcript/settings, provider/model, and prompt version. Verified current renders can be reused. Successful artifacts remain available when another clip fails.

On cancellation, the coordinator marks work stopped and terminates the child process tree: process groups on Linux/macOS, `taskkill /T` on Windows. A parent-liveness pipe prevents orphaned workers after an unexpected coordinator exit. On restart, formerly queued/running records become `interrupted`; the user can resume from valid checkpoints. The application does not silently restart network/model work on launch.

Exports are stored with a clip ID and revision in the filename. Earlier files remain on disk, but the API only serves final exports for the current revision. Bundles include current verified clips and exclude stale ones. These rules prevent accidentally publishing an old render under newly edited metadata.

## Storage and privacy boundaries

`data/studio.sqlite3` holds project records, events, presets, and manual observations. `data/settings.json` holds saved configuration, including an API key if entered. `data/cache/` stores transcription cache entries; `data/jobs/<job-id>/` contains source media and project artifacts. Environment defaults come from `.env`; saved settings take precedence.

The normal server binds to loopback and is intended for one trusted local user. Mutation requests require the studio header and reject mismatched browser origins. This is not a shared-hosting authentication system. Keys are excluded from browser responses and redacted from surfaced errors. The editorial provider key is stored in local backend JSON. Publishing credentials use authenticated Fernet encryption in `publishing.enc`; its matching local `publishing.key` is created with private file permissions. Both must be protected together, including in backups. This does not defend against a process that can read both files as the same local user.

Public direct-video downloads validate hosts and redirects and connect to validated public IPs. Local/private/reserved targets and credential-bearing source URLs are rejected. FFmpeg commands use application-constructed argument arrays. Models supply data, never executable filter strings or shell commands.

YouTube downloads use the installed yt-dlp package with its version-matched EJS scripts. The setup requirements also install Deno; runtime discovery checks the Python environment's executable directory, then PATH, and can fall back to compatible Node.js. This avoids requiring a frontend build or a separate Node installation. The downloader does not acquire cookies, sign in, or circumvent a restricted source. See [yt-dlp's maintained EJS setup guide](https://github.com/yt-dlp/yt-dlp/wiki/EJS).

With a local provider, editorial inference stays local after its model is installed. Remote-provider mode sends required transcript/copy text to the configured endpoint; it does not upload media through that editorial interface. Initial package/model installation and source downloading naturally require their respective network services.

## Posting and observations

The strategist uses the approved clips and optional manual observations. Actual timestamps and timezone conversions are computed in code using IANA timezones. Audience and creator timezones remain distinct. Observation groups separate TikTok/YouTube and similar elapsed measurement windows. Small samples remain tentative.

Editorial posting advice remains separate from the executable publishing queue. The LLM never receives account credentials or decides whether a user has authorized publishing. `publishing.sqlite3` contains cached real connected accounts, channel-specific observations, durable post snapshots, provider receipts, and progress checkpoints. A dedicated local worker uploads a current verified final MP4 to the configured public HTTPS media store, then submits one automatic custom schedule to Buffer. It never submits an unofficial TikTok request or extracts browser credentials.

A publishing request snapshots the clip revision, copy, destination account, chosen time and file. Rendering stores dedicated `export_qa` and `export_verified_at`; preview verification cannot overwrite that final-export evidence. A stale revision is rejected before handoff. Multi-account enqueue is atomic, claims are transactional, and the clip/account duplicate guard is independent of a render revision. Once a provider schedule is accepted, editing the local clip cannot change the already approved remote payload.

Ambiguous create/delete responses are not automatically retried. A process interruption during a possible cloud mutation is surfaced for review. Known provider receipts support read-only status reconciliation. Accepted cloud schedules no longer need the local machine to remain online. Local queue/upload stages do require it; polling happens after a due time with bounded intervals, not continuously for every future post.

Autopilot defaults off. It requires configured accounts/storage, user-selected channels, publishing defaults, and explicit consent. Only projects created after enablement with successful final exports qualify. Earlier projects and already scheduled clip/account combinations are not silently republished. Turning autopilot off prevents new automatic submissions; queued and accepted schedules are individually cancellable.

Timing uses IANA timezone conversion, a forward-only candidate horizon, configured spacing, and evidence separated by account and observation age. Fewer than twelve matched observations, or fewer than three at a tested hour, produce labeled experiments rather than a confident ranking. Buffer's optional metrics expose lifetime counters with a refresh timestamp; automatic capture accepts them only near the configured measurement age and preserves missing values. Daily refreshes can prevent an eligible observation. This system does not claim a follower activity heatmap or causal proof that a posting hour improves performance. There is no live topic-research adapter.

## Development checks

Use `python -m unittest discover -s tests -v` inside the project environment. The focused suites cover editorial validation with explicit test doubles, API/state invariants, and actual FFmpeg integration. [Validation](VALIDATION.md) records the separate genuine ASR and API workflow exercise, including its remaining limits.
