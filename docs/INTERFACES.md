# MindCut Studio implementation contracts

This is a local-only FastAPI application with a vanilla frontend. All modules live at the project root. Python 3.11/3.12, Pydantic 2. No hosted deployment. Root agent owns schemas/config/job_store/workflow/main and integration; other owners must not change these files.

## Common JSON shapes

Word: `{id: "w000001", start: 1.2, end: 1.5, text: "Think", display_text: null, confidence: 0.9}`. IDs stable and times in seconds of original source. Ordered, nonnegative, finite, end > start. Use `display_text` when supplied for display only.

Settings (all have backend defaults): `clip_count` 3 (1–10), `min_duration` 20, `max_duration` 60, `caption_preset` "impact" (impact/minimal/editorial), `framing` "blur" (blur/crop), `crop_x` 0.5 (0–1), `captions` true, `hook_overlay` true, `remove_silence` true, `silence_threshold` 0.4, `silence_keep` 0.2, `zoom` false, `normalize_audio` true, `font_size` 64, `safe_bottom` 260, `accent_color` "#D8F36A", `creator_timezone` "Asia/Manila", `audience_timezone` "Asia/Manila", `audience_confirmed` false, `post_hour` 19, `spacing_hours` 24, `auto_render` false, `language` null. Duration preference is editorial, not platform limit.

Score components: `{hook:0..30, curiosity:0..20, emotion:0..20, clarity:0..15, payoff:0..15}`; calculate total in code, clamp 1..100. A corresponding `reasons` object contains a short evidence-based string for each component.

Candidate: `{id, start_word_id, end_word_id, title, theme, evidence, scores, reasons, confidence: "low"|"medium"|"high", context_note}`. Source times and score computed in code from actual word IDs. Never trust model timestamps. Candidate IDs assigned in code.

Metadata: `{hook: "4 to 7 words here", hook_variants:[...], tiktok_caption, hashtags:[...], youtube_title, youtube_description, youtube_tags:[...]}`. Hook variants are optional. Title <60 characters. User edits can be plain text and are escaped when rendering.

Clip: `{id, job_id, title, start_word_id, end_word_id, source_start, source_end, score, scores, reasons, theme, confidence, context_note, evidence, metadata, settings, word_overrides:{word_id:text}, excluded_word_ids:[], revision:1, preview_revision:null, export_revision:null, preview_url:null, export_url:null, thumbnail_url:null, subtitle_url:null, duration, status:"pending"|"ready"|"rendering"|"rendered"|"failed", warnings:[], error:null, qa:null}`. A preview/export is stale when its revision differs from `revision`. Server forbids downloading stale final video; old URL fields can remain for the UI to indicate stale.

Job: `{id, name, source_name, source_type:"upload"|"url"|"manual", source_url:null, status:"queued"|"running"|"review"|"completed"|"failed"|"cancelled"|"interrupted", stage, progress:0..100, created_at, updated_at, settings, source_info:null|{duration,width,height,fps,has_audio}, warnings:[], error:null, clips:[], strategy:null, word_count:0, transcript_url:null, source_video_url:null, events:[], llm_calls:0}`. Job list contains full clip summaries but no transcript; detail adds events. `stage` is ingest/transcribe/scout/critic/prepare/review/render/complete. All timestamps ISO UTC.

Strategy: `{summary, evidence_basis, assumptions:[...], confidence, posts:[{clip_id, order, platform, audience_time, creator_time, reason}], warnings:[], checklist:[...]}`. Must label schedule suggestions as experiments; no fabricated research.

## processor.py owner contract

Functions use standard dicts, paths, optional `progress(fraction: float, message: str)` callbacks. Heavy tasks run in a dedicated worker subprocess controlled by root; don't launch process groups (coordinator kills worker tree on cancellation). `subprocess` must use argument lists, never shell.

