"""Focused unit checks and actual FFmpeg integration tests; no production mocks."""
import math
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import processor


def word(index, start, end, text=None):
    return {"id": f"w{index:06d}", "start": start, "end": end, "text": text or f"word{index}", "display_text": None}


class EditPlanTests(unittest.TestCase):
    def setUp(self):
        self.words = [word(1, 1, 1.3, "Your"), word(2, 1.4, 1.8, "attention"), word(3, 3, 3.5, "has"), word(4, 5, 5.5, "value.")]

    def test_multiple_cuts_map_every_word_to_output(self):
        plan = processor.build_edit_plan(self.words, "w000001", "w000004", {"remove_silence": True, "silence_keep": 0.2}, silences=[{"start": 1.8, "end": 3}, {"start": 3.5, "end": 5}])
        self.assertEqual(len(plan["intervals"]), 3)
        self.assertAlmostEqual(plan["removed_seconds"], 2.3)
        self.assertAlmostEqual(plan["words"][2]["start"], 1.08)
        self.assertAlmostEqual(plan["words"][3]["start"], 1.78)
        for mapped in plan["words"]:
            self.assertAlmostEqual(mapped["end"] - mapped["start"], mapped["source_end"] - mapped["source_start"])
            self.assertLessEqual(mapped["end"], plan["duration"])

    def test_silence_analysis_cannot_cut_spoken_words(self):
        plan = processor.build_edit_plan(self.words, "w000001", "w000004", {"remove_silence": True}, silences=[{"start": 0, "end": 6}])
        self.assertEqual(len(plan["words"]), 4)
        for item in plan["words"]:
            self.assertGreater(item["end"], item["start"])

    def test_no_audio_silence_means_no_silence_cut(self):
        plan = processor.build_edit_plan(self.words, "w000001", "w000004", {"remove_silence": True}, silences=[])
        self.assertEqual(len(plan["intervals"]), 1)
        self.assertEqual(plan["removed_seconds"], 0)

    def test_explicit_word_exclusion_is_a_real_cut(self):
        plan = processor.build_edit_plan(self.words, "w000001", "w000004", {"remove_silence": False}, excluded_word_ids=["w000003"])
        self.assertEqual([w["id"] for w in plan["words"]], ["w000001", "w000002", "w000004"])
        self.assertEqual(len(plan["intervals"]), 2)
        self.assertFalse(any(s["start"] < 3.5 and s["end"] > 3 for s in plan["intervals"]))

    def test_unknown_or_reversed_boundaries_rejected(self):
        for first, last in [("invented", "w000004"), ("w000004", "w000001")]:
            with self.assertRaises(processor.MediaError):
                processor.build_edit_plan(self.words, first, last, {})

    def test_nonfinite_duplicate_and_unordered_transcript_rejected(self):
        for words in [[word(1, 0, math.nan)], [word(1, 0, 1), word(1, 1, 2)], [word(1, 2, 3), word(2, 1, 2)]]:
            with self.assertRaises(processor.MediaError):
                processor.build_edit_plan(words, "w000001", "w000001", {})

    def test_ass_text_does_not_execute_markup(self):
        escaped = processor._ass_text(r"{\p1} malicious \N caption")
        self.assertNotIn("\\", escaped)
        self.assertNotIn("{", escaped)
        self.assertNotIn("}", escaped)

    def test_private_url_rejected(self):
        for url in ["http://127.0.0.1/video.mp4", "http://[::1]/video.mp4", "file:///etc/passwd", "http://user:pass@example.com/v.mp4"]:
            with self.assertRaises(processor.MediaError):
                processor._public_address(url)


