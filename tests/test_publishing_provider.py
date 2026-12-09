"""Wire-boundary tests only. No Buffer account or storage service is contacted."""
from __future__ import annotations

import json
import tempfile
import unittest
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

import httpx

from publishing_provider import API_URL, BufferProvider, ProviderError


REAL_HTTP_CLIENT = httpx.Client
CONFIG = {
    "buffer_api_key": "private-test-buffer-key",
    "storage_endpoint": "https://account.r2.cloudflarestorage.com",
    "storage_region": "auto", "storage_bucket": "test-mindcut-clips",
    "storage_access_key": "private-test-access-key", "storage_secret_key": "private-test-storage-key",
    "storage_public_url": "https://media.example.com",
}
YT = {"id": "youtube-channel", "platform": "youtube", "name": "Test YouTube",
      "organization_id": "org-1", "connected": True, "automatic": True, "paused": False}
TT = {**YT, "id": "tiktok-channel", "platform": "tiktok", "name": "Test TikTok"}
COPY = {"title": "A useful pause", "description": "Describe the pattern. #Psychology",
        "caption": "Notice the pattern.", "hashtags": ["Psychology", "Habits"],
        "privacy": "public", "made_for_kids": False, "is_ai_generated": False, "category_id": "27"}


def future(hours=3):
    return (datetime.now(timezone.utc) + timedelta(hours=hours)).isoformat()


def remote(account=YT, **changes):
    return {"id": "post-123", "channelId": account["id"], "status": "scheduled",
            "dueAt": future(), "sentAt": None, "schedulingType": "automatic", "externalLink": None,
            "allowedActions": ["deletePost"], "error": None, **changes}


def created(post=None):
    return {"data": {"createPost": {"__typename": "PostActionSuccess", "post": post or remote()}}}


@contextmanager
def transport(handler):
    calls = []

    def wrapped(request):
        calls.append(request)
        return handler(request, len(calls))

    def client(**kwargs):
        return REAL_HTTP_CLIENT(transport=httpx.MockTransport(wrapped), **kwargs)

    with patch("publishing_provider.httpx.Client", side_effect=client):
        yield calls


