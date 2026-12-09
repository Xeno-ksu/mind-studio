"""Focused editorial boundary tests. All model responses here are explicit mocks."""

from __future__ import annotations

import json
import unittest
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch
from zoneinfo import ZoneInfo

import httpx
from pydantic import BaseModel, ConfigDict, ValidationError

from llm_client import CallBudgetExceeded, LLMClient, LLMError
from psychology_engine import (
    EditorialError,
    MetadataResult,
    PsychologyEngine,
    _next_post_time,
    analytics_evidence,
    chunk_transcript,
    deduplicate_candidates,
    validate_candidate,
    validate_words,
)


def words(count=80):
    return [{"id": f"w{i:06}", "start": float(i), "end": i + 0.8, "text": f"word{i}"} for i in range(count)]


def candidate(start=0, end=24, score=20):
    return {
        "start_word_id": f"w{start:06}",
        "end_word_id": f"w{end:06}",
        "title": "Notice the framing before you decide",
        "theme": "Cognitive bias",
        "evidence": " ".join(f"word{i}" for i in range(start, start + 4)),
        "scores": {"hook": score, "curiosity": 16, "emotion": 16, "clarity": 12, "payoff": 13},
        "reasons": {name: "The exact excerpt supplies this component." for name in ("hook", "curiosity", "emotion", "clarity", "payoff")},
        "confidence": "medium",
        "context_note": "Preserve the qualification that follows.",
    }


def metadata():
    return {
        "hook": "Notice The Frame Before Deciding",
        "hook_variants": ["Your First Impression Can Mislead", "Pause Before You Trust Certainty"],
        "tiktok_caption": "What changed when you paused before deciding?",
        "hashtags": ["#Psychology", "#CognitiveBias", "#SelfMastery", "#CriticalThinking"],
        "youtube_title": "Notice the frame before you decide",
        "youtube_description": "A practical question about framing and decisions. #Shorts",
        "youtube_tags": ["psychology", "cognitive bias"],
        "evidence_quote": "word0 word1 word2 word3",
        "hook_support": "The quoted sentence introduces the decision's framing.",
    }


class FakeClient:
    """Schema-validating test double; never imported by production modules."""
    model = "test-model"
    provider = "test-provider"

    def __init__(self, results):
        self.results = iter(results)
        self.calls_used = 0
        self.requests = []

    def generate(self, system, payload, response_model, role):
        self.calls_used += 1
        self.requests.append((role, payload))
        return response_model.model_validate(next(self.results))


