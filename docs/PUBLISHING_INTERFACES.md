# Publishing implementation contract

## Product scope

Real automatic scheduling for YouTube and TikTok through the user's Buffer account. Users connect social channels in Buffer's own OAuth flow, then enter a personal Buffer API key in MindCut. Buffer owns the accepted cloud schedule. The local machine must remain on until each queued export has uploaded and the provider confirms scheduling. No pretend connection, inferred credentials, or unofficial TikTok uploader.

Buffer currently needs publicly reachable HTTPS video assets. MindCut can upload an approved final MP4 automatically to an explicitly configured S3-compatible bucket/public HTTPS base. Cloud upload occurs only when the user schedules a post or explicitly enables autopilot. Originals stay local. Secrets never appear in public config, logs, or schedule rows.

## Ownership

- media_pipeline: `publishing_provider.py`, provider-specific tests, `docs/PUBLISHING_SETUP.md`. Buffer HTTP and S3 bridge only.
- editorial_engine: `publishing.py`, `tests/test_publishing.py`. Durable queue, timing recommendation, background manager, autopilot.
- studio_frontend: `static/*` and JS tests. Accounts and Publishing views, approved scheduling, autopilot setup.
- root: `publishing_config.py`, `publishing_api.py`, main.py integration, requirements and end-to-end API tests.

## Provider contract

`publishing_provider.ProviderError(message, uncertain=False)`; uncertain means a network/API result could have committed a remote mutation and MUST NOT be retried automatically.

`BufferProvider(config:dict)` where config includes `buffer_api_key`, `storage_endpoint`, `storage_region` (default auto), `storage_bucket`, `storage_access_key`, `storage_secret_key`, `storage_public_url`.

- `list_accounts() -> list[dict]`: `{id, platform:'youtube'|'tiktok', name, organization_id, paused:bool, automatic:bool, connected:bool}`. Read actual Buffer channels and ignore other platforms. `automatic` false if defaultToReminders true, with explanation field. No fabricated accounts.
- `upload_media(file_path:Path, post_id:str) -> dict`: `{url, key, size}`; S3 upload to random path containing post_id, ContentType video/mp4; validate public base HTTPS, no localhost/private literal. NO automatic deletion of remote assets.
- `schedule(account:dict, media:dict, payload:dict, due_at:str) -> dict`: `{remote_id, state:'scheduled'|'draft'|'published', url?:str, due_at}`. Payload title, description, caption, hashtags, privacy ('public' default explicit UI), made_for_kids bool (YouTube); TikTok disable_comments bool, allow_duet bool, allow_stitch bool. Confirm exact supported API fields from official docs; reject unsupported requests clearly. Always `schedulingType:automatic`, `mode:customScheduled`. No silent reminders. Schedule receives accepted future ISO UTC.
- `inspect(account:dict, remote_id:str) -> dict`: `{remote_id,state:'scheduled'|'published'|'failed'|'draft'|'unknown',url?,error?}` using actual provider status.
- `cancel(account:dict, remote_id:str) -> dict`: only delete a confirmed not-yet-published cloud schedule. Treat uncertainty as ProviderError uncertain true; never claim cancel of published social posts.
- Config values can be missing on construction; methods validate those they require.

## Queue and timing contract

`PublishingStore(path:Path)` independent SQLite with accounts cache, post records, metrics. `accounts()` / `replace_accounts(rows)`; `posts()` / `get(id)`; `add(post)`; `update(id, **values)`; atomic `claim_next()`; `recover()` marks interrupted submissions needs_review, never retries a possibly created remote post; no in-memory-only locks for claim.

Post public fields `{id,job_id,clip_id,account_id,platform,account_name,title,due_at,timezone,status,created_at,updated_at,reason,confidence,revision,remote_id,url,error}`. Private keys prefixed `_` stripped by API. Status `queued,uploading,scheduled,published,draft,failed,needs_review,cancelled,stale`. Snapshot `_file`, `_payload`, `_account`, `_media`, `_stage` are durable. A created post snapshots exported revision and copy; later edits never silently change a remote schedule. Duplicate guard across job/clip/account (not just revision), excluding cancelled and failed-before-submission rows.