class BufferProviderTests(unittest.TestCase):
    def setUp(self):
        self.provider = BufferProvider(CONFIG)

    def schedule(self, account=YT, payload=None, due_at=None):
        return self.provider.schedule(account, {"url": "https://media.example.com/a.mp4"}, payload or COPY, due_at or future())

    def test_channels_are_real_filtered_and_fail_closed_for_reminders_and_permissions(self):
        normal = {"id": "yt", "name": "Creator", "service": "youtube", "organizationId": "org-1",
                  "timezone": "Asia/Manila", "isDisconnected": False, "isLocked": False,
                  "isQueuePaused": False, "allowedActions": ["scheduleUpdates"],
                  "metadata": {"defaultToReminders": False}}

        def handler(request, n):
            query = json.loads(request.content)["query"]
            self.assertEqual(str(request.url), API_URL)
            self.assertEqual(request.headers["authorization"], f"Bearer {CONFIG['buffer_api_key']}")
            if n == 1:
                self.assertIn("organizations", query)
                return httpx.Response(200, json={"data": {"account": {"organizations": [{"id": "org-1", "name": "Org"}]}}})
            return httpx.Response(200, json={"data": {"channels": [normal,
                {**normal, "id": "tt", "service": "tiktok", "metadata": {"defaultToReminders": True}},
                {**normal, "id": "locked", "isLocked": True},
                {**normal, "id": "no-permission", "allowedActions": []},
                {**normal, "id": "other", "service": "instagram"},
                {**normal, "id": "unknown-reminders", "metadata": None}]}})

        with transport(handler) as calls:
            rows = self.provider.list_accounts()
        self.assertEqual(len(calls), 2)
        self.assertEqual(len(rows), 5)
        self.assertTrue(rows[0]["automatic"])
        self.assertFalse(rows[1]["automatic"])
        self.assertFalse(rows[2]["connected"])
        self.assertFalse(rows[3]["automatic"])
        self.assertFalse(rows[4]["automatic"])
        self.assertNotIn(CONFIG["buffer_api_key"], json.dumps(rows))

    def test_youtube_wire_shape_matches_create_post_schema(self):
        due = (datetime.now(timezone.utc) + timedelta(days=1)).astimezone(timezone(timedelta(hours=8))).isoformat()

        def handler(request, _):
            body = json.loads(request.content)
            self.assertIn("CreatePostInput!", body["query"])
            value = body["variables"]["input"]
            self.assertEqual(value["assets"], [{"video": {"url": "https://media.example.com/a.mp4"}}])
            self.assertEqual(value["schedulingType"], "automatic")
            self.assertEqual(value["mode"], "customScheduled")
            self.assertTrue(value["dueAt"].endswith("Z"))
            self.assertEqual(value["text"].count("#Psychology"), 1)
            self.assertTrue(value["text"].endswith("#Habits"))
            self.assertEqual(value["metadata"]["youtube"], {"title": COPY["title"], "type": "short", "categoryId": "27",
                             "privacy": "public", "madeForKids": False, "isAiGenerated": False})
            return httpx.Response(200, json=created(remote(dueAt=value["dueAt"])))

        with transport(handler) as calls:
            result = self.schedule(due_at=due)
        self.assertEqual(result["state"], "scheduled")
        self.assertEqual(result["remote_id"], "post-123")
        self.assertEqual(len(calls), 1)

    def test_tiktok_uses_video_caption_and_supported_metadata_only(self):
        def handler(request, _):
            value = json.loads(request.content)["variables"]["input"]
            self.assertEqual(value["metadata"], {"tiktok": {"isAiGenerated": True}})
            self.assertTrue(value["text"].startswith(COPY["caption"]))
            self.assertNotIn("privacy", value)
            self.assertNotIn("madeForKids", str(value))
            return httpx.Response(200, json=created(remote(TT)))
        with transport(handler):
            self.assertEqual(self.schedule(TT, {**COPY, "is_ai_generated": True})["state"], "scheduled")

    def test_preflight_rejects_unsupported_interactions_before_network(self):
        with patch("publishing_provider.httpx.Client") as client:
            for key in ("disable_comments", "allow_duet", "allow_stitch"):
                with self.subTest(key=key), self.assertRaisesRegex(ProviderError, "cannot set TikTok"):
                    self.provider.validate_payload(TT, {**COPY, key: False})
            client.assert_not_called()

    def test_preflight_enforces_reviewed_copy_in_utf16_units_and_valid_choices(self):
        bad = [
            {**COPY, "title": "😀" * 51}, {**COPY, "title": "<broken>"},
            {**COPY, "description": "😀" * 2501}, {**COPY, "category_id": "999"},
            {**COPY, "privacy": "private"}, {**COPY, "made_for_kids": "false"},
            {key: value for key, value in COPY.items() if key != "made_for_kids"},
            {**COPY, "hashtags": ["not one tag"]}, {**COPY, "unrecognized": True},
        ]
        for payload in bad:
            with self.subTest(payload=payload), self.assertRaises(ProviderError):
                self.provider.validate_payload(YT, payload)
        with self.assertRaisesRegex(ProviderError, "five hashtags"):
            self.provider.validate_payload(TT, {**COPY, "caption": "#one #two #three #four", "hashtags": ["five", "six"]})
        self.provider.validate_payload(YT, COPY)

    def test_incomplete_config_constructs_but_key_is_required_for_api(self):
        provider = BufferProvider({})
        with patch("publishing_provider.httpx.Client") as client, self.assertRaisesRegex(ProviderError, "API key"):
            provider.list_accounts()
        client.assert_not_called()

    def test_not_ready_accounts_and_past_or_naive_times_make_no_mutation(self):
        with patch("publishing_provider.httpx.Client") as client:
            for change in ({"connected": False}, {"automatic": False}, {"paused": True}):
                with self.assertRaises(ProviderError):
                    self.schedule({**YT, **change})
            for value in ("2020-01-01T00:00:00Z", "2030-01-01T12:00:00", "invalid"):
                with self.assertRaises(ProviderError):
                    self.schedule(due_at=value)
        client.assert_not_called()

    def test_mutation_network_timeout_is_uncertain_and_never_retried(self):
        def timeout(request, _):
            raise httpx.ReadTimeout(f"sensitive {CONFIG['buffer_api_key']}", request=request)
        with transport(timeout) as calls, self.assertRaises(ProviderError) as caught:
            self.schedule()
        self.assertTrue(caught.exception.uncertain)
        self.assertNotIn(CONFIG["buffer_api_key"], str(caught.exception))
        self.assertEqual(len(calls), 1)

    def test_http_rejection_and_server_ambiguity_are_distinct(self):
        for status, uncertain in ((401, False), (429, False), (500, True), (502, True)):
            with self.subTest(status=status), transport(lambda request, n: httpx.Response(status, text="private")) as calls:
                with self.assertRaises(ProviderError) as caught:
                    self.schedule()
                self.assertEqual(caught.exception.uncertain, uncertain)
                self.assertEqual(len(calls), 1)

    def test_graphql_typed_rejection_is_redacted_and_not_a_retry_ambiguity(self):
        response = {"data": {"createPost": {"__typename": "InvalidInputError", "message": f"Invalid {CONFIG['buffer_api_key']} https://signed.example.com/?secret=abc"}}}
        with transport(lambda request, n: httpx.Response(200, json=response)), self.assertRaises(ProviderError) as caught:
            self.schedule()
        self.assertFalse(caught.exception.uncertain)
        self.assertIn("[redacted]", str(caught.exception))
        self.assertNotIn("secret=abc", str(caught.exception))

    def test_graphql_partial_data_and_unknown_errors_are_uncertain(self):
        for body in (
            {"data": created()["data"], "errors": [{"extensions": {"code": "BAD_USER_INPUT"}}]},
            {"data": None, "errors": [{"extensions": {"code": "UNEXPECTED"}}]},
            {"data": {"createPost": {"__typename": "UnexpectedError", "message": "Failed"}}},
        ):
            with transport(lambda request, n: httpx.Response(200, json=body)), self.assertRaises(ProviderError) as caught:
                self.schedule()
            self.assertTrue(caught.exception.uncertain)
        with transport(lambda request, n: httpx.Response(200, json={"errors": [{"extensions": {"code": "UNAUTHORIZED"}}]})), self.assertRaises(ProviderError) as caught:
            self.schedule()
        self.assertFalse(caught.exception.uncertain)

    def test_malformed_creation_and_unconfirmed_schedule_are_uncertain(self):
        cases = [httpx.Response(200, text="not json"), httpx.Response(200, json=[]),
                 httpx.Response(200, json=created(remote(channelId="another-channel"))),
                 httpx.Response(200, json=created(remote(schedulingType="notification"))),
                 httpx.Response(200, json=created(remote(dueAt=None))),
                 httpx.Response(200, json=created(remote(status="sending")))]
        for response in cases:
            with transport(lambda request, n: response), self.assertRaises(ProviderError) as caught:
                self.schedule()
            self.assertTrue(caught.exception.uncertain)

    def test_inspect_uses_actual_sent_time_and_retains_youtube_watch_url(self):
        sent = "2026-10-25T13:25:00Z"
        post = remote(status="sent", sentAt=sent, externalLink="https://www.youtube.com/watch?v=abc123")
        with transport(lambda request, n: httpx.Response(200, json={"data": {"post": post}})):
            result = self.provider.inspect(YT, "post-123")
        self.assertEqual(result["state"], "published")
        self.assertEqual(result["published_at"], "2026-10-25T13:25:00.000Z")
        self.assertEqual(result["url"], post["externalLink"])
        with transport(lambda request, n: httpx.Response(200, json={"data": {"post": remote(status="sent", sentAt=None)}})):
            self.assertNotIn("published_at", self.provider.inspect(YT, "post-123"))

    def test_confirmed_draft_keeps_its_id_without_claiming_a_schedule(self):
        with transport(lambda request, n: httpx.Response(200, json=created(remote(status="needs_approval", dueAt=None)))):
            result = self.schedule()
        self.assertEqual(result["remote_id"], "post-123")
        self.assertEqual(result["state"], "draft")
        self.assertNotIn("due_at", result)

    def test_notification_or_sending_is_never_claimed_published(self):
        for post in (remote(status="sent", schedulingType="notification"), remote(status="sending")):
            with transport(lambda request, n: httpx.Response(200, json={"data": {"post": post}})):
                self.assertEqual(self.provider.inspect(YT, "post-123")["state"], "unknown")

    def test_cancel_checks_exact_post_then_deletes_single_id(self):
        def handler(request, n):
            body = json.loads(request.content)
            self.assertEqual(body["variables"], {"input": {"id": "post-123"}})
            if n == 1:
                return httpx.Response(200, json={"data": {"post": remote()}})
            self.assertIn("deletePost(input: $input)", body["query"])
            self.assertNotIn("emptyQueue", body["query"])
            return httpx.Response(200, json={"data": {"deletePost": {"__typename": "DeletePostSuccess", "id": "post-123"}}})
        with transport(handler) as calls:
            self.assertEqual(self.provider.cancel(YT, "post-123"), {"remote_id": "post-123", "state": "cancelled"})
        self.assertEqual(len(calls), 2)

    def test_cancel_never_deletes_published_sending_or_near_due_posts(self):
        for post in (remote(status="sent"), remote(status="sending"), remote(status="draft"),
                     remote(dueAt=future(.01)), remote(allowedActions=[]), remote(channelId="another-channel")):
            with transport(lambda request, n: httpx.Response(200, json={"data": {"post": post}})) as calls:
                with self.assertRaises(ProviderError):
                    self.provider.cancel(YT, "post-123")
                self.assertEqual(len(calls), 1)

    def test_ambiguous_cancellation_is_not_retried(self):
        def handler(request, n):
            if n == 1:
                return httpx.Response(200, json={"data": {"post": remote()}})
            raise httpx.ReadTimeout("timeout", request=request)
        with transport(handler) as calls, self.assertRaises(ProviderError) as caught:
            self.provider.cancel(YT, "post-123")
        self.assertTrue(caught.exception.uncertain)
        self.assertEqual(len(calls), 2)

    def test_metrics_preserve_unknowns_and_actual_ingestion_time(self):
        post = remote(status="sent", sentAt="2026-11-01T12:00:00Z")
        post.update(metricsUpdatedAt="2026-11-03T12:01:00Z", metrics=[
            {"type": "views", "name": "Views", "value": 1234, "unit": "count"},
            {"type": "reactions", "name": "Likes", "value": 32, "unit": "count"},
            {"type": "comments", "name": "Comments", "value": 0, "unit": "count"}])
        with transport(lambda request, n: httpx.Response(200, json={"data": {"post": post}})):
            metrics = self.provider.read_metrics(YT, "post-123")
        self.assertEqual(metrics["views"], 1234)
        self.assertEqual(metrics["likes"], 32)
        self.assertEqual(metrics["comments"], 0)
        self.assertIsNone(metrics["shares"])
        self.assertEqual(metrics["unavailable_fields"], ["shares"])
        self.assertEqual(metrics["metric_sources"]["likes"], "reactions")
        self.assertEqual(metrics["metrics_updated_at"], "2026-11-03T12:01:00.000Z")
        self.assertTrue(metrics["experimental"])
        self.assertTrue(metrics["zero_value_caveat"])

    def test_metrics_never_substitute_impressions_for_views_or_coerce_invalid_counts(self):
        post = remote(status="sent")
        post.update(metricsUpdatedAt=None, metrics=[
            {"type": "impressions", "value": 900, "unit": "count"},
            {"type": "comments", "value": True, "unit": "count"},
            {"type": "shares", "value": -1, "unit": "count"},
            {"type": "reactions", "value": 1.5, "unit": "count"}])
        with transport(lambda request, n: httpx.Response(200, json={"data": {"post": post}})):
            metrics = self.provider.read_metrics(YT, "post-123")
        for name in ("views", "likes", "comments", "shares", "published_at", "metrics_updated_at"):
            self.assertIsNone(metrics[name])

    def test_optional_metrics_unavailable_never_turns_post_into_failure(self):
        for body in ({"errors": [{"extensions": {"code": "FORBIDDEN"}}]},
                     {"data": {"post": remote(status="sent", metrics=None)}},
                     {"data": {"post": remote(status="sent", channelId="wrong", metrics=[])}},
                     {"data": {"post": remote(status="scheduled", metrics=[])}}):
            with transport(lambda request, n: httpx.Response(200, json=body)):
                self.assertIsNone(self.provider.read_metrics(YT, "post-123"))


