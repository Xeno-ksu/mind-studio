"""Validated contracts shared by the API, persistent jobs and local worker."""
from __future__ import annotations

import math
from datetime import datetime
from typing import Any, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_assignment=True, allow_inf_nan=False)


class Word(Contract):
    id: str = Field(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9_-]+$")
    start: float = Field(ge=0)
    end: float = Field(gt=0)
    text: str = Field(min_length=1, max_length=200)
    display_text: str | None = Field(default=None, min_length=1, max_length=200)
    confidence: float | None = Field(default=None, ge=0, le=1)

    @model_validator(mode="after")
    def check_times(self):
        if self.end <= self.start:
            raise ValueError("A word's end must be after its start.")
        return self


AnalysisMode = Literal["native", "clipsai", "hybrid"]


class CropRegion(Contract):
    x: float = Field(ge=0, le=1)
    y: float = Field(ge=0, le=1)
    width: float = Field(ge=.03, le=1)
    height: float = Field(ge=.03, le=1)

    @model_validator(mode="after")
    def inside_frame(self):
        if self.x + self.width > 1.000001 or self.y + self.height > 1.000001:
            raise ValueError("A crop region must fit inside the source frame.")
        return self


class Settings(Contract):
    analysis_mode: AnalysisMode = "native"
    clip_count: int = Field(default=3, ge=1, le=10)
    min_duration: float = Field(default=20, ge=3, le=180)
    max_duration: float = Field(default=60, ge=3, le=180)
    caption_preset: Literal["impact", "minimal", "editorial"] = "impact"
    framing: Literal["blur", "crop", "speaker", "fit", "split"] = "blur"
    output_aspect: Literal["portrait", "landscape"] = "portrait"
    crop_x: float = Field(default=.5, ge=0, le=1)
    crop_y: float = Field(default=.5, ge=0, le=1)
    camera_share: float = Field(default=.36, ge=.2, le=.55)
    camera_crop: CropRegion = Field(default_factory=lambda: CropRegion(x=.04, y=.06, width=.30, height=.30))
    gameplay_crop: CropRegion = Field(default_factory=lambda: CropRegion(x=.26, y=.05, width=.49, height=.90))
    captions: bool = True
    hook_overlay: bool = True
    remove_silence: bool = True
    silence_threshold: float = Field(default=.4, ge=.2, le=3)
    silence_keep: float = Field(default=.2, ge=.08, le=1.5)
    zoom: bool = False
    normalize_audio: bool = True
    font_size: int = Field(default=64, ge=32, le=110)
    safe_bottom: int = Field(default=260, ge=100, le=550)
    accent_color: str = Field(default="#D8F36A", pattern=r"^#[0-9A-Fa-f]{6}$")
    creator_timezone: str = "Asia/Manila"
    audience_timezone: str = "Asia/Manila"
    audience_confirmed: bool = False
    post_hour: int = Field(default=19, ge=0, le=23)
    spacing_hours: int = Field(default=24, ge=1, le=168)
    auto_render: bool = False
    language: str | None = Field(default=None, max_length=12)

    @model_validator(mode="after")
    def coherent(self):
        if self.max_duration < self.min_duration:
            raise ValueError("Maximum clip duration must be at least the minimum.")
        if self.silence_keep >= self.silence_threshold:
            raise ValueError("Retained pause must be shorter than the silence threshold.")
        return self

    @field_validator("creator_timezone", "audience_timezone")
    @classmethod
    def valid_zone(cls, value):
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError):
            raise ValueError("Use an IANA timezone such as Asia/Manila or America/New_York.")
        return value


class Metadata(Contract):
    hook: str = Field(default="", max_length=100)
    hook_variants: list[str] = Field(default_factory=list, max_length=6)
    tiktok_caption: str = Field(default="", max_length=4000)
    hashtags: list[str] = Field(default_factory=list, max_length=12)
    youtube_title: str = Field(default="", max_length=59)
    youtube_description: str = Field(default="", max_length=5000)
    youtube_tags: list[str] = Field(default_factory=list, max_length=20)


class ScoreBreakdown(Contract):
    hook: int = Field(ge=0, le=30)
    curiosity: int = Field(ge=0, le=20)
    emotion: int = Field(ge=0, le=20)
    clarity: int = Field(ge=0, le=15)
    payoff: int = Field(ge=0, le=15)


class Candidate(Contract):
    id: str
    start_word_id: str
    end_word_id: str
    title: str
    theme: str
    evidence: str
    scores: ScoreBreakdown
    reasons: dict[str, str]
    confidence: Literal["low", "medium", "high"]
    context_note: str = ""