`recommend_slots(accounts, entries, existing_posts, config, count=1, now=None) -> list`: each item `{account_id,platform,due_at,timezone,reason,confidence,sample_size}`. Account-specific metric entries, same `window_hours` only (default48); metric entries have `account_id,platform,published_at,window_hours,views,likes,comments,shares`. Window comparisons must not mix age, platforms, channels. At least 12 observations and 3 per tested hour before using data-driven ranking. Small sample uses configured experiment_hours [12,18,21], rotate rather than declaring a universal best time. Timezone IANA, candidate horizon 30 days, no past times, at least 30 min ahead, avoid configured min_gap_hours (default24). Suggested hours describe experiments, no invented audience heatmap.

`PublishManager(pstore, jobs, config_getter, provider_factory=BufferProvider)` where jobs is JobStore. `.start()`, `.close()`, `.tick()` for testable iteration. Executes one queued post: verify exported revision/QA and file, durable stage then upload; durable media checkpoint then schedule. Never auto-retry uncertain provider mutation. Poll remote status bounded; confirmed published never resubmits. `.enqueue(job_id, clip_id, account_id, due_at=None, consent=False, payload_overrides=None)` returns post, requires current final verified export, valid future time, selected real account, configured provider and storage. `due_at=None` uses recommend_slots. `consent` true explicit publish action or explicit saved autopilot.

Autopilot config (`autopilot_enabled:false`, `autopilot_account_ids:[]`, `autopilot_consent:false`) scans only newly completed current verified exports after enable time (`autopilot_enabled_at`). Doesn't retroactively post old projects. No repeated schedule when edited/re-rendered. Post snapshots source file path and metadata; TikTok interaction defaults off. Per-platform public publishing selection visible before enabling. Project source no relation to authorization to post: user must confirm they have permission to publish selected clips.

## Root configuration

`publishing_config.get_config()` returns secrets internal. `public_config()` returns all nonsensitive values + boolean `buffer_configured`, `storage_configured`, `autopilot_ready`. Secret keys blank changes preserve; explicit clear flags supported. `save_config(values)` validates/saves and returns public view. Secrets encrypted using cryptography.Fernet, local key file with private permissions; honest local filesystem protection. Default timezone Asia/Manila. Config keys also `min_gap_hours:24`, `experiment_hours:[12,18,21]`, `metric_window_hours:48`, `autopilot_enabled`, `autopilot_account_ids`, `autopilot_consent`, `autopilot_enabled_at` (server managed).

## HTTP contracts (root)

Same-origin `/api/` mutation guard applies to all POST/PUT/DELETE.

- GET `/api/publishing/config` -> public config. PUT -> partial settings, no secrets echoed.
- POST `/api/publishing/connect` body `{}` -> fetch current account list via real provider; `{accounts:[...]}`. Credentials must be saved first. Channels connected through `https://publish.buffer.com/channels`; actual URL confirmed from docs by root before UI use.
- GET `/api/publishing/accounts` -> `{accounts:[]}`.
- GET `/api/publishing/posts` -> `{posts:[],worker_running:true}`.
- GET `/api/publishing/recommendations?account_id=...&count=3` -> `{slots:[]}`.
- POST `/api/publishing/posts` body `{job_id,clip_id,account_ids:[],mode:'auto'|'custom',due_at?:ISO,consent:true,payload?:{...}}` -> `{posts:[]}`.
- POST `/api/publishing/posts/{id}/cancel` -> post. Cancels locally queued or calls provider for remote scheduled. Published post cannot be deleted here.
- POST `/api/publishing/posts/{id}/refresh` -> post; checks cloud status, does not resend.
- GET `/api/publishing/metrics` -> `{entries:[]}`.
- POST `/api/publishing/metrics` -> validated account-specific 48h observations; store method `add_metric`.

Frontend adds Accounts and Publishing routes, setup status and external connect link, redacted settings forms, actual channel cards, queue statuses and timing rationale, per-clip Schedule dialog after final export. Explicit consent checkbox + editable platform copy + account selections. Queue user custom time resolved with an explicit timezone/UTC offset; datetime-local uses browser local timezone labeled. Autopilot opt-in says new verified exports are automatically shared at chosen times. Show cloud accepted separately from local queue. Do not imply active analytics import or credential connection until actual API response.
