"""Evidence-bound editorial decisions with deterministic application checks.

The LLM can propose editorial choices. It cannot choose filesystem paths,
execute media commands, fabricate source times, or claim an export is valid.
"""

from __future__ import annotations

import hashlib
import math
import re
import statistics
import unicodedata
from datetime import datetime, time, timedelta, timezone
from typing import Any, Callable, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from llm_client import LLMClient, LLMError
from prompts import CRITIC_PROMPT, METADATA_PROMPT, PROMPT_VERSION, SCOUT_PROMPT, STRATEGIST_PROMPT


class EditorialError(LLMError):
    """The returned editorial material cannot be grounded in the source."""


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Scores(StrictModel):
    hook: int = Field(ge=0, le=30)
    curiosity: int = Field(ge=0, le=20)
    emotion: int = Field(ge=0, le=20)
    clarity: int = Field(ge=0, le=15)
    payoff: int = Field(ge=0, le=15)


class Reasons(StrictModel):
    hook: str = Field(min_length=3, max_length=600)
    curiosity: str = Field(min_length=3, max_length=600)
    emotion: str = Field(min_length=3, max_length=600)
    clarity: str = Field(min_length=3, max_length=600)
    payoff: str = Field(min_length=3, max_length=600)


class ScoutCandidate(StrictModel):
    start_word_id: str = Field(min_length=1, max_length=100)
    end_word_id: str = Field(min_length=1, max_length=100)
    title: str = Field(min_length=3, max_length=120)
    theme: str = Field(min_length=3, max_length=100)
    evidence: str = Field(min_length=4, max_length=600)
    scores: Scores
    reasons: Reasons
    confidence: Literal["low", "medium", "high"]
    context_note: str = Field(max_length=1000)


class ScoutResult(StrictModel):
    candidates: list[ScoutCandidate] = Field(max_length=30)
    warnings: list[str] = Field(max_length=12)


class CriticDecision(StrictModel):
    candidate_id: str = Field(min_length=1, max_length=100)
    approved: bool
    order: int = Field(ge=0, le=100)
    reason: str = Field(min_length=3, max_length=1000)


class CriticResult(StrictModel):
    decisions: list[CriticDecision] = Field(max_length=12)
    warnings: list[str] = Field(max_length=12)


def _hook_word_count(value: str) -> int:
    return len(value.strip().split())


class MetadataResult(StrictModel):
    hook: str = Field(min_length=4, max_length=100)
    hook_variants: list[str] = Field(min_length=2, max_length=3)
    tiktok_caption: str = Field(min_length=10, max_length=1200)
    hashtags: list[str] = Field(min_length=4, max_length=5)
    youtube_title: str = Field(min_length=3, max_length=59)
    youtube_description: str = Field(min_length=10, max_length=3000)
    youtube_tags: list[str] = Field(min_length=1, max_length=15)
    evidence_quote: str = Field(min_length=4, max_length=600)
    hook_support: str = Field(min_length=10, max_length=1000)

    @field_validator("hook")
    @classmethod
    def check_hook(cls, value: str) -> str:
        value = " ".join(value.split())
        if not 4 <= _hook_word_count(value) <= 7:
            raise ValueError("On-screen hooks must contain 4 to 7 words.")
        return value

    @field_validator("hook_variants")
    @classmethod
    def check_variants(cls, values: list[str]) -> list[str]:
        clean = [" ".join(value.split()) for value in values]
        if len(set(clean)) != len(clean) or any(not 4 <= _hook_word_count(value) <= 7 or len(value) > 120 for value in clean):
            raise ValueError("Alternative hooks must be distinct and contain 4 to 7 words.")
        return clean

    @field_validator("hashtags")
    @classmethod
    def check_hashtags(cls, values: list[str]) -> list[str]:
        if any(not re.fullmatch(r"#[\w]{2,60}", value, re.UNICODE) for value in values):
            raise ValueError("Hashtags must be single #tags without spaces.")
        if len(set(value.casefold() for value in values)) != len(values):
            raise ValueError("Hashtags must be distinct.")
        return values

    @field_validator("youtube_description")
    @classmethod
    def check_shorts(cls, value: str) -> str:
        if "#shorts" not in value.casefold():
            raise ValueError("YouTube description must include #Shorts.")
        return value

    @field_validator("youtube_tags")
    @classmethod
    def check_tags(cls, values: list[str]) -> list[str]:
        if any(not value.strip() or len(value) > 80 for value in values):
            raise ValueError("YouTube tags must be short and nonempty.")
        return list(dict.fromkeys(value.strip() for value in values))