class Interval(Contract):
    start: float = Field(ge=0)
    end: float = Field(gt=0)
    output_start: float = Field(ge=0)

    @model_validator(mode="after")
    def positive(self):
        if self.end <= self.start:
            raise ValueError("Retained interval must have positive duration.")
        return self


class EditPlan(BaseModel):
    model_config = ConfigDict(extra="allow", allow_inf_nan=False)
    intervals: list[Interval] = Field(min_length=1)
    words: list[dict[str, Any]]
    duration: float = Field(gt=0)

    @model_validator(mode="after")
    def contiguous(self):
        offset = 0.0
        previous = -1.0
        for part in self.intervals:
            if part.start < previous - .001:
                raise ValueError("Intervals must be ordered without overlaps.")
            if abs(part.output_start - offset) > .005:
                raise ValueError("Output timeline must be contiguous.")
            offset += part.end - part.start
            previous = part.end
        if abs(self.duration - offset) > .02:
            raise ValueError("Edit plan duration does not match its intervals.")
        for word in self.words:
            if not 0 <= word["start"] < word["end"] <= self.duration + .02:
                raise ValueError("A caption word falls outside the edited timeline.")
        return self


class StageResult(Contract):
    status: Literal["complete", "failed", "interrupted"]
    job_id: str
    clip_id: str | None = None
    input_version: str
    outputs: list[str] = Field(default_factory=list)
    rationale: str = ""
    warnings: list[str] = Field(default_factory=list)
    error: str | None = None
    model: str | None = None
    prompt_version: str | None = None


class JobRecord(BaseModel):
    model_config = ConfigDict(extra="allow", allow_inf_nan=False)
    id: str
    name: str
    source_name: str
    source_type: Literal["upload", "url", "manual"]
    status: Literal["queued", "running", "review", "completed", "failed", "cancelled", "interrupted"]
    stage: str
    progress: float = Field(ge=0, le=100)
    created_at: str
    updated_at: str
    settings: Settings
    clips: list[dict[str, Any]] = Field(default_factory=list)


class ClipPatch(Contract):
    expected_edit_revision: int | None = Field(default=None, ge=0)
    start_word_id: str | None = None
    end_word_id: str | None = None
    metadata: dict[str, Any] | None = None
    settings: dict[str, Any] | None = None
    word_overrides: dict[str, str] | None = None
    excluded_word_ids: list[str] | None = None


class ManualClip(Contract):
    start_word_id: str
    end_word_id: str
    title: str = Field(default="Manual selection", min_length=1, max_length=150)


class ClipAction(Contract):
    clip_ids: list[str] | None = Field(default=None, max_length=30)


class RetryAction(Contract):
    stage: str | None = None
    clip_id: str | None = None


class PresetInput(Contract):
    name: str = Field(min_length=1, max_length=60)
    description: str = Field(default="", max_length=200)
    settings: dict[str, Any]


class PerformanceEntry(Contract):
    clip_id: str | None = Field(default=None, max_length=80)
    platform: Literal["tiktok", "youtube"]
    posted_at: datetime
    measured_at: datetime
    views: int = Field(ge=0, le=10**12)
    likes: int = Field(default=0, ge=0, le=10**12)
    comments: int = Field(default=0, ge=0, le=10**12)
    shares: int = Field(default=0, ge=0, le=10**12)
    avg_watch_seconds: float | None = Field(default=None, ge=0, le=10000)
    duration: float | None = Field(default=None, gt=0, le=10000)
    notes: str = Field(default="", max_length=1000)

    @model_validator(mode="after")
    def chronology(self):
        if self.posted_at.tzinfo is None or self.measured_at.tzinfo is None:
            raise ValueError("Performance times must include a timezone offset.")
        if self.measured_at < self.posted_at:
            raise ValueError("Measurement must be at or after publication.")
        return self


def validate_transcript(words: list[dict], duration: float) -> list[dict]:
    if not words or len(words) > 200000:
        raise ValueError("A transcript must contain 1 to 200,000 timestamped words.")
    result, seen, previous = [], set(), -1.0
    for item in words:
        word = Word.model_validate(item)
        if word.id in seen:
            raise ValueError(f"Duplicate transcript word ID: {word.id}")
        if word.start < previous or word.end > duration + .02:
            raise ValueError(f"Word {word.id} has unordered or out-of-source timestamps.")
        seen.add(word.id)
        previous = word.start
        result.append(word.model_dump())
    return result