- `probe_media(path) -> dict` with duration,width,height,fps,has_audio.
- `download_video(url, job_dir, progress=None) -> dict` with path (absolute str), title. Supports HTTP(S) sources and yt-dlp, limits playlist/file size/duration/timeouts. Reject local/private URLs. No model-generated command strings.
- `transcribe(path, model="base", device="cpu", compute_type="int8", language=None, progress=None) -> list[Word dict]` lazy faster-whisper import; real word timestamps, clear dependency/model errors. Real transcription only, no silent mock fallback.
- `detect_silences(path, threshold=0.4) -> list[{start,end}]` using FFmpeg silencedetect; used by root once per source.
- `build_edit_plan(words, start_word_id, end_word_id, settings, excluded_word_ids=None, silences=None) -> dict` with intervals `[{start,end,output_start}]`, remapped words (`start/end` output times; retain `source_start/source_end`), duration. Preserve whole words, trim only gaps between words (intersect detected silence when available), pad natural boundaries. Validate unknown IDs. Excluding words is an explicit user edit.
- `render_clip(source, plan, output_path, settings, metadata, preview=False, progress=None) -> dict` with path, qa, subtitle_path (.ass), srt_path (.srt), thumbnail_path. 1080x1920 final, 360x640 or 540x960 preview; H.264/AAC yuv420p faststart; fixed crop adjustable or blur background, optional real zoom, word-highlight captions and hook overlay from ASS, optional loudnorm. Atomic output replacement after successful full decode QA.
- `verify_media(path, expected_duration, width, height) -> dict` with passed bool, checks dict, warnings list. Full decode audio/video plus ffprobe dimensions/duration tolerance.
- `extract_waveform(path, bins=160) -> list[float]` real audio envelope for editor.

## AI modules owner contract

`llm_client.py`: `LLMClient(config:dict, total_budget=80, on_call=None, require_model=True)` and `.generate(system:str, payload:dict, response_model:type[BaseModel], role:str)->BaseModel`. Config keys provider (ollama/openai_compatible), base_url, model, api_key, response_mode (auto/json_schema/json_object/prompt_json), timeout, max_tokens, temperature. At most 3 attempts per call; shared total budget counts each attempt; exceptions actionable and redact secrets. `.health()->dict {ok, message, model, provider}`. local Ollama structured JSON schema; OpenAI-compatible chat completions via httpx (no dependency on SDK); validate Pydantic response. on_call(role,attempt) optional.

`psychology_engine.py`: `PsychologyEngine(client)` public methods:
- `.scout(words, settings, progress=None)->dict {candidates:[Candidate],warnings:[]}`. Full transcript overlapping chunks, context bounded, surplus 3x when possible; reject invalid IDs/evidence/time bounds, calculate scores.
- `.critique(candidates, words, settings)->dict {selected:[Candidate],rejected:[{id,reason}],warnings:[]}`. LLM contextual review and deterministic overlap/idea dedup; return subset with shortfall explanation, no padding.
- `.write_metadata(words, candidate, settings)->dict Metadata` where words are approved edited transcript/remapped words.
- `.posting_plan(clips, settings, analytics=None)->dict Strategy`. Reasoned LLM order validated by IDs, actual schedule timestamps computed via datetime/ZoneInfo in code, audience/creator separated, no live claims. analytics optional list of manually logged dicts.

`prompts.py` contains centralized versioned four role prompts. Agent may define internal Pydantic models in its owned files. Do not import root schemas until contracts are stable. Provide focused `tests/test_engine.py` (unittest, mocks clearly confined to tests) for invalid IDs, overlap, bounded failures. Do not implement demo or fake production fallback.

## Frontend REST API

JSON requests; `X-MindCut-Client: studio` header on writes (CSRF protection). Errors `{detail: string}`. Poll every 1500ms only while active, no fake progress. API is same origin.