class CandidateTests(unittest.TestCase):
    def setUp(self):
        self.words = words()
        self.settings = {"min_duration": 20, "max_duration": 60, "clip_count": 2}

    def test_source_times_and_total_derive_from_words(self):
        raw = candidate()
        raw.update({"source_start": 99999, "source_end": 88888, "score": 100})
        result = validate_candidate(raw, self.words, self.settings)
        self.assertEqual(result["source_start"], 0)
        self.assertEqual(result["source_end"], 24.8)
        self.assertEqual(result["score"], 77)

    def test_unknown_ids_and_reversed_boundaries_rejected(self):
        for changes in ({"start_word_id": "invented"}, {"start_word_id": "w000050"}):
            with self.subTest(changes=changes), self.assertRaises(EditorialError):
                validate_candidate({**candidate(), **changes}, self.words, self.settings)

    def test_invented_quote_rejected(self):
        with self.assertRaises(EditorialError):
            validate_candidate({**candidate(), "evidence": "This was never actually spoken"}, self.words, self.settings)

    def test_out_of_range_component_rejected(self):
        raw = candidate()
        raw["scores"]["hook"] = 31
        with self.assertRaises(ValidationError):
            validate_candidate(raw, self.words, self.settings)

    def test_nan_transcript_and_duplicate_ids_rejected(self):
        for updated in ([{**self.words[0], "start": float("nan")}], [self.words[0], self.words[0]]):
            with self.assertRaises(EditorialError):
                validate_words(updated)

    def test_overlapping_chunk_duplicates_removed_keep_stronger(self):
        early = validate_candidate(candidate(0, 24, 15), self.words, self.settings)
        stronger = validate_candidate(candidate(5, 29, 29), self.words, self.settings)
        separate = validate_candidate(candidate(45, 69, 22), self.words, self.settings)
        kept, rejected = deduplicate_candidates([early, stronger, separate, dict(stronger)])
        self.assertEqual({item["id"] for item in kept}, {stronger["id"], separate["id"]})
        self.assertEqual(len(rejected), 2)

    def test_chunking_covers_every_word_with_real_overlap(self):
        transcript = words(1500)
        chunks = chunk_transcript(transcript, 480, 140)
        covered = {word["id"] for chunk in chunks for word in chunk}
        self.assertEqual(covered, {word["id"] for word in transcript})
        self.assertTrue(set(word["id"] for word in chunks[0]) & set(word["id"] for word in chunks[1]))
        self.assertEqual(chunks[-1][-1]["id"], transcript[-1]["id"])

    def test_scout_drops_ungrounded_proposals_without_filling_count(self):
        invalid = {**candidate(40, 64), "evidence": "The model invented this phrase"}
        client = FakeClient([{"candidates": [candidate(), invalid], "warnings": []}])
        result = PsychologyEngine(client).scout(self.words, self.settings)
        self.assertEqual(len(result["candidates"]), 1)
        self.assertTrue(any("ungrounded" in warning for warning in result["warnings"]))

    def test_critic_cannot_approve_unknown_candidate_or_skip_review(self):
        source = validate_candidate(candidate(), self.words, self.settings)
        client = FakeClient([{"decisions": [{"candidate_id": "made-up", "approved": True, "order": 1, "reason": "unsupported"}], "warnings": []}])
        result = PsychologyEngine(client).critique([source], self.words, self.settings)
        self.assertEqual(result["selected"], [])
        self.assertTrue(any("explicitly approve" in item["reason"] for item in result["rejected"]))

    def test_metadata_uses_edited_display_text_and_rejects_removed_evidence(self):
        edited = [{**word, "display_text": "corrected" if index == 0 else None} for index, word in enumerate(self.words[:25])]
        supplied = {**metadata(), "evidence_quote": "corrected word1 word2 word3"}
        client = FakeClient([supplied])
        result = PsychologyEngine(client).write_metadata(edited, {"id": "one"}, self.settings)
        self.assertEqual(result["evidence_quote"], supplied["evidence_quote"])
        self.assertTrue(client.requests[0][1]["approved_edited_transcript"].startswith("corrected word1"))
        bad = FakeClient([metadata()])
        with self.assertRaises(ValidationError):
            PsychologyEngine(bad).write_metadata(edited, {"id": "one"}, self.settings)

    def test_hook_and_title_length_constraints(self):
        for change in ({"hook": "Too short"}, {"youtube_title": "x" * 60}):
            with self.assertRaises(ValidationError):
                MetadataResult.model_validate({**metadata(), **change})


class ClientTests(unittest.TestCase):
    class Reply(BaseModel):
        model_config = ConfigDict(extra="forbid")
        ok: bool

    def make_client(self, **changes):
        return LLMClient({"provider": "ollama", "base_url": "http://127.0.0.1:11434", "model": "test", "timeout": 5, **changes}, total_budget=8)

    def response(self, content, status=200, openai=False):
        result = {"choices": [{"message": {"content": content}, "finish_reason": "stop"}]} if openai else {"message": {"content": content}, "done": True}
        return httpx.Response(status, json=result, request=httpx.Request("POST", "http://127.0.0.1/api/chat"))

    @patch("llm_client.time.sleep")
    @patch("llm_client.httpx.Client")
    def test_malformed_output_is_bounded_to_three_calls(self, http_client, sleep):
        mock = MagicMock()
        mock.post.return_value = self.response("not json")
        http_client.return_value.__enter__.return_value = mock
        client = self.make_client()
        with self.assertRaisesRegex(LLMError, "3 attempts"):
            client.generate("Return JSON.", {}, self.Reply, "scout")
        self.assertEqual(mock.post.call_count, 3)
        self.assertEqual(client.calls_used, 3)

    @patch("llm_client.time.sleep")
    @patch("llm_client.httpx.Client")
    def test_shared_budget_stops_retry_before_extra_request(self, http_client, sleep):
        mock = MagicMock()
        mock.post.return_value = self.response("bad")
        http_client.return_value.__enter__.return_value = mock
        client = self.make_client()
        client.total_budget = 2
        with self.assertRaises(CallBudgetExceeded):
            client.generate("Return JSON.", {}, self.Reply, "scout")
        self.assertEqual(mock.post.call_count, 2)

    @patch("llm_client.httpx.Client")
    def test_schema_fallback_is_counted_and_still_locally_validated(self, http_client):
        mock = MagicMock()
        bad = httpx.Response(400, json={"error": "response_format json_schema unsupported"}, request=httpx.Request("POST", "https://example.test/v1/chat/completions"))
        mock.post.side_effect = [bad, self.response('{"ok":true}', openai=True)]
        http_client.return_value.__enter__.return_value = mock
        client = self.make_client(provider="openai_compatible", base_url="https://example.test/v1")
        result = client.generate("Return JSON.", {}, self.Reply, "scout")
        self.assertTrue(result.ok)
        self.assertEqual(client.calls_used, 2)
        self.assertEqual(mock.post.call_args_list[1].kwargs["json"]["response_format"]["type"], "json_object")

    @patch("llm_client.httpx.Client")
    def test_auth_error_does_not_echo_secret_or_retry(self, http_client):
        mock = MagicMock()
        secret = "sk-secret-that-must-never-appear"
        mock.post.return_value = httpx.Response(401, text=secret, request=httpx.Request("POST", "https://example.test/v1/chat/completions"))
        http_client.return_value.__enter__.return_value = mock
        client = self.make_client(provider="openai_compatible", base_url="https://example.test/v1", api_key=secret)
        with self.assertRaises(LLMError) as caught:
            client.generate("Return JSON.", {}, self.Reply, "scout")
        self.assertNotIn(secret, str(caught.exception))
        self.assertEqual(mock.post.call_count, 1)

    def test_remote_plaintext_api_key_rejected(self):
        with self.assertRaises(LLMError):
            self.make_client(provider="openai_compatible", base_url="http://example.test/v1", api_key="secret")


