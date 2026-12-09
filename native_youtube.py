"""Native YouTube authorization and resumable publishing through Google's APIs."""

from __future__ import annotations

import base64
from datetime import datetime, timezone
import hashlib
import json
import re
import secrets
import threading
import time
from urllib.parse import urlencode, urlsplit

import httpx

from publishing_config import DATA_DIR, _cipher, _private_write
from publishing_provider import ProviderError

API = "https://www.googleapis.com/youtube/v3/"
TOKEN = "https://oauth2.googleapis.com/token"
UPLOAD = "https://www.googleapis.com/upload/youtube/v3/videos"
SCOPES = "https://www.googleapis.com/auth/youtube.force-ssl"
_LOCK = threading.RLock()
_PENDING = {}


def _credentials(changes=None):
    with _LOCK:
        path = DATA_DIR / "youtube-publishing.enc"
        entries = json.loads(_cipher().decrypt(path.read_bytes())) if path.exists() else {}
        if changes:
            entries.update(changes)
            _private_write(path, _cipher(create=True).encrypt(json.dumps(entries).encode()))
        return entries


def _token(fields):
    try:
        response = httpx.post(TOKEN, data=fields, timeout=20, follow_redirects=False, trust_env=False)
        if response.status_code != 200:
            raise ProviderError(f"Google authorization returned HTTP {response.status_code}. Reconnect the YouTube account.")
        data = response.json()
        if not data.get("access_token"):
            raise ValueError("Missing Google access token")
        return data
    except (httpx.HTTPError, ValueError):
        raise ProviderError("Google authorization could not be verified. Retry the connection.") from None


def begin(client_id, client_secret, redirect):
    if not re.fullmatch(r"[A-Za-z0-9_-]{5,150}\.apps\.googleusercontent\.com", client_id):
        raise ValueError("Enter a Google OAuth Desktop app client ID.")
    if not client_secret or len(client_secret) > 200 or any(char.isspace() for char in client_secret):
        raise ValueError("Enter the client secret from the same Google Desktop app credential.")
    state = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    with _LOCK:
        current = time.monotonic()
        expired = [key for key, row in _PENDING.items() if current - row[0] >= 600]
        for key in expired:
            del _PENDING[key]
        if len(_PENDING) >= 8:
            raise ValueError("Finish one of the open Google authorization requests or wait ten minutes.")
        _PENDING[state] = (current, client_id, client_secret, redirect, verifier)
    return "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode({
        "client_id": client_id, "redirect_uri": redirect, "response_type": "code", "scope": SCOPES,
        "access_type": "offline", "prompt": "consent select_account", "state": state,
        "code_challenge": challenge, "code_challenge_method": "S256",
    })


def complete(state, code):
    with _LOCK:
        request = _PENDING.pop(state, None)
    if not request or time.monotonic() - request[0] >= 600 or not code:
        raise ValueError("Google authorization expired or was cancelled. Start again from Accounts.")
    _, client_id, secret, redirect, verifier = request
    tokens = _token({"grant_type": "authorization_code", "client_id": client_id, "client_secret": secret,
                     "redirect_uri": redirect, "code": code, "code_verifier": verifier})
    if not tokens.get("refresh_token"):
        raise ProviderError("Google did not supply offline authorization. Reconnect and grant the requested access.")
    accounts = YouTubeProvider.channels(tokens["access_token"])
    if not accounts:
        raise ProviderError("This Google authorization has no YouTube channel.")
    credential = {"client_id": client_id, "client_secret": secret, "refresh_token": tokens["refresh_token"]}
    _credentials({account["id"]: credential for account in accounts})
    return accounts


def _request(method, url, access, *, uncertain=False, accepted=(200,), **kwargs):
    try:
        result = httpx.request(method, url, headers={"Authorization": f"Bearer {access}", **kwargs.pop("headers", {})},
                               timeout=httpx.Timeout(45, connect=10), follow_redirects=False, trust_env=False, **kwargs)
    except httpx.HTTPError:
        raise ProviderError("The YouTube API request could not be completed.", uncertain=uncertain) from None
    if result.status_code not in accepted:
        raise ProviderError(f"YouTube returned HTTP {result.status_code}. Check authorization, quota and channel permissions.",
                            uncertain=uncertain and result.status_code >= 500)
    return result


