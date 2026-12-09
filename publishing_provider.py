"""Buffer GraphQL publishing and an S3-compatible public media bridge.

The wire contract is based on https://developers.buffer.com/reference.md.
Mutations are sent exactly once: an ambiguous response is never a retry signal.
No social credentials, cookies, or browser sessions are handled here.
"""
from __future__ import annotations

import hashlib
import hmac
import ipaddress
import math
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote, urlsplit

import httpx


API_URL = "https://api.buffer.com"
CONNECT_URL = "https://publish.buffer.com/settings/channels"
MAX_MEDIA_BYTES = 2 * 1024**3
_SECRET_KEYS = ("buffer_api_key", "storage_access_key", "storage_secret_key")
_CATEGORIES = {"1", "2", "10", "15", "17", "19", "20", "22", "23", "24", "25", "26", "27", "28", "29"}
_SUPPORTED_PAYLOAD = {
    "title", "description", "caption", "hashtags", "privacy", "made_for_kids",
    "is_ai_generated", "category_id", "disable_comments", "allow_duet", "allow_stitch",
}
_NO_COMMIT_CODES = {
    "UNAUTHORIZED", "UNAUTHENTICATED", "FORBIDDEN", "NOT_FOUND",
    "BAD_USER_INPUT", "GRAPHQL_PARSE_FAILED", "GRAPHQL_VALIDATION_FAILED",
    "RATE_LIMIT_EXCEEDED",
}
_TYPED_REJECTIONS = {"InvalidInputError", "LimitReachedError", "NotFoundError", "UnauthorizedError"}

_ACCOUNT_QUERY = """query MindCutAccount {
  account { organizations { id name } }
}"""
_CHANNEL_QUERY = """query MindCutChannels($input: ChannelsInput!) {
  channels(input: $input) {
    id name displayName service organizationId timezone
    isDisconnected isLocked isQueuePaused allowedActions
    metadata {
      ... on TiktokMetadata { defaultToReminders }
      ... on YoutubeMetadata { defaultToReminders }
    }
  }
}"""
_POST_FIELDS = """id channelId status dueAt sentAt externalLink schedulingType
  allowedActions error { message }"""
_CREATE_MUTATION = """mutation MindCutSchedule($input: CreatePostInput!) {
  createPost(input: $input) {
    __typename
    ... on PostActionSuccess { post { """ + _POST_FIELDS + """ } }
    ... on MutationError { message }
  }
}"""
_POST_QUERY = """query MindCutPost($input: PostInput!) {
  post(input: $input) { """ + _POST_FIELDS + """ }
}"""
_DELETE_MUTATION = """mutation MindCutCancel($input: DeletePostInput!) {
  deletePost(input: $input) {
    __typename
    ... on DeletePostSuccess { id }
    ... on MutationError { message }
  }
}"""
_METRICS_QUERY = """query MindCutMetrics($input: PostInput!) {
  post(input: $input) {
    id channelId status schedulingType sentAt metricsUpdatedAt
    metrics { type name value unit }
  }
}"""


class ProviderError(RuntimeError):
    """An actionable error; uncertain means a remote mutation may have committed."""

    def __init__(self, message: str, uncertain: bool = False):
        super().__init__(message)
        self.uncertain = bool(uncertain)


def _utc(value: str | datetime | None) -> datetime | None:
    try:
        parsed = value if isinstance(value, datetime) else datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            return None
        return parsed.astimezone(timezone.utc)
    except (ValueError, TypeError, OverflowError):
        return None