class StrategyTests(unittest.TestCase):
    def strategy_reply(self, ids):
        return {"summary": "Start with the clearest payoff, then vary the angle.", "order": [{"clip_id": item, "reason": "Distinct source-backed theme."} for item in ids], "assumptions": ["Timing is a starting experiment."], "confidence": "high", "checklist": ["Review exported video.", "Copy platform-specific caption.", "Upload manually."]}

    def test_posts_are_future_timezone_conversions_and_low_confidence_without_data(self):
        engine = PsychologyEngine(FakeClient([self.strategy_reply(["two", "one"])]))
        result = engine.posting_plan([{"id": "one"}, {"id": "two"}], {"creator_timezone": "Asia/Manila", "audience_timezone": "America/New_York", "post_hour": 19, "spacing_hours": 24})
        self.assertEqual(result["confidence"], "low")
        self.assertEqual(len(result["posts"]), 4)
        self.assertEqual(result["posts"][0]["clip_id"], "two")
        first = result["posts"][0]
        self.assertEqual(datetime.fromisoformat(first["audience_time"]), datetime.fromisoformat(first["creator_time"]))
        self.assertGreater(datetime.fromisoformat(first["audience_time"]), datetime.now(timezone.utc))
        self.assertTrue(any("unconfirmed" in item for item in result["warnings"]))

    def test_invented_or_duplicate_clip_ids_rejected(self):
        for ids in (["invented"], ["one", "one"]):
            engine = PsychologyEngine(FakeClient([self.strategy_reply(ids)]))
            with self.assertRaises(ValidationError):
                engine.posting_plan([{"id": "one"}], {})

    def test_platforms_and_observation_windows_do_not_mix(self):
        base = {"posted_at": "2026-11-20T12:00:00+00:00", "measured_at": "2026-11-21T12:00:00+00:00", "views": 100, "duration": 30}
        evidence = analytics_evidence([{**base, "platform": "tiktok"}, {**base, "platform": "youtube"}, {**base, "platform": "tiktok", "measured_at": "2026-11-27T12:00:00+00:00"}])
        self.assertEqual(len(evidence["groups"]), 3)
        self.assertEqual({item["observation_hours"] for item in evidence["groups"]}, {24, 168})

    def test_nonexistent_daylight_saving_hour_moves_to_real_local_time(self):
        # New York spring-forward skips 02:00 on 2026-03-08.
        now = datetime(2026, 3, 8, 5, tzinfo=timezone.utc)
        zone = ZoneInfo("America/New_York")
        chosen = _next_post_time(now, zone, 2)
        self.assertEqual(chosen.astimezone(zone).hour, 3)
        self.assertEqual(chosen.astimezone(zone).day, 8)


if __name__ == "__main__":
    unittest.main()