class YouTubeProvider:
    @staticmethod
    def channels(access):
        result = _request("GET", API + "channels", access, params={"mine": "true", "part": "snippet", "maxResults": 50})
        accounts = []
        for item in result.json().get("items", []):
            identifier = item.get("id", "")
            if re.fullmatch(r"[A-Za-z0-9_-]{10,40}", identifier):
                accounts.append({"id": f"native-youtube:{identifier}", "channel_id": identifier, "platform": "youtube",
                                 "name": item.get("snippet", {}).get("title") or identifier, "provider": "youtube",
                                 "connected": True, "automatic": True, "paused": False})
        return accounts

    @staticmethod
    def _access(account):
        credential = _credentials().get(account["id"])
        if not credential:
            raise ProviderError("Connect this YouTube channel in Accounts before publishing.")
        return _token({"grant_type": "refresh_token", **credential})["access_token"]

    @staticmethod
    def validate_payload(account, payload):
        title = str(payload.get("title") or "").strip()
        description = str(payload.get("description") or "")
        if (not title or len(title) > 100 or any(mark in title + description for mark in "<>")
                or len(description.encode()) > 5000):
            raise ValueError("Use a YouTube title of 1–100 characters and a description of up to 5,000 bytes, without angle brackets.")
        if payload.get("privacy") not in {"public", "private"} or type(payload.get("made_for_kids")) is not bool:
            raise ValueError("Choose the YouTube publishing visibility and audience.")
        if not re.fullmatch(r"\d{1,3}", str(payload.get("category_id", "27"))):
            raise ValueError("Choose a numeric YouTube video category.")

    @staticmethod
    def _normalize(account, item):
        identifier = str(item.get("id") or "")
        if not re.fullmatch(r"[A-Za-z0-9_-]{11}", identifier):
            raise ProviderError("YouTube did not confirm a video ID.", uncertain=True)
        snippet, status = item.get("snippet", {}), item.get("status", {})
        if snippet.get("channelId") and snippet["channelId"] != account["channel_id"]:
            raise ProviderError("The video was returned for a different YouTube channel.", uncertain=True)
        publication = status.get("publishAt")
        state = "scheduled" if publication else "draft"
        if status.get("privacyStatus") == "public":
            state = "published"
        if status.get("uploadStatus") in {"failed", "rejected", "deleted"}:
            state = "failed"
        return {"remote_id": identifier, "state": state, "due_at": publication,
                "published_at": snippet.get("publishedAt") if state == "published" else None,
                "url": f"https://www.youtube.com/watch?v={identifier}"}

    def submit(self, account, path, payload, due_at, encrypted_session, save_session):
        access = self._access(account)
        if not any(row["id"] == account["id"] for row in self.channels(access)):
            raise ProviderError("Google no longer authorizes this YouTube channel. Reconnect it before publishing.")
        size = path.stat().st_size
        status = {"privacyStatus": "private", "selfDeclaredMadeForKids": payload["made_for_kids"],
                  "containsSyntheticMedia": bool(payload.get("is_ai_generated"))}
        if payload["privacy"] == "public":
            status["publishAt"] = due_at
        snippet = {"title": payload["title"], "description": payload.get("description") or "",
                   "categoryId": str(payload.get("category_id", "27"))}
        saved = _cipher().decrypt(encrypted_session.encode()).decode() if encrypted_session else None
        session = saved
        if not session:
            response = _request("POST", UPLOAD, access, accepted=(200, 201),
                                params={"uploadType": "resumable", "part": "snippet,status", "notifySubscribers": "false"},
                                headers={"X-Upload-Content-Length": str(size), "X-Upload-Content-Type": "video/mp4"},
                                json={"snippet": snippet, "status": status})
            session = response.headers.get("Location")
        try:
            url = urlsplit(session or "")
            if (url.scheme != "https" or url.hostname not in {"www.googleapis.com", "youtube.googleapis.com"}
                    or url.port not in (None, 443) or url.username or url.password):
                raise ValueError
        except ValueError:
            raise ProviderError("YouTube did not provide a trusted upload session.") from None
        if not saved:
            save_session(_cipher(create=True).encrypt(session.encode()).decode())
        position, accepted_offset, stalls = 0, 0, 0
        with path.open("rb") as stream:
            while True:
                try:
                    if position is None or saved:
                        saved = None
                        response = _request("PUT", session, access, uncertain=True, accepted=(200, 201, 308, 404, 410),
                                            headers={"Content-Range": f"bytes */{size}"}, content=b"")
                    else:
                        stream.seek(position)
                        data = stream.read(8 * 1024 * 1024)
                        if not data:
                            raise ProviderError("YouTube did not confirm the finished upload.", uncertain=True)
                        response = _request("PUT", session, access, uncertain=True, accepted=(200, 201, 308, 404, 410),
                                            headers={"Content-Type": "video/mp4",
                                                     "Content-Range": f"bytes {position}-{position + len(data) - 1}/{size}"},
                                            content=data)
                    if response.status_code in {200, 201}:
                        return self._normalize(account, response.json())
                    if response.status_code in {404, 410}:
                        raise ProviderError("The saved YouTube upload session expired. Check YouTube Studio for a receipt.", uncertain=True)
                    match = re.fullmatch(r"bytes=0-(\d+)", response.headers.get("Range", ""))
                    advanced = int(match[1]) + 1 if match else 0
                    if not 0 <= advanced < size:
                        raise ProviderError("YouTube returned an invalid upload offset.", uncertain=True)
                    if advanced < accepted_offset:
                        raise ProviderError("YouTube returned a reversed upload offset.", uncertain=True)
                    if advanced > accepted_offset:
                        accepted_offset, stalls = advanced, 0
                    elif position is not None:
                        stalls += 1
                    if stalls >= 3:
                        raise ProviderError("The YouTube upload did not advance after three checks.", uncertain=True)
                    position = advanced
                except ProviderError as exc:
                    if not exc.uncertain or stalls >= 3 or "expired" in str(exc):
                        raise
                    stalls += 1
                    time.sleep(2 ** (stalls - 1))
                    position = None

    def _video(self, account, identifier):
        access = self._access(account)
        response = _request("GET", API + "videos", access, params={"id": identifier, "part": "snippet,status,statistics"})
        items = response.json().get("items", [])
        if not items or items[0].get("snippet", {}).get("channelId") != account["channel_id"]:
            raise ProviderError("YouTube did not confirm the video on this authorized channel.")
        return access, items[0]

    def inspect(self, account, remote_id):
        return self._normalize(account, self._video(account, remote_id)[1])

    def cancel(self, account, remote_id):
        access, item = self._video(account, remote_id)
        status = item["status"]
        if status.get("privacyStatus") != "private" or not status.get("publishAt"):
            raise ProviderError("Only an upcoming private YouTube schedule can be cancelled here.")
        value = {"privacyStatus": "private", "selfDeclaredMadeForKids": bool(status.get("selfDeclaredMadeForKids"))}
        if "containsSyntheticMedia" in status:
            value["containsSyntheticMedia"] = status["containsSyntheticMedia"]
        response = _request("PUT", API + "videos", access, params={"part": "status"}, uncertain=True,
                            json={"id": remote_id, "status": value})
        state = response.json().get("status", {})
        return {"state": "cancelled"} if state.get("privacyStatus") == "private" and not state.get("publishAt") else {}

    def read_metrics(self, account, remote_id):
        _, item = self._video(account, remote_id)
        counts = item.get("statistics", {})
        values = {local: int(counts[remote]) for local, remote in
                  (("views", "viewCount"), ("likes", "likeCount"), ("comments", "commentCount"))
                  if str(counts.get(remote, "")).isdigit()}
        return {**values, "observed_at": datetime.now(timezone.utc).isoformat()} if values else None