class StorageBridgeTests(unittest.TestCase):
    def setUp(self):
        self.provider = BufferProvider(CONFIG)
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "test-only.mp4"
        # Test-only wire fixture, never passed off as a verified rendered video.
        self.path.write_bytes(b"test-only-mp4-wire-fixture")

    def public_head(self, request, _):
        self.assertNotIn("authorization", request.headers)
        self.assertEqual(request.method, "HEAD")
        return httpx.Response(200, headers={"content-type": "video/mp4", "content-length": str(self.path.stat().st_size)})

    def test_upload_stream_is_exact_and_object_key_is_idempotent(self):
        sdk = MagicMock()
        written = []
        sdk.put_object.side_effect = lambda **kwargs: written.append({**kwargs, "Body": kwargs["Body"].read()})
        with patch("boto3.client", return_value=sdk) as factory, transport(self.public_head):
            first = self.provider.upload_media(self.path, "local-post-123")
            second = self.provider.upload_media(self.path, "local-post-123")
        self.assertEqual(first, second)
        self.assertIn("/local-post-123/", first["key"])
        self.assertNotIn(CONFIG["storage_secret_key"], first["key"])
        self.assertEqual(written[0]["Body"], self.path.read_bytes())
        self.assertEqual(written[0]["ContentType"], "video/mp4")
        self.assertEqual(written[0]["ContentLength"], self.path.stat().st_size)
        self.assertNotIn("ACL", written[0])
        self.assertEqual(factory.call_args.kwargs["config"].retries["total_max_attempts"], 1)
        self.assertEqual(sdk.close.call_count, 2)

    def test_unsafe_urls_and_invalid_post_id_never_write(self):
        for value in ("http://media.example.com", "https://localhost", "https://127.0.0.1", "https://[::1]",
                      "https://169.254.169.254/", "https://media.example.com/?expires=soon", "https://user:pass@media.example.com"):
            with patch("boto3.client") as factory, self.assertRaises(ProviderError):
                BufferProvider({**CONFIG, "storage_public_url": value}).upload_media(self.path, "post-id")
            factory.assert_not_called()
        with patch("boto3.client") as factory, self.assertRaises(ProviderError):
            self.provider.upload_media(self.path, "../../bad")
        factory.assert_not_called()

    def test_unreadable_public_object_is_rejected_without_buffer_submission(self):
        with patch("boto3.client", return_value=MagicMock()), transport(lambda request, n: httpx.Response(403)) as calls:
            with self.assertRaisesRegex(ProviderError, "not publicly readable"):
                self.provider.upload_media(self.path, "post-id")
        self.assertTrue(all(str(call.url).startswith("https://media.example.com/") for call in calls))

    def test_storage_sdk_failure_is_redacted_and_does_not_claim_post_creation(self):
        sdk = MagicMock()
        sdk.put_object.side_effect = RuntimeError(CONFIG["storage_secret_key"])
        with patch("boto3.client", return_value=sdk), self.assertRaises(ProviderError) as caught:
            self.provider.upload_media(self.path, "post-id")
        self.assertFalse(caught.exception.uncertain)
        self.assertNotIn(CONFIG["storage_secret_key"], str(caught.exception))
        self.assertIn("no Buffer post", str(caught.exception))
        sdk.close.assert_called_once()

    def test_storage_public_check_falls_back_to_one_byte_range(self):
        def handler(request, n):
            if n == 1:
                return httpx.Response(405)
            self.assertEqual(request.headers["range"], "bytes=0-0")
            return httpx.Response(206, content=b"x", headers={"content-type": "video/mp4", "content-range": f"bytes 0-0/{self.path.stat().st_size}"})
        with patch("boto3.client", return_value=MagicMock()), transport(handler) as calls:
            self.provider.upload_media(self.path, "post-id")
        self.assertEqual(len(calls), 2)

    def test_export_change_during_upload_is_detected(self):
        sdk = MagicMock()
        sdk.put_object.side_effect = lambda **kwargs: self.path.write_bytes(b"changed-new-export")
        with patch("boto3.client", return_value=sdk), self.assertRaisesRegex(ProviderError, "changed during upload"):
            self.provider.upload_media(self.path, "post-id")


if __name__ == "__main__":
    unittest.main()
