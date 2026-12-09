# Connect accounts and schedule clips

MindCut can upload a verified final clip to your media storage, schedule it on a connected YouTube or TikTok channel through Buffer, and keep a durable local record of the result. Each channel receives its own post and status. Once Buffer confirms a cloud schedule, Buffer handles publication at the accepted time. Keep MindCut running until that confirmation; a locally queued or uploading item still needs your computer.

**A connected Buffer account and public media storage are required.** The app does not contain shared credentials, preconnected social accounts, or a private TikTok uploader. Setup does not publish anything. Publication starts when you approve a clip's schedule or explicitly enable autopilot for future verified exports.

Buffer documents automatic publishing, explicit UTC scheduling, channel reminder preferences, and its post lifecycle in [Posts & Scheduling](https://developers.buffer.com/guides/posts-and-scheduling.html).

## 1. Connect YouTube and TikTok in Buffer

1. Open [Buffer's channel settings](https://publish.buffer.com/settings/channels). Connect each intended YouTube or TikTok account using Buffer's own authorization flow. Check that you selected the intended account and channel.
2. Set these channels to **automatic publishing**, rather than phone reminders. Resume a paused queue and reconnect any expired channel authorization.
3. Create a **personal API key** in Buffer's **Settings → API** area. Buffer's [authentication guide](https://developers.buffer.com/guides/authentication.html) explains personal keys and account access. The key belongs in MindCut's Accounts settings; social passwords belong only in the relevant service's own sign-in flow.
4. Save the key in **MindCut → Accounts**, then refresh/connect accounts. MindCut reads the actual organizations and channels accessible to that key. Only YouTube and TikTok channels are offered here.

MindCut displays connection, queue and automatic publishing readiness from Buffer's response. A reminder-only channel, locked/disconnected channel, paused queue, or account without scheduling permission cannot receive an automatic MindCut schedule. Saving a key alone is not proof that a channel is ready.

The channel URL above is explicitly linked by Buffer's official [TikTok setup guide](https://support.buffer.com/articles/using-tiktok-with-buffer-oGEroY9Of2). Its [channel connection guide](https://support.buffer.com/articles/connecting-your-channels-to-buffer-HvWLgAJvL9) also covers the required access for each platform, including YouTube channel ownership.

## 2. Configure automatic media upload

Buffer's API accepts a public HTTPS video URL, rather than an MP4 upload body. The URL must remain readable without authentication until the post publishes. Expiring presigned links and authenticated file sharing pages do not meet that requirement. See Buffer's [Hosting Media guide](https://developers.buffer.com/guides/hosting-media.html).

MindCut creates this URL for you by uploading the approved final MP4 to an S3-compatible bucket. Configure these fields in Accounts:

| Setting | What to enter |
| --- | --- |
| S3 endpoint | Your provider's HTTPS S3 API endpoint. For AWS S3, this can be left blank; use the correct AWS region. Do not append the bucket name or an object path. |
| Region | Your bucket's region, or `auto` for Cloudflare R2. |
| Bucket | The existing bucket name. |
| Access key and secret | Credentials authorized to write objects in this bucket. |
| Public media base URL | The stable HTTPS address that serves the bucket's objects anonymously. This is usually different from the S3 API endpoint. |

For example, a Cloudflare R2 configuration uses an API endpoint shaped like `https://YOUR_ACCOUNT_ID.r2.cloudflarestorage.com`, region `auto`, your bucket name, and a separate public domain such as `https://clips.your-domain.com`. Replace every example with your own value. Cloudflare documents its [boto3 endpoint and credentials](https://developers.cloudflare.com/r2/examples/aws/boto3/) and [public bucket domains](https://developers.cloudflare.com/r2/buckets/public-buckets/). Use a custom domain for continuing publication; Cloudflare describes its `r2.dev` address as a rate-limited development option.

The public base must map to the root of the bucket, or to an equivalent route that serves every object key MindCut writes. MindCut appends `mindcut/<local-post-id>/<opaque-name>.mp4`. It does not create buckets, change their public access policy, or make individual objects public through an ACL. Your storage setup must provide anonymous reads of those object URLs. An authentication page, bot challenge, redirect, private address, or expiring query string will prevent submission.

Uploads stream the final MP4 with `Content-Type: video/mp4`; the original source and transcript are not uploaded by this integration. A public header check, with a one-byte range request when necessary, confirms that the uploaded object can be fetched without credentials. If that check fails, MindCut stops before creating a Buffer post. The bridge accepts final MP4 files up to 2 GiB, which is an application limit rather than a promise about each platform's limits.

Object paths are unpredictable and stable for the same local post, bytes and storage credentials. This helps a repeated upload target the same object. The object is still publicly accessible to anyone who has its URL. Use a dedicated bucket or public prefix containing only clips you intend to share. MindCut does not automatically delete uploaded objects, including objects left by an interrupted or rejected submission. Manage retention in your storage provider after you have confirmed the relevant posts are finished. Do not expire media while a cloud schedule still needs it.

## 3. Review and schedule a final clip

Complete the usual workflow first: drop a YouTube link, review the transcript and clip, adjust the edit, then render a final export. You can also use a local source file. The publishing queue accepts only a **current, verified final export**. Preview files, stale exports and exports that failed media verification cannot be scheduled.

Open the clip's scheduling controls and review the selected accounts, platform copy, publishing choices and time. Confirm that you have permission to upload and publish the selected material. Choose either the suggested experiment time or a custom time with its displayed timezone. MindCut stores UTC internally and shows the intended local time. Schedules must be between 30 minutes and 30 days ahead.

The queue snapshots the approved MP4, its content hash, revision, caption and channel choices. Later changes in the editor do not silently rewrite a cloud post. If the export changes before submission, the queue stops it as stale. If Buffer already accepted the schedule, manage that scheduled item explicitly before creating a replacement.

### Platform choices this integration actually supports

| Choice | YouTube Shorts | TikTok video |
| --- | --- | --- |
| Main copy | Title and video description | Video caption |
| Hashtags | Appended to description if not already present | Appended to caption if not already present; at most five in the resulting caption |
| Publication | Public Short, with `type: short` sent explicitly | Automatic publishing through the connected Buffer channel |
| Audience | Explicit made-for-kids choice | YouTube's audience field is not sent to TikTok |
| Category | Supported YouTube category; the UI starts at Education, category 27 | No category field sent |
| AI content disclosure | Explicit `isAiGenerated` choice | Explicit `isAiGenerated` choice |
| Comments, duet and stitch | No overrides exposed here | Buffer's documented API does not expose per-post controls for these settings; overrides are rejected before upload |
| Privacy controls | This MindCut workflow currently sends public | Public publishing intent is shown; the API has no per-post TikTok privacy field. Check the channel's settings in Buffer/TikTok. |

YouTube titles are limited to 100 UTF-16 code units and cannot contain `<` or `>`. Descriptions have a 5,000-unit limit. TikTok video captions have a 2,200-unit limit. Emoji can count as two units. MindCut rejects oversized reviewed copy instead of truncating it. The limits are documented in Buffer's [Character Limits guide](https://developers.buffer.com/guides/character-limits.html); the five-hashtag TikTok limit appears in its [TikTok support guide](https://support.buffer.com/articles/using-tiktok-with-buffer-oGEroY9Of2).

The wire metadata is restricted to Buffer's published [YouTube input](https://developers.buffer.com/types/YoutubePostMetadataInput.html) and [TikTok input](https://developers.buffer.com/types/TikTokPostMetadataInput.html). TikTok's `title` metadata is for photo posts, so MindCut does not send a video caption as a photo title. YouTube's separate platform tag system, custom video thumbnail uploads, trending audio, music selection and per-post TikTok interaction controls are not part of this integration. The final video's existing audio and burned-in captions remain in the uploaded MP4.

## 4. Understand queue states and recovery

| State | Meaning and next action |
| --- | --- |
| Queued / uploading | MindCut still needs to finish local work. Keep the app and computer running. |
| Scheduled | Buffer returned a post ID and accepted due time for automatic publishing. The cloud schedule can run while your computer is off. |
| Published | Buffer reports the automatic post as sent. When supplied, its actual publication timestamp and external link are saved. |
| Draft | Buffer returned a draft or approval state. Review it in Buffer; this is not a confirmed automatic publication. |
| Failed | A confirmed problem stopped the operation. Read the error and correct the relevant settings or copy. |
| Needs review | A request or recovery was ambiguous. The remote post may already exist. Check Buffer before taking another publishing action. |
| Stale | The approved export changed or no longer matches the current verified revision. Render and review a new final export. |
| Cancelled | Local work was stopped, or Buffer confirmed deletion of the unsent schedule. |

The provider sends a creation or cancellation mutation once. A timeout, malformed success response, ambiguous server error or interrupted submission does not trigger an automatic repost. The local database preserves that uncertainty across restarts, and duplicate protection keeps an unresolved clip/channel combination from being silently submitted again.

Cancellation in MindCut concerns an unsent schedule. The provider first checks the exact remote post, its channel, automatic mode, status and deletion permission. It refuses a schedule less than two minutes from publication because it cannot safely confirm cancellation in that interval. Review those cases in Buffer. MindCut does not delete already published YouTube or TikTok content. Buffer also explains that deleting its record does not remove an already published social post in its [post lifecycle documentation](https://developers.buffer.com/guides/posts-and-scheduling.html).

## 5. Let timing recommendations learn from comparable results

The initial schedule is an experiment. The default audience timezone is `Asia/Manila`; the default test hours are 12:00, 18:00 and 21:00, with a 24-hour minimum gap on the same channel. Change these to match the audience you intend to reach. These defaults are not a claimed audience heatmap or a universal best time.

MindCut compares **the same channel, platform and observation age**. The default measurement age is 48 hours; 24, 72 and 168 hours are also available. Before ranking by performance, it needs at least 12 comparable observations spread across at least two tested hours, with at least three observations at each ranked hour. It then favors hours with higher median observed views and displays the evidence and sample size. That is an observational comparison: topic, clip quality, audience growth and other factors can also explain the result.

You can record a measured result in Publishing after the selected observation window. Use actual publication time and actual views; unknown likes, comments or shares should stay empty. A late lifetime total is not a valid substitute for an earlier 48-hour result.

There is also **experimental automatic metric collection** through the personal Buffer key. The provider reads actual `sentAt`, the metric values and `metricsUpdatedAt`. Buffer refreshes metrics daily, so a request made at 48 hours may contain data collected much earlier. MindCut uses a provider observation only when the reported collection time is within 30 minutes of the selected age. It does not turn request time into measurement time, substitute impressions for views, or invent zero counts for missing fields. A provider-reported zero can itself be ambiguous; zero-view automatic observations with that caveat are excluded from ranking. These semantics follow Buffer's [Post Metrics guide](https://developers.buffer.com/guides/post-metrics.html) and [metric type reference](https://developers.buffer.com/reference.md).

Keep MindCut running around the target age if you want it to collect an eligible snapshot. Daily refresh timing, permissions, plan capabilities or downtime may leave no comparable automatic sample. In that case, the app continues its timing experiments and allows manual observations. Metrics availability does not change a post's publishing success, and a missing metric is not a publishing failure.

## 6. Enable autopilot deliberately

After completing account and storage setup, choose the exact target channels and publishing defaults, including YouTube's audience choice. Enable autopilot only after confirming that newly verified final exports may be uploaded and published automatically.

Autopilot acts on new verified exports completed after it was enabled. It does not bulk-publish older projects. It uses the same current-export checks, copy validation, duplicate protection and time selection as a manually approved schedule. Re-rendering a clip does not silently create another post for a channel that already has a queued, accepted or unresolved post.

Turning autopilot off stops future automatic enrollment. Review the Publishing queue separately for items already queued or accepted by Buffer; changing the setting does not revoke a cloud schedule. A newly configured account or changed target list also deserves a review of the visible queue.

## Persistence, credentials and backup

Publishing has a SQLite queue in the configured MindCut data directory. Credentials and settings are saved in `publishing.enc`, encrypted using the local `publishing.key`. Public configuration responses omit the Buffer key and storage credentials; blank secret fields preserve existing values. Restoring settings requires the matching encrypted file and key together.

Back up the complete data directory while the app is stopped, including its databases, project files, exports, `publishing.enc` and `publishing.key`. Encryption here protects against accidental plaintext exposure; someone who can read both local files can unlock the settings. Store the backup with the same care as the credentials. Restoring a backup does not cancel or recreate existing cloud posts: review Buffer and the recovered queue before resuming publication.

## What has been verified

Provider boundary tests exercise the actual GraphQL request shape, account filtering, public/automatic mode, supported metadata, copy limits, single-post cancellation, secret redaction, uncertain mutation handling, exact S3 upload bytes, stable object keys, anonymous media checks and nullable metrics. They use mocked HTTP/S3 responses and do not contact real social accounts.

The local video workflow has separately completed a genuine CPU speech-transcription → reviewed manual clip → preview → 1080×1920 MP4 → export ZIP flow, including decoded output and cancellation/resume checks. That evidence verifies the local media path. It does **not** prove remote account authorization, a live storage provider upload, Buffer schedule acceptance, social publication or metric availability for your account. Those require your configured services. No live post was created as part of development validation.

Run the provider tests from the project folder with:

```powershell
.\.venv\Scripts\python.exe -m unittest tests.test_publishing_provider -v
```

The rest of the application setup and local workflow remain documented in [README.md](../README.md), with execution evidence in [VALIDATION.md](VALIDATION.md).