class YouTubeSourceTests(unittest.TestCase):
    VIDEO_ID = "YE7VzlLtp-4"
    CANONICAL = "https://www.youtube.com/watch?v=YE7VzlLtp-4"

    def test_known_video_forms_canonicalize_without_dns(self):
        urls = [
            self.CANONICAL,
            f"http://youtube.com:80/watch?v={self.VIDEO_ID}&t=60&list=ignored",
            f"https://www.youtube.com:443/watch?feature=shared&v={self.VIDEO_ID}",
            f"https://m.youtube.com/watch?v={self.VIDEO_ID}",
            f"https://music.youtube.com/watch?v={self.VIDEO_ID}",
            f"https://www.youtube.com/shorts/{self.VIDEO_ID}?si=share-token",
            f"https://m.youtube.com/shorts/{self.VIDEO_ID}/",
            f"https://www.youtube.com/embed/{self.VIDEO_ID}?start=30",
            f"https://youtu.be/{self.VIDEO_ID}?si=share-token&t=10",
        ]
        with patch("processor.socket.getaddrinfo", side_effect=AssertionError("No DNS preflight for a canonical provider")):
            for url in urls:
                with self.subTest(url=url):
                    self.assertEqual(processor._canonical_youtube_url(url), self.CANONICAL)

    def test_invalid_provider_links_never_reach_any_downloader(self):
        bad = [
            "https://www.youtube.com/redirect?q=https://127.0.0.1/video.mp4",
            f"https://www.youtube.com/attribution_link?u=/watch?v={self.VIDEO_ID}",
            "https://www.youtube.com/playlist?list=PLexample",
            f"https://www.youtube.com/watch?v={self.VIDEO_ID}&v=aaaaaaaaaaa",
            f"https://www.youtube.com/watch?v={self.VIDEO_ID}&%76={self.VIDEO_ID}",
            f"https://www.youtube.com/watch?v={self.VIDEO_ID}&V=aaaaaaaaaaa",
            f"https://youtu.be/{self.VIDEO_ID}?v=aaaaaaaaaaa",
            f"https://www.youtube.com/embed/{self.VIDEO_ID}?v={self.VIDEO_ID}",
            "https://www.youtube.com/watch?v=short-id",
            f"https://www.youtube.com/watch?v={self.VIDEO_ID}extra",
            f"https://www.youtube.com/shorts/{self.VIDEO_ID}/other",
            f"https://user:password@www.youtube.com/watch?v={self.VIDEO_ID}",
            f"https://@www.youtube.com/watch?v={self.VIDEO_ID}",
            f"https://www.youtube.com:8443/watch?v={self.VIDEO_ID}",
            f"https://www.youtube.com:80/watch?v={self.VIDEO_ID}",
            f"https://www.youtube.com:bad/watch?v={self.VIDEO_ID}",
            f"ftp://www.youtube.com/watch?v={self.VIDEO_ID}",
            f"https://www.you\ntube.com/watch?v={self.VIDEO_ID}",
            f"https://www.youtube.com.evil.example/watch?v={self.VIDEO_ID}",
            f"https://notyoutube.com/watch?v={self.VIDEO_ID}",
            f"https://untrusted.youtube.com/watch?v={self.VIDEO_ID}",
            f"https://youtu.be.evil.example/{self.VIDEO_ID}",
            f"https://youtube.com@evil.example/watch?v={self.VIDEO_ID}",
        ]
        fake_ytdlp = MagicMock()
        with tempfile.TemporaryDirectory() as td, patch.dict("sys.modules", {"yt_dlp": fake_ytdlp}), \
                patch("processor._download_direct") as direct, \
                patch("processor.socket.getaddrinfo", side_effect=AssertionError("Invalid provider links must fail before DNS")):
            for url in bad:
                with self.subTest(url=url), self.assertRaises(processor.MediaError):
                    processor.download_video(url, td)
            fake_ytdlp.YoutubeDL.assert_not_called()
            direct.assert_not_called()

    def test_only_canonical_url_reaches_ytdlp_and_no_transport_options_change(self):
        with tempfile.TemporaryDirectory() as td:
            target = Path(td) / "test-only.mp4"
            target.write_bytes(b"test-only fixture; probe mocked below")
            downloader = MagicMock()
            downloader.extract_info.return_value = {"title": "Boundary test", "filepath": str(target)}
            factory = MagicMock()
            factory.return_value.__enter__.return_value = downloader
            fake_module = SimpleNamespace(YoutubeDL=factory)
            with patch.dict("sys.modules", {"yt_dlp": fake_module, "yt_dlp_ejs": SimpleNamespace()}), \
                    patch("processor.youtube_runtime", return_value={"ok": True, "name": "deno", "path": "/test/deno"}), \
                    patch("processor._public_address", side_effect=AssertionError("Proxy transport must own provider DNS")), \
                    patch("processor.probe_media", return_value={"has_audio": True}), \
                    patch("processor._download_direct") as direct:
                result = processor.download_video(f"https://youtu.be/{self.VIDEO_ID}?si=ignored&t=30", td)
            downloader.extract_info.assert_called_once_with(self.CANONICAL, download=True)
            direct.assert_not_called()
            self.assertEqual(result["title"], "Boundary test")
            options = factory.call_args.args[0]
            for disallowed in ("proxy", "source_address", "nocheckcertificate", "cookiefile", "cookiesfrombrowser", "http_headers"):
                self.assertNotIn(disallowed, options)

    def test_other_urls_keep_the_existing_public_ip_preflight(self):
        direct_url = "https://media.example.com/source.mp4"
        self.assertIsNone(processor._canonical_youtube_url(direct_url))
        with tempfile.TemporaryDirectory() as td, \
                patch("processor._public_address", side_effect=processor.MediaError("Pinned-address guard")) as public, \
                patch("processor._download_direct") as direct:
            with self.assertRaisesRegex(processor.MediaError, "Pinned-address guard"):
                processor.download_video(direct_url, td)
            public.assert_called_once_with(direct_url)
            direct.assert_not_called()