def _iso(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _https(value: str, label: str, *, allow_query: bool = False) -> str:
    """Reject credentials, expiring URLs, local literals, and non-HTTPS origins."""
    try:
        if not isinstance(value, str) or len(value) > 4096 or re.search(r"[\s\x00-\x1f\\]", value):
            raise ValueError
        parts = urlsplit(value)
        host = (parts.hostname or "").lower().rstrip(".")
        if (parts.scheme != "https" or not host or parts.username is not None or parts.password is not None
                or (parts.query and not allow_query) or parts.fragment or parts.port not in (None, 443)):
            raise ValueError
        try:
            address = ipaddress.ip_address(host)
        except ValueError:
            address = None
        if address is not None:
            if not address.is_global:
                raise ValueError
        elif (host == "localhost" or host.endswith((".localhost", ".local", ".internal", ".test", ".invalid"))
              or "." not in host or re.fullmatch(r"[0-9.]+", host)):
            raise ValueError
    except (ValueError, TypeError) as exc:
        raise ProviderError(f"{label} must be a public HTTPS URL without credentials, query parameters or a custom port.") from exc
    return value.rstrip("/")


def _text(value, label: str, limit: int, *, required: bool = False) -> str:
    if not isinstance(value, str):
        raise ProviderError(f"{label} must be text.")
    value = value.strip()
    try:
        units = len(value.encode("utf-16-le")) // 2
    except UnicodeError as exc:
        raise ProviderError(f"{label} contains invalid Unicode.") from exc
    if required and not value:
        raise ProviderError(f"{label} is required.")
    if units > limit or re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", value):
        raise ProviderError(f"{label} must contain at most {limit:,} UTF-16 characters and no control characters.")
    return value


def _identifier(value, label: str) -> str:
    if not isinstance(value, str) or not value or len(value) > 200 or re.search(r"[\s\x00-\x1f]", value):
        raise ProviderError(f"{label} is missing or invalid. Refresh the connected accounts.")
    return value


class BufferProvider:
    def __init__(self, config: dict):
        self._config = dict(config)

    def _safe_message(self, value, fallback="Buffer rejected the request.") -> str:
        message = str(value or fallback)
        for key in _SECRET_KEYS:
            secret = self._config.get(key)
            if isinstance(secret, str) and secret:
                message = message.replace(secret, "[redacted]")
        message = re.sub(r"(?i)(bearer\s+)[^\s,\"'}]+", r"\1[redacted]", message)
        message = re.sub(r"https?://[^\s<>\"']+", "[remote URL]", message)
        return re.sub(r"[\x00-\x1f\x7f]", " ", message)[:600]

    def _request(self, query: str, variables: dict | None = None, *, mutation: bool = False) -> dict:
        key = self._config.get("buffer_api_key")
        if not isinstance(key, str) or not key.strip():
            raise ProviderError("Save a personal Buffer API key in Accounts before connecting or scheduling.")
        if re.search(r"[\r\n]", key):
            raise ProviderError("The Buffer API key contains invalid characters.")
        # HTTPX has no automatic retries by default. Do not add a retry transport here.
        try:
            with httpx.Client(timeout=httpx.Timeout(45.0, connect=15.0), follow_redirects=False) as client:
                response = client.post(API_URL, headers={
                    "Authorization": f"Bearer {key.strip()}",
                    "Content-Type": "application/json", "Accept": "application/json",
                }, json={"query": query, "variables": variables or {}})
        except (httpx.HTTPError, OSError) as exc:
            message = "Buffer did not return a confirmed response."
            if mutation:
                message += " Check the Buffer queue before creating another post; this request may have succeeded."
            raise ProviderError(message, uncertain=mutation) from None
        if response.status_code != 200:
            deterministic = response.status_code in (400, 401, 403, 404, 405, 413, 415, 422, 429)
            message = {
                401: "Buffer rejected the API key. Check the personal key in Accounts.",
                403: "This Buffer key cannot access the selected channel or operation.",
                429: "Buffer's request limit was reached. Check its queue before trying again later.",
            }.get(response.status_code, f"Buffer returned HTTP {response.status_code}; inspect the Buffer queue before resubmitting.")
            raise ProviderError(message, uncertain=mutation and not deterministic)
        try:
            body = response.json()
        except (ValueError, TypeError) as exc:
            raise ProviderError("Buffer returned an unreadable response; check its queue before resubmitting.", uncertain=mutation) from exc
        if not isinstance(body, dict):
            raise ProviderError("Buffer returned an unexpected response.", uncertain=mutation)
        errors = body.get("errors")
        if errors:
            errors = errors if isinstance(errors, list) else [{}]
            codes = {str(e.get("extensions", {}).get("code", ""))
                     for e in errors if isinstance(e, dict) and isinstance(e.get("extensions", {}), dict)}
            # A response containing partial mutation data may have committed even with a validation-like warning.
            deterministic = bool(codes) and codes <= _NO_COMMIT_CODES and not body.get("data")
            if codes & {"UNAUTHORIZED", "UNAUTHENTICATED"}:
                message = "Buffer rejected the API key. Use a personal key from Buffer Settings → API."
            elif "FORBIDDEN" in codes:
                message = "Buffer denied access to this operation. Check channel permissions and the personal API key."
            elif "RATE_LIMIT_EXCEEDED" in codes:
                message = "Buffer's request limit was reached. Check its queue before retrying later."
            elif "NOT_FOUND" in codes:
                message = "The requested Buffer channel or post was not found. Refresh the account or review it in Buffer."
            elif codes & {"GRAPHQL_VALIDATION_FAILED", "GRAPHQL_PARSE_FAILED", "BAD_USER_INPUT"}:
                message = "Buffer rejected the API request. Check the publishing choices or update MindCut's Buffer integration."
            else:
                message = "Buffer could not confirm this operation. Check its queue before resubmitting."
            raise ProviderError(message, uncertain=mutation and not deterministic)
        data = body.get("data")
        if not isinstance(data, dict):
            raise ProviderError("Buffer returned no confirmed result.", uncertain=mutation)
        return data

    def list_accounts(self) -> list[dict]:
        data = self._request(_ACCOUNT_QUERY)
        account = data.get("account")
        organizations = account.get("organizations") if isinstance(account, dict) else None
        if not isinstance(organizations, list):
            raise ProviderError("Buffer did not return the account's organizations.")
        rows, seen = [], set()
        for organization in organizations:
            if not isinstance(organization, dict):
                raise ProviderError("Buffer returned an invalid organization.")
            organization_id = _identifier(organization.get("id"), "Buffer organization")
            data = self._request(_CHANNEL_QUERY, {"input": {"organizationId": organization_id}})
            channels = data.get("channels")
            if not isinstance(channels, list):
                raise ProviderError("Buffer did not return a channel list.")
            for channel in channels:
                if not isinstance(channel, dict) or channel.get("service") not in ("youtube", "tiktok"):
                    continue
                channel_id = _identifier(channel.get("id"), "Buffer channel")
                if channel_id in seen:
                    continue
                seen.add(channel_id)
                metadata = channel.get("metadata") or {}
                reminders = metadata.get("defaultToReminders") if isinstance(metadata, dict) else None
                connected = channel.get("isDisconnected") is False and channel.get("isLocked") is False
                actions = channel.get("allowedActions")
                can_schedule = isinstance(actions, list) and "scheduleUpdates" in actions
                automatic = reminders is False and can_schedule
                paused = channel.get("isQueuePaused") is not False
                reasons = []
                if channel.get("isDisconnected") is not False:
                    reasons.append("Reconnect this social channel in Buffer.")
                if channel.get("isLocked") is not False:
                    reasons.append("This channel is locked or its availability could not be confirmed in Buffer.")
                if reminders is True:
                    reasons.append("This channel defaults to phone reminders; switch it to automatic publishing in Buffer and refresh.")
                elif reminders is not False:
                    reasons.append("Automatic publishing could not be confirmed for this channel.")
                if not can_schedule:
                    reasons.append("This Buffer member does not have confirmed permission to schedule posts.")
                if paused:
                    reasons.append("Resume this channel's queue in Buffer before scheduling.")
                if channel["service"] == "tiktok":
                    reasons.append("TikTok privacy and interaction settings are managed in Buffer/TikTok; this API cannot override them.")
                rows.append({
                    "id": channel_id, "platform": channel["service"],
                    "name": self._safe_message(channel.get("displayName") or channel.get("name") or "Connected channel"),
                    "organization_id": organization_id, "paused": paused,
                    "automatic": automatic, "connected": connected,
                    "timezone": str(channel.get("timezone") or "UTC")[:100],
                    "explanation": " ".join(reasons),
                })
        return rows

    def _account(self, account: dict, *, writable: bool = False) -> str:
        if not isinstance(account, dict) or account.get("platform") not in ("youtube", "tiktok"):
            raise ProviderError("Choose a connected YouTube or TikTok channel.")
        channel_id = _identifier(account.get("id"), "Buffer channel")
        if writable:
            if account.get("connected") is not True:
                raise ProviderError("Reconnect or unlock this channel in Buffer, then refresh Accounts.")
            if account.get("automatic") is not True:
                raise ProviderError("This channel is not ready for automatic publishing. Check Buffer's reminder and member settings.")
            if account.get("paused") is not False:
                raise ProviderError("This channel's Buffer queue is paused. Resume it before scheduling.")
        return channel_id

    def _build_copy(self, account: dict, payload: dict) -> tuple[str, dict]:
        self._account(account, writable=True)
        if not isinstance(payload, dict) or set(payload) - _SUPPORTED_PAYLOAD:
            raise ProviderError("The publishing payload contains unsupported fields.")
        interactions = {"disable_comments", "allow_duet", "allow_stitch"} & set(payload)
        if interactions:
            raise ProviderError("Buffer's API cannot set TikTok comments, duet or stitch controls. Configure those in Buffer/TikTok and remove these overrides.")
        privacy = payload.get("privacy", "public")
        if privacy != "public":
            raise ProviderError("MindCut's automatic cross-platform publishing currently supports public publishing only.")
        for field in ("made_for_kids", "is_ai_generated"):
            if field in payload and type(payload[field]) is not bool:
                raise ProviderError(f"{field} must be true or false.")
        tags = payload.get("hashtags", [])
        if not isinstance(tags, list) or len(tags) > 20:
            raise ProviderError("Hashtags must be a list of at most 20 tags.")
        normalized_tags = []
        for tag in tags:
            tag = _text(tag, "Hashtag", 100, required=True)
            tag = tag if tag.startswith("#") else f"#{tag}"
            if not re.fullmatch(r"#[\w]+", tag, re.UNICODE):
                raise ProviderError("Each hashtag must contain letters, numbers or underscores without spaces.")
            if tag not in normalized_tags:
                normalized_tags.append(tag)
        platform = account["platform"]
        title = _text(payload.get("title", ""), "YouTube title" if platform == "youtube" else "Clip title", 100,
                      required=platform == "youtube")
        if platform == "youtube":
            if "<" in title or ">" in title:
                raise ProviderError("YouTube titles cannot contain < or >.")
            if "made_for_kids" not in payload:
                raise ProviderError("Choose whether this YouTube Short is made for kids before scheduling.")
            category = str(payload.get("category_id", "27"))
            if category not in _CATEGORIES:
                raise ProviderError("Choose a supported YouTube category. Education uses category 27.")
            text = _text(payload.get("description", ""), "YouTube description", 5000)
            metadata = {"youtube": {
                "title": title, "type": "short", "categoryId": category,
                "privacy": "public", "madeForKids": payload["made_for_kids"],
                "isAiGenerated": payload.get("is_ai_generated", False),
            }}
            limit = 5000
        else:
            text = _text(payload.get("caption", ""), "TikTok video caption", 2200)
            metadata = {"tiktok": {"isAiGenerated": payload.get("is_ai_generated", False)}}
            limit = 2200
        # Append only tags not already present in the body; do not silently truncate reviewed copy.
        present = {tag.casefold() for tag in re.findall(r"(?<!\w)#[\w]+", text, re.UNICODE)}
        extra = [tag for tag in normalized_tags if tag.casefold() not in present]
        if extra:
            text = f"{text}\n\n{' '.join(extra)}".strip()
        if platform == "tiktok" and len(re.findall(r"(?<!\w)#[\w]+", text, re.UNICODE)) > 5:
            raise ProviderError("TikTok currently accepts at most five hashtags. Edit the caption or hashtag list before scheduling.")
        text = _text(text, "YouTube description" if platform == "youtube" else "TikTok video caption", limit)
        return text, metadata

    def validate_payload(self, account: dict, payload: dict) -> None:
        """Pure preflight for the queue: reject unsupported copy before any upload."""
        self._build_copy(account, payload)

    def upload_media(self, file_path: Path, post_id: str) -> dict:
        base = _https(self._config.get("storage_public_url", ""), "Media base URL")
        endpoint = self._config.get("storage_endpoint", "")
        if endpoint:
            endpoint = _https(endpoint, "Storage endpoint")
            if urlsplit(endpoint).path not in ("", "/"):
                raise ProviderError("Use the S3 API endpoint without a bucket or path suffix.")
        bucket = self._config.get("storage_bucket")
        access_key, secret_key = self._config.get("storage_access_key"), self._config.get("storage_secret_key")
        if not isinstance(bucket, str) or not re.fullmatch(r"[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]", bucket):
            raise ProviderError("Save a valid S3-compatible bucket name in Accounts.")
        if not isinstance(access_key, str) or not access_key or not isinstance(secret_key, str) or not secret_key:
            raise ProviderError("Save the media storage access key and secret in Accounts.")
        if not isinstance(post_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", post_id):
            raise ProviderError("The local publishing post ID is invalid.")
        file_path = Path(file_path)
        if file_path.suffix.lower() != ".mp4" or not file_path.is_file():
            raise ProviderError("A verified final MP4 is required for publishing.")
        try:
            import boto3
            from botocore.config import Config
        except ImportError as exc:
            raise ProviderError("The media storage dependency is missing. Run Setup-Windows.ps1 or install the current requirements.") from exc
        try:
            with file_path.open("rb") as stream:
                before = file_path.stat()
                if not 0 < before.st_size <= MAX_MEDIA_BYTES:
                    raise ProviderError("The final MP4 must be nonempty and no larger than 2 GiB.")
                digest = hashlib.file_digest(stream, "sha256").hexdigest()
                stream.seek(0)
                # Stable across retry of the same bytes/post; unpredictable even for sequential local IDs.
                opaque = hmac.new(secret_key.encode(), f"{post_id}:{digest}".encode(), hashlib.sha256).hexdigest()[:32]
                object_key = f"mindcut/{post_id}/{opaque}.mp4"
                client = boto3.client(
                    "s3", endpoint_url=endpoint or None,
                    region_name=self._config.get("storage_region") or "auto",
                    aws_access_key_id=access_key, aws_secret_access_key=secret_key,
                    config=Config(connect_timeout=15, read_timeout=120,
                                  retries={"total_max_attempts": 1, "mode": "standard"},
                                  s3={"addressing_style": "path"}),
                )
                try:
                    client.put_object(Bucket=bucket, Key=object_key, Body=stream,
                                      ContentLength=before.st_size, ContentType="video/mp4",
                                      CacheControl="public, max-age=31536000, immutable",
                                      Metadata={"mindcut-post-id": post_id, "sha256": digest})
                finally:
                    client.close()
                after = file_path.stat()
                if (before.st_size, before.st_mtime_ns, before.st_ino) != (after.st_size, after.st_mtime_ns, after.st_ino):
                    raise ProviderError("The export changed during upload. Render and review the current final export before scheduling.")
        except ProviderError:
            raise
        except Exception as exc:
            # SDK errors can contain endpoints, keys, or signed requests. Never expose them.
            raise ProviderError("Media upload was not confirmed. Check the storage endpoint, region, bucket and write permissions; no Buffer post was submitted.") from None
        url = f"{base}/{quote(object_key, safe='/')}"
        self._verify_public_media(url, before.st_size)
        return {"url": url, "key": object_key, "size": before.st_size}

    def _verify_public_media(self, url: str, size: int) -> None:
        """Make sure Buffer can fetch the exact uploaded bytes without credentials."""
        try:
            with httpx.Client(timeout=httpx.Timeout(20.0, connect=10.0), follow_redirects=False) as client:
                response = client.head(url)
                media_type = response.headers.get("content-type", "").split(";", 1)[0].lower()
                length = response.headers.get("content-length")
                if response.status_code == 200 and length == str(size) and media_type in ("video/mp4", "application/octet-stream"):
                    return
                # Some storage/CDN frontends do not implement HEAD. A bounded range read proves visibility.
                if response.status_code in (200, 405, 501):
                    with client.stream("GET", url, headers={"Range": "bytes=0-0"}) as ranged:
                        total = ranged.headers.get("content-range", "")
                        media_type = ranged.headers.get("content-type", "").split(";", 1)[0].lower()
                        if (ranged.status_code == 206 and total == f"bytes 0-0/{size}"
                                and media_type in ("video/mp4", "application/octet-stream")):
                            first = next(ranged.iter_bytes(chunk_size=1), b"")
                            if len(first) == 1:
                                return
        except (httpx.HTTPError, OSError):
            pass
        raise ProviderError("The uploaded MP4 is not publicly readable at the media base URL. Check the bucket's public domain and anonymous read policy. No Buffer post was submitted.")

    def schedule(self, account: dict, media: dict, payload: dict, due_at: str) -> dict:
        text, metadata = self._build_copy(account, payload)
        url = _https(media.get("url", "") if isinstance(media, dict) else "", "Video asset URL")
        due = _utc(due_at)
        if due is None or due <= datetime.now(timezone.utc):
            raise ProviderError("Choose a publication time in the future with an explicit UTC offset.")
        data = self._request(_CREATE_MUTATION, {"input": {
            "channelId": account["id"], "text": text,
            "schedulingType": "automatic", "mode": "customScheduled", "dueAt": _iso(due),
            "saveToDraft": False, "assets": [{"video": {"url": url}}], "metadata": metadata,
        }}, mutation=True)
        result = data.get("createPost")
        if not isinstance(result, dict):
            raise ProviderError("Buffer did not confirm the new post. Review its queue before resubmitting.", uncertain=True)
        if result.get("__typename") != "PostActionSuccess":
            kind = result.get("__typename", "")
            raise ProviderError(self._safe_message(result.get("message")), uncertain=kind not in _TYPED_REJECTIONS)
        post = result.get("post")
        normalized = self._normalize_post(account, post, mutation=True)
        if (normalized["state"] not in ("scheduled", "draft", "published")
                or (normalized["state"] == "scheduled" and not normalized.get("due_at"))):
            raise ProviderError(f"Buffer created post {normalized['remote_id']} but did not confirm an automatic schedule. Review it in Buffer before resubmitting.", uncertain=True)
        # Never report the requested dueAt as accepted if Buffer did not return it.
        return normalized

    def _normalize_post(self, account: dict, post, *, mutation=False) -> dict:
        if not isinstance(post, dict) or not isinstance(post.get("id"), str) or not post["id"]:
            raise ProviderError("Buffer did not return a valid post.", uncertain=mutation)
        if post.get("channelId") != self._account(account):
            raise ProviderError("Buffer returned a post for a different channel. Review it in Buffer.", uncertain=mutation)
        automatic = post.get("schedulingType") == "automatic"
        state = {"scheduled": "scheduled", "sent": "published", "error": "failed", "draft": "draft", "needs_approval": "draft"}.get(post.get("status"), "unknown")
        if not automatic:
            state = "unknown"
        out = {"remote_id": post["id"], "state": state}
        due = _utc(post.get("dueAt"))
        if due:
            out["due_at"] = _iso(due)
        published = _utc(post.get("sentAt"))
        if state == "published" and published:
            out["published_at"] = _iso(published)
        external = post.get("externalLink")
        if isinstance(external, str) and external:
            try:
                out["url"] = _https(external, "Published post URL", allow_query=True)
            except ProviderError:
                pass
        error = post.get("error")
        if isinstance(error, dict) and error.get("message"):
            out["error"] = self._safe_message(error["message"])
        if not automatic:
            out["error"] = "Buffer did not confirm automatic publishing for this post; review its reminder settings."
        elif post.get("status") == "sending":
            out["error"] = "Buffer is currently sending this post. Refresh its status shortly."
        return out

    def _read_post(self, account: dict, remote_id: str) -> dict:
        self._account(account)
        remote_id = _identifier(remote_id, "Buffer post")
        post = self._request(_POST_QUERY, {"input": {"id": remote_id}}).get("post")
        if not isinstance(post, dict) or post.get("id") != remote_id:
            raise ProviderError("Buffer did not return the requested post.")
        self._normalize_post(account, post)
        return post

    def inspect(self, account: dict, remote_id: str) -> dict:
        return self._normalize_post(account, self._read_post(account, remote_id))

    def cancel(self, account: dict, remote_id: str) -> dict:
        post = self._read_post(account, remote_id)
        state = self._normalize_post(account, post)
        if state["state"] != "scheduled":
            raise ProviderError("Only a confirmed, unsent Buffer schedule can be cancelled here. Published posts must be managed on the social platform.")
        due = _utc(post.get("dueAt"))
        if due is None or due <= datetime.now(timezone.utc) + timedelta(minutes=2):
            raise ProviderError("This post is too close to publication to confirm cancellation safely. Review it directly in Buffer.")
        actions = post.get("allowedActions")
        if not isinstance(actions, list) or "deletePost" not in actions:
            raise ProviderError("Buffer does not allow this member to cancel the selected schedule.")
        result = self._request(_DELETE_MUTATION, {"input": {"id": remote_id}}, mutation=True).get("deletePost")
        if isinstance(result, dict) and result.get("__typename") == "DeletePostSuccess" and result.get("id") == remote_id:
            return {"remote_id": remote_id, "state": "cancelled"}
        if isinstance(result, dict):
            raise ProviderError(self._safe_message(result.get("message"), "Buffer did not confirm cancellation."),
                                uncertain=result.get("__typename") not in _TYPED_REJECTIONS)
        raise ProviderError("Buffer did not confirm cancellation. Check its queue before taking further action.", uncertain=True)

    def read_metrics(self, account: dict, remote_id: str) -> dict | None:
        """Optional personal-key metrics; unknown fields remain None, never guessed zero.

        These are lifetime counters at metricsUpdatedAt, not a historical window
        query. The queue must check that ingestion time is near its target age.
        """
        try:
            self._account(account)
            remote_id = _identifier(remote_id, "Buffer post")
            post = self._request(_METRICS_QUERY, {"input": {"id": remote_id}}).get("post")
            if (not isinstance(post, dict) or post.get("id") != remote_id
                    or post.get("channelId") != account["id"]
                    or post.get("status") != "sent" or post.get("schedulingType") != "automatic"):
                return None
            metrics = post.get("metrics")
            if not isinstance(metrics, list):
                return None
            found, invalid = {}, set()
            for metric in metrics:
                if not isinstance(metric, dict) or metric.get("type") not in {"views", "reactions", "likes", "comments", "shares"}:
                    continue
                kind, value = metric["type"], metric.get("value")
                if (metric.get("unit") != "count" or type(value) not in (int, float)
                        or value < 0 or value > 10**12 or not math.isfinite(value) or value != int(value)):
                    invalid.add(kind)
                elif kind in found and found[kind] != int(value):
                    invalid.add(kind)
                else:
                    found[kind] = int(value)
            for kind in invalid:
                found.pop(kind, None)
            likes_key = "reactions" if "reactions" in found else "likes"
            values = {"views": found.get("views"), "likes": found.get(likes_key),
                      "comments": found.get("comments"), "shares": found.get("shares")}
            published, refreshed = _utc(post.get("sentAt")), _utc(post.get("metricsUpdatedAt"))
            return {
                **values, "remote_id": remote_id, "account_id": account["id"], "platform": account["platform"],
                "published_at": _iso(published) if published else None,
                "metrics_updated_at": _iso(refreshed) if refreshed else None,
                "observed_at": _iso(datetime.now(timezone.utc)),
                "unavailable_fields": [key for key, value in values.items() if value is None],
                "metric_sources": {key: (likes_key if key == "likes" else key) for key, value in values.items() if value is not None},
                "experimental": True,
                "zero_value_caveat": any(value == 0 for value in values.values() if value is not None),
            }
        except ProviderError:
            # Metrics permission/plan/availability is optional and must never change post state.
            return None
