"""YouTube previews use bounded metadata only; no source video is fetched."""
from contextlib import contextmanager
import json
import unittest
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from main import app
from youtube_preview import MAX_RESPONSE_BYTES, video_preview


VIDEO_ID = "dQw4w9WgXcQ"
URL = f"https://www.youtube.com/watch?v={VIDEO_ID}"
REAL_CLIENT = httpx.Client
METADATA = {"type": "video", "title": "A clear video title", "author_name": "A creator"}


@contextmanager
def response_transport(handler):
    requests = []
    options = []

    def respond(request):
        requests.append(request)
        return handler(request)

    def client(**kwargs):
        options.append(kwargs)
        return REAL_CLIENT(transport=httpx.MockTransport(respond), **kwargs)

    with patch("youtube_preview.httpx.Client", side_effect=client):
        yield requests, options


class YouTubePreviewTests(unittest.TestCase):
    def test_canonical_link_uses_fixed_metadata_host_and_no_credentials(self):
        with response_transport(lambda _: httpx.Response(200, json=METADATA)) as (requests, options):
            data = video_preview(f"https://youtu.be/{VIDEO_ID}?list=PL_test&t=36")
        self.assertTrue(data["ok"])
        self.assertEqual(data["url"], URL)
        self.assertEqual(data["video_id"], VIDEO_ID)
        self.assertEqual(data["channel"], "A creator")
        self.assertEqual(data["thumbnail_url"], f"https://i.ytimg.com/vi/{VIDEO_ID}/hqdefault.jpg")
        self.assertEqual(len(requests), 1)
        request = requests[0]
        self.assertEqual(request.url.host, "www.youtube.com")
        self.assertEqual(request.url.path, "/oembed")
        self.assertEqual(dict(request.url.params), {"url": URL, "format": "json"})
        self.assertNotIn("authorization", request.headers)
        self.assertNotIn("cookie", request.headers)
        self.assertFalse(options[0]["follow_redirects"])
        self.assertLessEqual(options[0]["timeout"].read, 7)

    def test_invalid_or_arbitrary_links_never_issue_requests(self):
        with patch("youtube_preview.httpx.Client") as client:
            for url in [
                "https://127.0.0.1/private", "http://169.254.169.254/latest/meta-data",
                "https://www.youtube.com.evil.invalid/watch?v=" + VIDEO_ID,
                "https://www.youtube.com@evil.invalid/watch?v=" + VIDEO_ID,
                "https://user:password@www.youtube.com/watch?v=" + VIDEO_ID,
                "https://www.youtube.com:8443/watch?v=" + VIDEO_ID,
                "https://www.youtube.com/playlist?list=PL_test",
                URL + "&v=abcdefghijk", URL + "&V=abcdefghijk",
                "file:///tmp/secret", "", None,
            ]:
                with self.subTest(url=url), self.assertRaises(ValueError):
                    video_preview(url)
            client.assert_not_called()

    def test_remote_markup_and_remote_thumbnail_urls_are_not_embedded(self):
        malicious = {**METADATA, "title": " <img src=x onerror=alert(1)> \n title ",
                     "author_name": " \tChannel\nname ", "html": "<script>alert(1)</script>",
                     "thumbnail_url": "http://127.0.0.1/private", "author_url": "javascript:alert(1)"}
        with response_transport(lambda _: httpx.Response(200, json=malicious)):
            data = video_preview(URL)
        self.assertTrue(data["ok"])
        self.assertEqual(data["title"], "<img src=x onerror=alert(1)> title")
        self.assertEqual(data["channel"], "Channel name")
        self.assertNotIn("html", data)
        self.assertNotIn("author_url", data)
        self.assertEqual(data["thumbnail_url"], f"https://i.ytimg.com/vi/{VIDEO_ID}/hqdefault.jpg")

    def test_redirect_private_and_missing_metadata_preserve_optional_preview(self):
        for response in [
            httpx.Response(302, headers={"Location": "http://127.0.0.1/private"}),
            httpx.Response(401), httpx.Response(404), httpx.Response(429),
            httpx.Response(200, json={"type": "video"}),
            httpx.Response(200, json={**METADATA, "title": ["not", "text"]}),
            httpx.Response(200, json={**METADATA, "type": "link"}),
            httpx.Response(200, json=[]),
            httpx.Response(200, text="<html>Sign in</html>"),
            httpx.Response(200, content=b"{broken", headers={"Content-Type": "application/json"}),
        ]:
            with self.subTest(status=response.status_code), response_transport(lambda _: response) as (requests, _):
                data = video_preview(URL)
            self.assertFalse(data["ok"])
            self.assertEqual(data["url"], URL)
            self.assertEqual(len(requests), 1)
            self.assertIn("try importing", data["message"])

    def test_response_body_and_text_lengths_are_bounded(self):
        class LargeStream(httpx.SyncByteStream):
            def __iter__(self):
                for _ in range(100):
                    yield b" " * 8192

        for response in [
            httpx.Response(200, headers={"Content-Type": "application/json", "Content-Length": str(MAX_RESPONSE_BYTES + 1)}),
            httpx.Response(200, headers={"Content-Type": "application/json"}, stream=LargeStream()),
        ]:
            with response_transport(lambda _: response):
                self.assertFalse(video_preview(URL)["ok"])
        with response_transport(lambda _: httpx.Response(200, json={**METADATA, "title": "T" * 500, "author_name": "C" * 500})):
            data = video_preview(URL)
        self.assertEqual(len(data["title"]), 300)
        self.assertEqual(len(data["channel"]), 160)

    def test_transport_failure_returns_fallback_without_internal_error_details(self):
        def failing(_):
            raise httpx.ConnectError("sensitive proxy configuration")
        with response_transport(failing):
            data = video_preview(URL)
        self.assertFalse(data["ok"])
        self.assertNotIn("sensitive", json.dumps(data))

    def test_api_is_read_only_and_validates_url_before_network(self):
        # No lifespan, worker startup, storage, or source download is needed.
        client = TestClient(app)
        try:
            with response_transport(lambda _: httpx.Response(200, json=METADATA)), \
                    patch("main.store", side_effect=AssertionError("preview must not create jobs")) as store, \
                    patch("main.manager", side_effect=AssertionError("preview must not queue work")) as manager:
                response = client.get("/api/youtube/preview", params={"url": URL})
                self.assertEqual(response.status_code, 200)
                self.assertTrue(response.json()["ok"])
                store.assert_not_called()
                manager.assert_not_called()
            with patch("youtube_preview.httpx.Client") as network:
                self.assertEqual(client.get("/api/youtube/preview", params={"url": "http://127.0.0.1/"}).status_code, 400)
                self.assertEqual(client.get("/api/youtube/preview", params={"url": "x" * 4097}).status_code, 422)
                network.assert_not_called()
        finally:
            client.close()


if __name__ == "__main__":
    unittest.main()
