"""Regression checks for the 1.4 release paths and safe failure handling."""

from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from clipsai_engine import discover
from config import atomic_json, runtime_settings
from native_youtube import ProviderError, YouTubeProvider, begin, complete
from psychology_engine import validate_candidate
from publishing import PublishingStore
from schemas import Settings


class ReleaseIntegrationTests(TestCase):
    def test_legacy_router_preserves_saved_key_and_explicit_other_endpoints(self):
        with TemporaryDirectory() as folder, patch("config.DATA_DIR", Path(folder)), patch("config.desktop_mode", return_value=True):
            path = Path(folder) / "settings.json"
            config = {"provider": "openai_compatible", "model": "auto", "api_key": "fixture",
                      "base_url": "http://localhost:3001/v1"}
            atomic_json(path, config)
            self.assertEqual(runtime_settings()["base_url"], "http://127.0.0.1:31415/v1")
            self.assertEqual(runtime_settings()["api_key"], "fixture")
            atomic_json(path, {**config, "base_url": "http://127.0.0.1:4321/v1"})
            self.assertEqual(runtime_settings()["base_url"], "http://127.0.0.1:4321/v1")

    def test_clip_candidates_use_exact_word_edges_and_remove_overlaps(self):
        words = [{"id": f"w{i}", "start": i * .7, "end": i * .7 + .55,
                  "text": f"topic{i}." if i % 8 == 7 else f"word{i}"}
                 for i in range(150)]
        settings = Settings(analysis_mode="clipsai", min_duration=5, max_duration=15).model_dump()
        candidates = discover(words, settings)["candidates"]
        self.assertGreater(len(candidates), 3)
        lookup = {word["id"]: word for word in words}
        for index, candidate in enumerate(candidates):
            validate_candidate(candidate, words, settings)
            a, b = candidate["source_start"], candidate["source_end"]
            self.assertEqual(a, lookup[candidate["start_word_id"]]["start"])
            self.assertEqual(b, lookup[candidate["end_word_id"]]["end"])
            self.assertGreaterEqual(b-a, 5)
            self.assertLessEqual(b-a, 15)
            for other in candidates[:index]:
                c, d = other["source_start"], other["source_end"]
                self.assertLess(max(0, min(b, d) - max(a, c)) / min(b-a, d-c), .30)

    def test_native_channel_survives_buffer_sync_and_keeps_private_draft(self):
        with TemporaryDirectory() as folder:
            store = PublishingStore(Path(folder) / "pub.sqlite3")
            native = {"id": "native-youtube:channel", "channel_id": "channel", "provider": "youtube", "platform": "youtube"}
            buffer = {"id": "buffer-channel", "platform": "youtube"}
            store.replace_accounts([native], provider="youtube")
            store.replace_accounts([buffer], provider="buffer")
            self.assertEqual({account["id"] for account in store.accounts()}, {native["id"], buffer["id"]})
            store.replace_accounts([], provider="buffer")
            remaining = store.accounts()
            self.assertEqual(len(remaining), 1)
            self.assertTrue(remaining[0].pop("last_synced_at"))
            self.assertEqual(remaining, [native])
            status = YouTubeProvider._normalize(native, {"id": "abcdefghijk", "snippet": {"channelId": "channel"},
                                                          "status": {"privacyStatus": "private"}})
            self.assertEqual(status["state"], "draft")

    def test_google_pkce_state_is_single_use_and_callback_needs_authorization(self):
        from urllib.parse import parse_qs, urlsplit
        url = begin("10000-test.apps.googleusercontent.com", "desktop-secret", "http://127.0.0.1:8123/callback")
        query = parse_qs(urlsplit(url).query)
        self.assertEqual(query["code_challenge_method"], ["S256"])
        self.assertEqual(len(query["code_challenge"][0]), 43)
        state = query["state"][0]
        with self.assertRaises(ValueError):
            complete(state, "")
        with patch("native_youtube._token") as token, self.assertRaises(ValueError):
            complete(state, "different-code")
        token.assert_not_called()

    def test_native_upload_checks_the_same_session_and_bounds_retries(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "clip.mp4"
            path.write_bytes(b"fixture video")
            channel = {"id": "native-youtube:channel", "channel_id": "channel"}
            calls, checkpoints = [], []

            def request(method, url, token, **kwargs):
                calls.append(method)
                if method == "POST":
                    return SimpleNamespace(headers={"Location": "https://www.googleapis.com/upload/session"})
                if kwargs["headers"]["Content-Range"].startswith("bytes */"):
                    return SimpleNamespace(status_code=308, headers={})
                raise ProviderError("Temporary provider failure", uncertain=True)

            with (patch("publishing_config.DATA_DIR", Path(folder)),
                  patch.object(YouTubeProvider, "_access", return_value="fixture"),
                  patch.object(YouTubeProvider, "channels", return_value=[channel]),
                  patch("native_youtube._request", side_effect=request),
                  patch("native_youtube.time.sleep")):
                with self.assertRaises(ProviderError):
                    YouTubeProvider().submit(channel, path, {"privacy": "private", "title": "Draft", "made_for_kids": False},
                                             "", None, checkpoints.append)
            self.assertEqual(calls.count("POST"), 1)
            self.assertEqual(len(checkpoints), 1)
            self.assertLessEqual(len(calls), 8)