- `GET /api/health` -> `{ok, version, ffmpeg, ffprobe, transcription_installed, downloader_installed, provider, model, local_mode, containerized, desktop_mode, data_dir, active_jobs, checks:[{name,ok,message}]}`; no secret.
- `GET /api/settings` -> `{provider,base_url,model,api_key_configured,response_mode,timeout,whisper_model,whisper_device,whisper_compute_type,defaults:Settings}`. `PUT /api/settings` same editable fields plus optional api_key (blank retains existing), and `clear_api_key` false. `POST /api/settings/test` -> `{ok,message,model,provider}` for model-list reachability. Changing a destination with a saved API key requires a replacement key or explicit clearing.
- `POST /api/settings/models` -> `{ok,message,models:[id],selected_model,selected_available}` using saved backend credentials; filters unavailable catalog entries.
- `POST /api/settings/test-generation` -> `{ok,message,model,provider,calls_used,warnings}`. Explicit small synthetic JSON generation, at most three requests, 256 output tokens per request, up to 45 seconds per request. No project content is included.
- `GET /api/jobs` -> `{jobs:[Job]}`. `GET /api/jobs/{id}` -> Job.
- `POST /api/jobs` multipart `file` OR `url`, `name` optional, `settings` JSON string; optional `transcript` JSON upload for user-supplied word timings. Returns Job, enqueues automatically. Without LLM available it fails clearly at scout; manual mode is separately explicit: multipart `manual` = "true" skips agents and opens transcript review after transcription.
- `GET /api/jobs/{id}/transcript` -> `{words:[Word],waveform:[...],duration}`.
- `POST /api/jobs/{id}/cancel` -> Job; `POST .../resume` -> Job; `POST .../retry` body `{stage?:str,clip_id?:str}` -> Job.
- `POST /api/jobs/{id}/render` body `{clip_ids?:[str]}` -> Job; omit IDs renders all current clips.
- `POST /api/jobs/{id}/preview` body `{clip_ids?:[str]}` -> Job. Rebuild current previews.
- `POST /api/jobs/{id}/metadata` body `{clip_ids?:[str]}` -> Job. Regenerates copy from edited transcript.
- `PATCH /api/jobs/{id}/clips/{clip_id}` body `{start_word_id?,end_word_id?,metadata?:partial Metadata,settings?:partial Settings,word_overrides?,excluded_word_ids?}` -> Clip. Reject edits while worker active. Copy edits don't invalidate video except changed hook; captions/cuts/style invalidate it.
- `POST /api/jobs/{id}/clips` body `{start_word_id,end_word_id,title?}` -> Clip. Add manual selection from actual transcript; heuristic score absent/null. Automatically enqueues preview optionally frontend explicitly requests preview afterward. Manual selection is labeled "Manual selection".
- `DELETE /api/jobs/{id}/clips/{clip_id}` -> `{ok:true}`. No project deletion required.
- `GET /api/jobs/{id}/bundle` -> zip verified current exports + metadata + SRT + project manifest. `GET /api/jobs/{id}/manifest` -> JSON project edit recipe. `POST .../open-folder` -> `{ok,message}` opens job folder on local Windows/macOS/Linux.
- `GET /api/presets` -> `{presets:[{id,name,description,settings,builtin}]}`; `POST /api/presets` body `{name,description?,settings}` saves; `DELETE /api/presets/{id}` deletes custom only.
- `GET /api/analytics` -> `{entries:[...],summary:{...}}`; `POST /api/analytics` accepts `{clip_id?,platform:"tiktok"|"youtube",posted_at,measured_at,views,likes,comments,shares,avg_watch_seconds?,duration?,notes?}`. Different platforms and measurement windows remain separate.

Media served via /api/jobs/{id}/media/{filename} only validated contained filenames. Actual provided URLs must be used by frontend.

UI design: brand MindCut Studio, matte near-black, lime accent, crisp readable typography. Task first, no marketing landing page. Workspace sidebar Studio / Projects / Style presets / Performance / Settings. Useful empty state with drag/drop + URL; no invented demo results, analytics, renders, or agent activity. Editor includes transcript word selection, source boundaries, caption typo fixes, 9:16 preview, framing/style controls, copy fields, score breakdown, project events, posting plan, render and ZIP download. Settings diagnostics should help first launch. Responsive, keyboard accessible, escape HTML, handle all errors. No remote fonts or external dependencies needed.

## Native Windows application

`desktop.py` starts the same application on an automatically allocated loopback socket and opens its interface in pywebview EdgeChromium. It owns the server lifecycle and user-data paths. `runtime_process.py` selects bundled `python.exe` for background workers when the GUI was launched by `pythonw.exe`; Windows process creation hides console windows while retaining the parent-watch pipe. The standalone installer bundles the Python runtime, Windows wheels, media tools, and application-specific launcher. The source/Docker entry points remain available. See `WINDOWS_APP.md` and the packaging build record for the actual Windows validation boundary.
