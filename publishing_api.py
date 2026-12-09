"""Same-origin API for actual connected channels and durable cloud publishing."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from copy import deepcopy
from typing import Literal

from fastapi.responses import HTMLResponse
from fastapi import APIRouter, Body, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field, StrictBool, model_validator

from publishing import PublishingError, can_reschedule_post, post_provider
from publishing_config import get_config, public_config, redact, save_config, validate_config

router = APIRouter(prefix="/api/publishing", tags=["Publishing"])


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class PublishCopy(Contract):
    title: str | None = Field(default=None, max_length=100)
    description: str | None = Field(default=None, max_length=5000)
    caption: str | None = Field(default=None, max_length=2200)
    hashtags: list[str] | None = Field(default=None, max_length=20)
    privacy: Literal["public", "private"] = "public"
    made_for_kids: StrictBool | None = None
    is_ai_generated: StrictBool = False
    category_id: str = Field(default="27", pattern=r"^\d{1,3}$")


class ScheduleRequest(Contract):
    job_id: str = Field(pattern=r"^[a-f0-9]{32}$")
    clip_id: str = Field(pattern=r"^[a-f0-9]{16}$")
    account_ids: list[str] = Field(min_length=1, max_length=20)
    mode: Literal["auto", "custom"] = "auto"
    due_at: datetime | None = None
    consent: StrictBool = False
    payload: PublishCopy | None = None

    @model_validator(mode="after")
    def validate_time(self):
        if self.mode == "custom" and (not self.due_at or self.due_at.tzinfo is None):
            raise ValueError("A custom publication time must include its timezone offset.")
        if self.mode == "auto" and self.due_at is not None:
            raise ValueError("Let automatic scheduling choose the time, or select custom scheduling.")
        if self.due_at and not datetime.now(timezone.utc) + timedelta(minutes=30) <= self.due_at <= datetime.now(timezone.utc) + timedelta(days=30):
            raise ValueError("Schedule between 30 minutes and 30 days from now.")
        if len(set(self.account_ids)) != len(self.account_ids):
            raise ValueError("Select each account once.")
        return self


class RescheduleRequest(Contract):
    due_at: datetime
    consent: StrictBool

    @model_validator(mode="after")
    def validate_change(self):
        if not self.consent:
            raise ValueError("Confirm the new schedule before saving it.")
        if self.due_at.tzinfo is None or self.due_at.utcoffset() is None:
            raise ValueError("The new schedule must include a timezone offset.")
        return self


class TimingObservation(Contract):
    account_id: str = Field(min_length=1, max_length=200)
    platform: Literal["youtube", "tiktok"] | None = None
    published_at: datetime
    observed_at: datetime | None = None
    window_hours: int = Field(default=48)
    views: int = Field(ge=0, le=10**12)
    likes: int | None = Field(default=None, ge=0, le=10**12)
    comments: int | None = Field(default=None, ge=0, le=10**12)
    shares: int | None = Field(default=None, ge=0, le=10**12)
    post_id: str | None = Field(default=None, max_length=200)

    @model_validator(mode="after")
    def real_window(self):
        if self.published_at.tzinfo is None or (self.observed_at and self.observed_at.tzinfo is None):
            raise ValueError("Observation times must include a timezone offset.")
        if self.window_hours not in (24, 48, 72, 168):
            raise ValueError("Use a consistent 24, 48, 72 or 168-hour observation window.")
        if self.observed_at is None:
            self.observed_at = self.published_at + timedelta(hours=self.window_hours)
        elapsed = (self.observed_at - self.published_at).total_seconds() / 3600
        if abs(elapsed - self.window_hours) > .5:
            raise ValueError("Only compare observations within 30 minutes of the selected measurement window.")
        if self.observed_at > datetime.now(timezone.utc) + timedelta(minutes=1):
            raise ValueError("Record results after the observation window has passed.")
        return self


def clean(value):
    if isinstance(value, dict):
        return {key: clean(item) for key, item in value.items() if not key.startswith("_")}
    if isinstance(value, list):
        return [clean(item) for item in value]
    return value


def public_post(post):
    return {
        **clean(post),
        "provider": post_provider(post),
        "cancellation_pending": post.get("_stage") in {"cancelling", "cancellation_uncertain"},
        "can_reschedule": can_reschedule_post(post),
    }


def components(request):
    return request.app.state.publishing_store, request.app.state.publisher


def require_accounts(store, account_ids):
    accounts = {a["id"]: a for a in store.accounts()}
    selected = []
    for account_id in account_ids:
        account = accounts.get(account_id)
        if not account or not account.get("connected", False):
            raise ValueError("Sync your connected channels, then select an available account.")
        if account.get("paused") or not account.get("automatic", False):
            raise ValueError(f"{account.get('name', 'This channel')} must have automatic publishing enabled and its queue unpaused in Buffer.")
        selected.append(account)
    return selected


@router.get("/config")
def config():
    return public_config()


@router.put("/config")
def settings(request: Request, values: dict = Body(...)):
    # Validate the complete prospective config before any write.
    previous = get_config()
    candidate = validate_config(values, deepcopy(previous))
    credentials_changed = candidate["buffer_api_key"] != previous["buffer_api_key"]
    if credentials_changed and candidate["autopilot_enabled"]:
        raise ValueError("Turn off autopilot before changing the Buffer key, then sync and choose the accounts authorized by your new key.")
    if candidate["autopilot_enabled"]:
        pstore, _ = components(request)
        accounts = require_accounts(pstore, candidate["autopilot_account_ids"])
        if any(a["platform"] == "youtube" for a in accounts) and "made_for_kids" not in candidate["autopilot_payload"]:
            raise ValueError("Choose whether your YouTube exports are made for kids before enabling autopilot.")
    result = save_config(values)
    if credentials_changed:
        pstore, _ = components(request)
        pstore.replace_accounts([], provider="buffer")
    # UI can retain synced channels when the same key was pasted again.
    result["accounts_invalidated"] = credentials_changed
    return result


@router.post("/connect")
def connect(request: Request):
    from publishing_provider import BufferProvider
    pstore, _ = components(request)
    accounts = BufferProvider(get_config()).list_accounts()
    pstore.replace_accounts(accounts, provider="buffer")
    return {"accounts": clean(pstore.accounts())}


class YouTubeAuthorization(Contract):
    client_id: str = Field(min_length=1, max_length=200)
    client_secret: str = Field(min_length=1, max_length=200)


@router.post("/youtube/authorize")
def authorize_youtube(request: Request, value: YouTubeAuthorization):
    from native_youtube import begin
    if request.url.hostname != "127.0.0.1" or request.url.scheme != "http" or not request.url.port:
        raise ValueError("Open the installed desktop app to authorize YouTube using its private loopback callback.")
    redirect = f"http://127.0.0.1:{request.url.port}/api/publishing/youtube/callback"
    return {"url": begin(value.client_id.strip(), value.client_secret.strip(), redirect)}


@router.get("/youtube/callback", response_class=HTMLResponse)
def youtube_callback(request: Request, state: str = "", code: str = ""):
    from native_youtube import complete
    from publishing_provider import ProviderError
    try:
        discovered = complete(state, code)
        pstore, _ = components(request)
        pstore.replace_accounts(discovered, provider="youtube")
    except (ProviderError, PublishingError, ValueError, OSError):
        return HTMLResponse("<h1>YouTube connection did not complete</h1><p>Return to MindCut Accounts and retry authorization.</p>", status_code=400)
    return HTMLResponse("<h1>YouTube connected</h1><p>You can close this window and refresh MindCut Accounts.</p>")


@router.get("/accounts")
def accounts(request: Request):
    pstore, _ = components(request)
    return {"accounts": clean(pstore.accounts())}


@router.get("/posts")
def posts(request: Request):
    pstore, publisher = components(request)
    thread = getattr(publisher, "_thread", None) or getattr(publisher, "thread", None)
    return {"posts": [public_post(post) for post in pstore.posts()], "worker_running": bool(thread and thread.is_alive()),
            "worker_error": redact(getattr(publisher, "last_error", None) or "") or None}


@router.get("/recommendations")
def recommendations(request: Request, account_id: str | None = None, count: int = Query(default=3, ge=1, le=20)):
    from publishing import recommend_slots
    pstore, _ = components(request)
    selected = pstore.accounts()
    if account_id:
        selected = [a for a in selected if a["id"] == account_id]
        if not selected:
            raise HTTPException(404, "Connected account not found.")
    selected = [a for a in selected if a.get("connected") and a.get("automatic") and not a.get("paused")]
    return {"slots": recommend_slots(selected, pstore.metrics(), pstore.posts(), get_config(), count=count)}


@router.post("/posts", status_code=202)
def schedule(request: Request, value: ScheduleRequest):
    pstore, publisher = components(request)
    selected = require_accounts(pstore, value.account_ids)
    payload = value.payload.model_dump(exclude_none=True) if value.payload else {}
    if any(a["platform"] == "youtube" for a in selected) and "made_for_kids" not in payload:
        raise ValueError("Choose whether this YouTube Short is made for kids.")
    results = publisher.enqueue_many(value.job_id, value.clip_id, value.account_ids,
                                     due_at=value.due_at.isoformat() if value.due_at else None,
                                     consent=value.consent, payload_overrides=payload)
    return {"posts": [public_post(post) for post in results]}


@router.post("/posts/{post_id}/reschedule")
def reschedule(request: Request, post_id: str, value: RescheduleRequest):
    _, publisher = components(request)
    return public_post(publisher.reschedule(post_id, value.due_at))


@router.post("/posts/{post_id}/cancel")
def cancel(request: Request, post_id: str):
    _, publisher = components(request)
    return public_post(publisher.cancel(post_id))


@router.post("/posts/{post_id}/refresh")
def refresh(request: Request, post_id: str):
    _, publisher = components(request)
    return public_post(publisher.refresh(post_id))


@router.get("/metrics")
def metrics(request: Request):
    pstore, _ = components(request)
    return {"entries": clean(pstore.metrics())}


@router.post("/metrics", status_code=201)
def add_metric(request: Request, value: TimingObservation):
    pstore, _ = components(request)
    account = next((a for a in pstore.accounts() if a["id"] == value.account_id), None)
    if not account:
        raise ValueError("Choose a connected account for this observation.")
    if value.platform and value.platform != account["platform"]:
        raise ValueError("The platform must match the selected account.")
    row = value.model_dump(mode="json", exclude_none=True)
    row.update(platform=account["platform"], source="manual")
    return clean(pstore.add_metric(row))