class PostingOrder(StrictModel):
    clip_id: str = Field(min_length=1, max_length=100)
    reason: str = Field(min_length=3, max_length=600)


class StrategyResult(StrictModel):
    summary: str = Field(min_length=10, max_length=1600)
    order: list[PostingOrder] = Field(max_length=10)
    assumptions: list[str] = Field(max_length=10)
    confidence: Literal["low", "medium", "high"]
    checklist: list[str] = Field(min_length=3, max_length=12)


def _as_dict(value: Any) -> dict[str, Any]:
    return value.model_dump() if isinstance(value, BaseModel) else dict(value)


def _normal_text(value: str) -> str:
    value = unicodedata.normalize("NFKC", value).replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    return " ".join(value.split())


def _text(words: list[dict[str, Any]], display: bool = False) -> str:
    return " ".join(str((word.get("display_text") if display else None) or word["text"]).strip() for word in words)


def _evidence_present(quote: str, words: list[dict[str, Any]], display: bool = False) -> bool:
    quote = _normal_text(quote).strip('"')
    transcript = _normal_text(_text(words, display=display))
    minimum = min(4, len(transcript.split()))
    return bool(quote) and len(quote.split()) >= minimum and quote in transcript


def validate_words(words: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Validate the immutable source references independently of model output."""
    if not words:
        raise EditorialError("There are no transcript words to analyze. Check the source audio or import valid word timings.")
    cleaned: list[dict[str, Any]] = []
    index: dict[str, int] = {}
    previous_start = -1.0
    for position, raw in enumerate(words):
        word = _as_dict(raw)
        word_id = word.get("id")
        if not isinstance(word_id, str) or not word_id or word_id in index:
            raise EditorialError("Transcript word IDs must be present and unique.")
        try:
            start, end = float(word["start"]), float(word["end"])
        except (KeyError, TypeError, ValueError) as exc:
            raise EditorialError("Transcript words require numeric start and end times.") from exc
        if not math.isfinite(start) or not math.isfinite(end) or start < 0 or end <= start or start < previous_start:
            raise EditorialError("Transcript word times must be finite, ordered and within a positive interval.")
        if not isinstance(word.get("text"), str) or not word["text"].strip():
            raise EditorialError("Transcript words require nonempty text.")
        cleaned.append({**word, "start": start, "end": end})
        index[word_id] = position
        previous_start = start
    return cleaned, index


def chunk_transcript(words: list[dict[str, Any]], chunk_size: int = 480, overlap: int = 140) -> list[list[dict[str, Any]]]:
    """Cover all words; overlap retains sentences crossing a chunk boundary."""
    chunk_size = max(80, min(int(chunk_size), 800))
    overlap = max(0, min(int(overlap), chunk_size // 2))
    chunks = []
    offset = 0
    while offset < len(words):
        end = min(len(words), offset + chunk_size)
        chunks.append(words[offset:end])
        if end == len(words):
            break
        offset = end - overlap
    return chunks


def validate_candidate(raw: dict[str, Any], words: list[dict[str, Any]], settings: dict[str, Any]) -> dict[str, Any]:
    candidate = ScoutCandidate.model_validate({key: raw[key] for key in ScoutCandidate.model_fields if key in raw})
    index = {word["id"]: position for position, word in enumerate(words)}
    if candidate.start_word_id not in index or candidate.end_word_id not in index:
        raise EditorialError("Candidate references word IDs absent from its actual transcript chunk.")
    start_index, end_index = index[candidate.start_word_id], index[candidate.end_word_id]
    if end_index < start_index:
        raise EditorialError("Candidate end occurs before its start.")
    source = words[start_index:end_index + 1]
    source_start, source_end = float(source[0]["start"]), float(source[-1]["end"])
    duration = source_end - source_start
    minimum, maximum = float(settings.get("min_duration", 20)), float(settings.get("max_duration", 60))
    if duration < minimum - 0.05 or duration > maximum + 0.05:
        raise EditorialError("Candidate is outside the configured duration preference.")
    if not _evidence_present(candidate.evidence, source):
        raise EditorialError("Candidate evidence is not an exact contiguous excerpt of its selected words.")
    data = candidate.model_dump()
    reference = candidate.start_word_id + "\x00" + candidate.end_word_id
    data.update({
        "id": "c_" + hashlib.sha256(reference.encode()).hexdigest()[:14],
        "source_start": source_start,
        "source_end": source_end,
        "duration": round(duration, 4),
        "score": max(1, min(100, sum(candidate.scores.model_dump().values()))),
    })
    return data


_STOP_WORDS = set("a an the this that those these is are be was were to of and or in on at it its your you we our their they for with by from as how why what when not do does can will one".split())


def _idea_tokens(candidate: dict[str, Any]) -> set[str]:
    text = " ".join(str(candidate.get(field, "")) for field in ("title", "evidence"))
    return {token for token in re.findall(r"[\w]+", text.casefold()) if token not in _STOP_WORDS and len(token) > 2}


def _duplicate_reason(candidate: dict[str, Any], accepted: dict[str, Any]) -> str | None:
    if candidate["id"] == accepted["id"]:
        return "The same source-word range appeared in overlapping transcript chunks."
    a, b = float(candidate["source_start"]), float(candidate["source_end"])
    c, d = float(accepted["source_start"]), float(accepted["source_end"])
    intersection = max(0.0, min(b, d) - max(a, c))
    if intersection / max(0.001, min(b - a, d - c)) >= 0.30:
        return "Source overlap repeats a substantial portion of a stronger clip."
    left, right = _idea_tokens(candidate), _idea_tokens(accepted)
    if len(left) >= 5 and len(right) >= 5 and len(left & right) / max(1, len(left | right)) >= 0.74:
        return "The excerpt and framing repeat an already selected idea."
    return None


def deduplicate_candidates(candidates: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    accepted: list[dict[str, Any]] = []
    rejected: list[dict[str, str]] = []
    for candidate in sorted(candidates, key=lambda item: (-item.get("score", 0), item.get("source_start", 0))):
        reason = next((reason for item in accepted if (reason := _duplicate_reason(candidate, item))), None)
        if reason:
            rejected.append({"id": candidate["id"], "reason": reason})
        else:
            accepted.append(candidate)
    return accepted, rejected


def _public_word(word: dict[str, Any], display: bool = False) -> dict[str, Any]:
    return {"id": word["id"], "start": round(word["start"], 3), "end": round(word["end"], 3), "text": (word.get("display_text") if display else None) or word["text"]}


def _parse_date(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed if parsed.tzinfo else None
    except ValueError:
        return None


def analytics_evidence(analytics: list[dict[str, Any]] | None) -> dict[str, Any]:
    """Keep platforms and comparable observation windows separate."""
    groups: dict[tuple[str, float], list[dict[str, Any]]] = {}
    rejected = 0
    for entry in analytics or []:
        if not isinstance(entry, dict):
            rejected += 1
            continue
        platform = entry.get("platform")
        posted, measured = _parse_date(entry.get("posted_at")), _parse_date(entry.get("measured_at"))
        if platform not in {"tiktok", "youtube"} or not posted or not measured or measured <= posted:
            rejected += 1
            continue
        try:
            views = int(entry.get("views", 0))
            duration = float(entry.get("duration") or 0)
            watch = float(entry.get("avg_watch_seconds") or 0)
        except (TypeError, ValueError, OverflowError):
            rejected += 1
            continue
        if views < 0 or not math.isfinite(duration) or not math.isfinite(watch) or duration < 0 or watch < 0:
            rejected += 1
            continue
        # 0.1-hour bins differ by at most six minutes; never blend 1d and 7d views.
        hours = round((measured - posted).total_seconds() / 3600, 1)
        normalized = {"posted_at": posted.isoformat(), "views": views, "duration": duration, "avg_watch_seconds": watch, "observation_hours": hours}
        groups.setdefault((platform, hours), []).append(normalized)
    result = []
    for (platform, hours), entries in sorted(groups.items()):
        result.append({"platform": platform, "observation_hours": hours, "count": len(entries), "median_views": statistics.median(item["views"] for item in entries), "entries": entries[-40:]})
    return {"groups": result, "excluded_entries": rejected, "sufficient_comparable_sample": any(item["count"] >= 5 for item in result), "note": "Observational manual records. Groups share platform and elapsed measurement window; small samples are tentative, not causal evidence."}


def _next_post_time(now: datetime, audience_tz: ZoneInfo, hour: int) -> datetime:
    """Find a real local clock time even at a daylight-saving transition."""
    today = now.astimezone(audience_tz).date()
    for day_offset in range(4):
        day = today + timedelta(days=day_offset)
        for hour_shift in range(4):
            naive = datetime.combine(day, time(hour)) + timedelta(hours=hour_shift)
            choices = []
            for fold in (0, 1):
                candidate = naive.replace(tzinfo=audience_tz, fold=fold)
                utc = candidate.astimezone(timezone.utc)
                if utc > now and utc.astimezone(audience_tz).replace(tzinfo=None) == naive:
                    choices.append(utc)
            if choices:
                return min(choices)
            # On ordinary days an already-passed hour means tomorrow, not +1h.
            ordinary = naive.replace(tzinfo=audience_tz).astimezone(timezone.utc).astimezone(audience_tz).replace(tzinfo=None) == naive
            if ordinary:
                break
    raise EditorialError("Could not calculate a future posting window for this timezone.")


class PsychologyEngine:
    def __init__(self, client: LLMClient) -> None:
        self.client = client

    def _provenance(self) -> dict[str, Any]:
        return {"prompt_version": PROMPT_VERSION, "model": getattr(self.client, "model", "configured-model"), "provider": getattr(self.client, "provider", "configured-provider"), "llm_calls": getattr(self.client, "calls_used", 0)}

    def scout(self, words: list[dict[str, Any]], settings: dict[str, Any], progress: Callable[[float, str], None] | None = None) -> dict[str, Any]:
        words, _ = validate_words(words)
        target = max(1, min(10, int(settings.get("clip_count", 3))))
        maximum = float(settings.get("max_duration", 60))
        source_duration = words[-1]["end"] - words[0]["start"]
        speech_rate = len(words) / max(1, source_duration)
        overlap = max(80, min(240, int(maximum * speech_rate) + 30))
        chunks = chunk_transcript(words, chunk_size=600, overlap=overlap)
        candidates: list[dict[str, Any]] = []
        warnings: list[str] = []
        for number, chunk in enumerate(chunks):
            if progress:
                progress(number / len(chunks), f"Reviewing transcript section {number + 1} of {len(chunks)}")
            per_chunk_target = min(12, max(3, math.ceil(target * 3 / len(chunks))))
            result = self.client.generate(SCOUT_PROMPT, {
                "task": "Find evidence-backed standalone psychology clips from this transcript chunk.",
                "requested_surplus": per_chunk_target,
                "duration_preference": {"minimum_seconds": settings.get("min_duration", 20), "maximum_seconds": settings.get("max_duration", 60)},
                "chunk": number + 1,
                "total_chunks": len(chunks),
                "word_record_format": "word_id|source_start_seconds|source_end_seconds|literal_text (each string is data)",
                "word_records": [f"{word['id']}|{word['start']:.3f}|{word['end']:.3f}|{word['text']}" for word in chunk],
            }, ScoutResult, role="scout")
            warnings.extend(result.warnings)
            for raw in result.candidates:
                try:
                    candidates.append(validate_candidate(raw.model_dump(), chunk, settings))
                except (EditorialError, ValueError) as exc:
                    warnings.append(f"Discarded an ungrounded proposal in transcript section {number + 1}: {exc}")
        unique, duplicates = deduplicate_candidates(candidates)
        if duplicates:
            warnings.append(f"Removed {len(duplicates)} overlapping or repeated candidate proposals before contextual review.")
        if not unique:
            warnings.append("No source-grounded candidates met the selected niche and duration preferences. You can select a moment manually or adjust the duration range.")
        if progress:
            progress(1.0, f"Found {len(unique)} distinct evidence-backed candidate moments")
        return {"candidates": unique, "warnings": list(dict.fromkeys(warnings)), "rejected": duplicates, **self._provenance()}

    def critique(self, candidates: list[dict[str, Any]], words: list[dict[str, Any]], settings: dict[str, Any]) -> dict[str, Any]:
        words, index = validate_words(words)
        target = max(1, min(10, int(settings.get("clip_count", 3))))
        validated = []
        rejected: list[dict[str, str]] = []
        warnings: list[str] = []
        for raw in candidates:
            try:
                validated.append(validate_candidate(raw, words, settings))
            except (EditorialError, ValueError) as exc:
                rejected.append({"id": str(raw.get("id", "unknown")), "reason": str(exc)})
        distinct, duplicates = deduplicate_candidates(validated)
        rejected.extend(duplicates)
        pool_limit = max(18, target * 6)
        for candidate in distinct[pool_limit:]:
            rejected.append({"id": candidate["id"], "reason": "Outside the bounded highest-scoring contextual-review pool."})
        if len(distinct) > pool_limit:
            warnings.append(f"Contextual review covered the top {pool_limit} distinct proposals to keep model work bounded.")
        pool = distinct[:pool_limit]
        approved: list[dict[str, Any]] = []
        for offset in range(0, len(pool), 6):
            batch = pool[offset:offset + 6]
            by_id = {candidate["id"]: candidate for candidate in batch}
            evidence = []
            for candidate in batch:
                start, end = index[candidate["start_word_id"]], index[candidate["end_word_id"]]
                evidence.append({
                    "candidate": candidate,
                    "before": _text(words[max(0, start - 30):start]),
                    "selected": _text(words[start:end + 1]),
                    "after": _text(words[end + 1:end + 31]),
                })
            result = self.client.generate(CRITIC_PROMPT, {"requested_count": target, "candidates": evidence}, CriticResult, role="critic")
            warnings.extend(result.warnings)
            decisions: dict[str, CriticDecision] = {}
            duplicate_decisions: set[str] = set()
            for decision in result.decisions:
                if decision.candidate_id not in by_id:
                    warnings.append("Ignored a critic decision referencing a candidate outside its review batch.")
                    continue
                if decision.candidate_id in decisions:
                    duplicate_decisions.add(decision.candidate_id)
                decisions[decision.candidate_id] = decision
            for candidate_id, candidate in by_id.items():
                decision = decisions.get(candidate_id)
                if candidate_id in duplicate_decisions:
                    rejected.append({"id": candidate_id, "reason": "Critic returned conflicting duplicate decisions; candidate requires manual review."})
                elif decision is None:
                    rejected.append({"id": candidate_id, "reason": "Critic did not explicitly approve this candidate."})
                elif decision.approved:
                    approved.append({**candidate, "critic_reason": decision.reason, "critic_order": decision.order})
                else:
                    rejected.append({"id": candidate_id, "reason": decision.reason})
        approved, repeated = deduplicate_candidates(approved)
        rejected.extend(repeated)
        selected = approved[:target]
        for candidate in approved[target:]:
            rejected.append({"id": candidate["id"], "reason": "Eligible alternative; stronger distinct clips filled this batch."})
        if len(selected) < target:
            warnings.append(f"Requested {target} clips; {len(selected)} distinct moments passed evidence, duration and context checks. The batch was not padded.")
        return {"selected": selected, "rejected": rejected, "warnings": list(dict.fromkeys(warnings)), **self._provenance()}

    def write_metadata(self, words: list[dict[str, Any]], candidate: dict[str, Any], settings: dict[str, Any]) -> dict[str, Any]:
        words, _ = validate_words(words)

        class GroundedMetadata(MetadataResult):
            @model_validator(mode="after")
            def check_source(self) -> "GroundedMetadata":
                if not _evidence_present(self.evidence_quote, words, display=True):
                    raise ValueError("Hook evidence must be an exact contiguous quotation from the approved edited transcript.")
                return self

        result = self.client.generate(METADATA_PROMPT, {
            "clip_id": candidate.get("id"),
            "theme": candidate.get("theme", "psychology"),
            "context_note": candidate.get("context_note", ""),
            "approved_edited_transcript": _text(words, display=True),
            "approved_edited_word_count": len(words),
            "duration_seconds": round(words[-1]["end"] - words[0]["start"], 3),
        }, GroundedMetadata, role="metadata")
        return {**result.model_dump(), **self._provenance()}

    def posting_plan(self, clips: list[dict[str, Any]], settings: dict[str, Any], analytics: list[dict[str, Any]] | None = None) -> dict[str, Any]:
        if not clips:
            return {"summary": "Add or approve a clip before planning posts.", "evidence_basis": "No approved clips.", "assumptions": [], "confidence": "low", "posts": [], "warnings": [], "checklist": [], **self._provenance()}
        if len(clips) > 10:
            raise EditorialError("A posting plan supports at most 10 approved clips per batch.")
        clip_ids = [str(clip["id"]) for clip in clips]
        if len(set(clip_ids)) != len(clip_ids):
            raise EditorialError("Posting-plan clip IDs must be unique.")
        try:
            creator_tz = ZoneInfo(settings.get("creator_timezone", "Asia/Manila"))
            audience_tz = ZoneInfo(settings.get("audience_timezone", "Asia/Manila"))
        except (ZoneInfoNotFoundError, TypeError, ValueError) as exc:
            raise EditorialError("Use a valid IANA timezone, such as Asia/Manila, in posting settings.") from exc
        evidence = analytics_evidence(analytics)

        class ValidatedStrategy(StrategyResult):
            @model_validator(mode="after")
            def check_ids(self) -> "ValidatedStrategy":
                supplied = [item.clip_id for item in self.order]
                if len(supplied) != len(set(supplied)) or set(supplied) != set(clip_ids):
                    raise ValueError("Posting order must contain every approved clip ID exactly once.")
                return self

        result = self.client.generate(STRATEGIST_PROMPT, {
            "clips": [{"clip_id": clip["id"], "title": clip.get("title", ""), "theme": clip.get("theme", ""), "hook": clip.get("metadata", {}).get("hook", ""), "score": clip.get("score"), "score_label": "editorial heuristic", "evidence": clip.get("evidence", ""), "context_note": clip.get("context_note", "")} for clip in clips],
            "creator_timezone": str(creator_tz),
            "audience_timezone": str(audience_tz),
            "audience_timezone_confirmed": bool(settings.get("audience_confirmed", False)),
            "posting_hour_experiment": settings.get("post_hour", 19),
            "spacing_hours_experiment": settings.get("spacing_hours", 24),
            "analytics": evidence,
            "live_research_available": False,
        }, ValidatedStrategy, role="strategist")
        hour = int(settings.get("post_hour", 19))
        spacing = float(settings.get("spacing_hours", 24))
        if not 0 <= hour <= 23 or not math.isfinite(spacing) or not 0.25 <= spacing <= 720:
            raise EditorialError("Posting hour must be 0–23 and spacing must be between 0.25 and 720 hours.")
        now = datetime.now(timezone.utc)
        first = _next_post_time(now, audience_tz, hour)
        posts = []
        for order, item in enumerate(result.order, 1):
            scheduled = first + timedelta(hours=spacing * (order - 1))
            for platform in ("tiktok", "youtube"):
                posts.append({
                    "clip_id": item.clip_id,
                    "order": order,
                    "platform": platform,
                    "audience_time": scheduled.astimezone(audience_tz).isoformat(timespec="minutes"),
                    "creator_time": scheduled.astimezone(creator_tz).isoformat(timespec="minutes"),
                    "reason": item.reason,
                })
        warnings = ["Timing and spacing are configurable experiments, not proven optimal posting times.", "Live platform research is unavailable. No automatic publishing is performed."]
        assumptions = list(result.assumptions)
        if not settings.get("audience_confirmed", False):
            warnings.append("The audience timezone is an unconfirmed starting assumption; confirm it using your audience analytics.")
        if evidence["excluded_entries"]:
            warnings.append(f"Excluded {evidence['excluded_entries']} analytics entries with missing or invalid measurement windows.")
        if not evidence["groups"]:
            basis = "Approved clip content and your configured timing experiment. No account performance data was available."
            confidence = "low"
        else:
            count = sum(group["count"] for group in evidence["groups"])
            basis = f"Approved clip content plus {count} manually logged observations, grouped separately by platform and elapsed measurement window. Observational evidence only."
            confidence = "medium" if evidence["sufficient_comparable_sample"] and result.confidence != "low" else "low"
            if not evidence["sufficient_comparable_sample"]:
                warnings.append("Comparable performance samples are small; conclusions remain tentative.")
        assumptions.append(f"First test window uses {hour:02d}:00 in {audience_tz}; later windows are separated by {spacing:g} elapsed hours.")
        assumptions.append("Both platform schedules are draft starting windows; assess TikTok and YouTube results separately.")
        return {
            "summary": result.summary,
            "evidence_basis": basis,
            "assumptions": list(dict.fromkeys(assumptions)),
            "confidence": confidence,
            "posts": posts,
            "warnings": warnings,
            "checklist": list(dict.fromkeys(result.checklist + ["Review the final export, captions and safe margins on a phone.", "Copy the correct platform metadata and publish manually.", "Record results at a consistent elapsed time after posting."])),
            "generated_at": now.isoformat(),
            "creator_timezone": str(creator_tz),
            "audience_timezone": str(audience_tz),
            **self._provenance(),
        }