class RenderGraphArgumentsTests(unittest.TestCase):
    def test_windows_uses_graph_file_instead_of_long_command_line(self):
        filters = [f"[0:v]trim=start={i}:end={i + 1}[v{i}]" for i in range(1500)]
        self.assertGreater(len(";".join(filters)), 32767)
        self.assertEqual(processor._render_graph_args(filters, windows=True),
                         ["-/filter_complex", "filters.txt"])
        self.assertEqual(processor._render_graph_args(["first", "second"], windows=False),
                         ["-filter_complex", "first;second"])


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg integration needs FFmpeg and ffprobe")
class RealRenderTests(unittest.TestCase):
    def test_real_multicut_render_and_decode(self):
        with tempfile.TemporaryDirectory(prefix="mindcut-media-test-") as td:
            directory = Path(td)
            source = directory / "source.mp4"
            subprocess.run([
                shutil.which("ffmpeg"), "-hide_banner", "-loglevel", "error", "-y",
                "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=30:duration=3",
                "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=3",
                "-c:v", "libx264", "-preset", "ultrafast", "-threads", "2", "-c:a", "aac", "-shortest", str(source),
            ], check=True, timeout=60)
            words = [word(1, 0.2, 0.6, "Think"), word(2, 1.1, 1.5, "before"), word(3, 2.1, 2.6, "reacting.")]
            settings = {"remove_silence": True, "silence_keep": 0.2, "framing": "crop", "captions": True, "normalize_audio": True, "zoom": True}
            plan = processor.build_edit_plan(words, "w000001", "w000003", settings)
            events = []
            result = processor.render_clip(source, plan, directory / "final.mp4", settings, {"hook": "Give Your Attention A Pause"}, preview=False, progress=lambda p, m: events.append(p))
            self.assertTrue(result["qa"]["passed"])
            self.assertEqual(result["qa"]["media"]["width"], 1080)
            self.assertEqual(result["qa"]["media"]["height"], 1920)
            self.assertTrue(Path(result["srt_path"]).is_file())
            self.assertTrue(Path(result["thumbnail_path"]).is_file())
            self.assertEqual(events[-1], 1)
            envelope = processor.extract_waveform(source, bins=20)
            self.assertGreater(len(envelope), 10)
            self.assertTrue(all(0 <= x <= 1 for x in envelope))
            # Also exercise the blurred-background preview path without captions.
            settings.update(framing="blur", captions=False, hook_overlay=False, zoom=False, normalize_audio=False)
            preview = processor.render_clip(source, plan, directory / "preview.mp4", settings, {}, preview=True)
            self.assertTrue(preview["qa"]["passed"])
            self.assertEqual(preview["qa"]["media"]["width"], 360)


if __name__ == "__main__":
    unittest.main()
