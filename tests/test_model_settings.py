"""Docker model connections, saved credentials, and genuine JSON probe contracts.

HTTP boundaries are mocked; these tests never connect to a real model provider.
"""
from contextlib import contextmanager
import json
import os
import subprocess
import sys
from pathlib import Path
import tempfile
from typing import Literal
import unittest
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient
from pydantic import BaseModel

import config
from llm_client import LLMClient, LLMError
from main import app
from model_endpoint import validate_model_url


REAL_HTTPX_CLIENT = httpx.Client
HEADERS = {"X-MindCut-Client": "studio"}
SAVED_KEY = "freellmapi-unit-test-saved-not-a-real-key"


def provider_config(**changes):
    value = {
        "provider": "openai_compatible",
        "base_url": "https://router.example/v1",
        "model": "auto",
        "api_key": SAVED_KEY,
        "response_mode": "json_object",
        "timeout": 180,
        "max_tokens": 4096,
        "temperature": .2,
    }
    value.update(changes)
    return value


def completion(content='{"status":"ready"}', finish_reason="stop"):
    return httpx.Response(200, json={"choices": [{
        "message": {"role": "assistant", "content": content},
        "finish_reason": finish_reason,
    }]})


@contextmanager
def provider_http(handler):
    """Use real httpx request serialization with a fully isolated transport."""
    requests = []
    options = []

    def receive(request):
        requests.append(request)
        return handler(request)

    def client_factory(**kwargs):
        options.append(kwargs)
        return REAL_HTTPX_CLIENT(transport=httpx.MockTransport(receive), **kwargs)

    with patch("llm_client.httpx.Client", side_effect=client_factory), patch("llm_client.time.sleep"):
        yield requests, options


class ReadyReply(BaseModel):
    status: Literal["ready"]


class ModelEndpointTests(unittest.TestCase):
    def test_loopback_endpoints_are_allowed_and_normalized(self):
        with patch.dict(os.environ, {"MINDCUT_CONTAINER": "0"}):
            for address in ("http://localhost:31415/v1", "http://127.0.0.1:31415/v1", "http://[::1]:31415/v1"):
                with self.subTest(address=address):
                    self.assertEqual(validate_model_url("  " + address + "/  "), address)

    def test_docker_host_is_only_available_in_the_container_mode(self):
        address = "http://host.docker.internal:31415/v1"
        with patch.dict(os.environ, {"MINDCUT_CONTAINER": "0"}):
            with self.assertRaises(ValueError):
                validate_model_url(address)
        with patch.dict(os.environ, {"MINDCUT_CONTAINER": "1"}):
            self.assertEqual(validate_model_url(address), address)
            client = LLMClient(provider_config(base_url=address))
            self.assertEqual(client.base_url, address)

    def test_similar_hostnames_and_remote_http_are_rejected(self):
        with patch.dict(os.environ, {"MINDCUT_CONTAINER": "1"}):
            for host in ("host.docker.internal.evil.example", "evilhost.docker.internal", "localhost.evil.example", "192.168.1.10", "router.example"):
                with self.subTest(host=host):
                    with self.assertRaises(ValueError):
                        validate_model_url(f"http://{host}:31415/v1")
                    with self.assertRaises(LLMError):
                        LLMClient(provider_config(base_url=f"http://{host}:31415/v1", api_key=""))

    def test_remote_https_is_allowed(self):
        self.assertEqual(validate_model_url("https://router.example/v1/"), "https://router.example/v1")

    def test_invalid_addresses_fail_before_network_requests(self):
        invalid = (
            "", "ftp://localhost/v1", "http://user:password@localhost/v1",
            "https://router.example/v1?key=secret", "https://router.example/v1#key",
            "http://localhost:0/v1", "http://localhost:65536/v1",
            "http://localhost:not-a-port/v1", "http://localhost:/v1",
            "http://[::1/v1", "https://router.example /v1",
        )
        with provider_http(lambda request: self.fail("Invalid endpoint reached the network")) as (requests, _):
            for address in invalid:
                with self.subTest(address=address):
                    with self.assertRaises(ValueError):
                        validate_model_url(address)
            self.assertEqual(len(requests), 0)


class ModelSettingsTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="mindcut-model-settings-")
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        data_patch = patch.object(config, "DATA_DIR", self.folder)
        data_patch.start()
        self.addCleanup(data_patch.stop)
        env_patch = patch.dict(os.environ, {
            "LLM_PROVIDER": "openai_compatible", "LLM_BASE_URL": "https://router.example/v1",
            "LLM_MODEL": "auto", "LLM_API_KEY": "", "LLM_RESPONSE_MODE": "auto",
            "MINDCUT_CONTAINER": "0",
        })
        env_patch.start()
        self.addCleanup(env_patch.stop)

    def test_response_mode_is_validated_and_persisted(self):
        for mode in ("auto", "json_schema", "json_object", "prompt_json"):
            with self.subTest(mode=mode):
                public = config.save_runtime({"response_mode": mode})
                self.assertEqual(public["response_mode"], mode)
                self.assertEqual(config.runtime_settings()["response_mode"], mode)
        with self.assertRaises(ValueError):
            config.save_runtime({"response_mode": "unvalidated-free-text"})
        self.assertEqual(config.runtime_settings()["response_mode"], "prompt_json")

    def test_blank_key_preserves_saved_key_without_exposing_it(self):
        public = config.save_runtime({"api_key": SAVED_KEY})
        self.assertTrue(public["api_key_configured"])
        self.assertNotIn("api_key", public)
        config.save_runtime({"api_key": "", "model": " auto:default "})
        self.assertEqual(config.runtime_settings()["api_key"], SAVED_KEY)
        self.assertEqual(config.public_settings()["model"], "auto:default")
        self.assertNotIn(SAVED_KEY, json.dumps(config.public_settings()))

    def test_changing_destination_cannot_silently_reuse_saved_key(self):
        config.save_runtime({"api_key": SAVED_KEY})
        for change in ({"base_url": "https://new-router.example/v1"}, {"provider": "ollama"}):
            with self.subTest(change=change):
                with self.assertRaises(ValueError):
                    config.save_runtime(change)
                current = config.runtime_settings()
                self.assertEqual(current["base_url"], "https://router.example/v1")
                self.assertEqual(current["api_key"], SAVED_KEY)

    def test_normalized_same_destination_preserves_key(self):
        config.save_runtime({"api_key": SAVED_KEY})
        config.save_runtime({"base_url": "  https://router.example/v1/  "})
        saved = config.runtime_settings()
        self.assertEqual(saved["base_url"], "https://router.example/v1")
        self.assertEqual(saved["api_key"], SAVED_KEY)

    def test_destination_change_requires_new_key_or_explicit_removal(self):
        config.save_runtime({"api_key": SAVED_KEY})
        replacement = "freellmapi-new-unit-test-key"
        config.save_runtime({"base_url": "https://second-router.example/v1", "api_key": replacement})
        self.assertEqual(config.runtime_settings()["api_key"], replacement)
        public = config.save_runtime({"base_url": "http://localhost:31415/v1", "clear_api_key": True})
        self.assertFalse(public["api_key_configured"])
        self.assertEqual(config.runtime_settings()["api_key"], "")
        self.assertNotIn("clear_api_key", config.runtime_settings())


    def test_pasted_key_is_trimmed_and_survives_a_new_process(self):
        public = config.save_runtime({"api_key": " \n" + SAVED_KEY + "\r\n "})
        self.assertTrue(public["api_key_configured"])
        self.assertTrue(public["api_key_persisted"])
        self.assertTrue(public["api_key_saved_at"])
        self.assertEqual(config.runtime_settings()["api_key"], SAVED_KEY)
        result = subprocess.check_output([
            sys.executable, "-c",
            "import config,json; print(json.dumps({'configured':config.public_settings()['api_key_configured'],"
            "'persisted':config.public_settings()['api_key_persisted'],"
            "'saved_at':config.public_settings()['api_key_saved_at'],"
            "'correct_key':config.runtime_settings()['api_key']==" + repr(SAVED_KEY) + "}))",
        ], cwd=config.ROOT, env={**os.environ, "MINDCUT_DATA_DIR": str(self.folder)}, text=True)
        self.assertEqual(json.loads(result), {"configured": True, "persisted": True, "saved_at": public["api_key_saved_at"], "correct_key": True})

    def test_connection_save_recovers_key_despite_invalid_legacy_project_settings(self):
        legacy = config.runtime_settings()
        legacy["whisper_compute_type"] = "old-install-compute-value"
        legacy["defaults"]["audience_timezone"] = "Old/InvalidZone"
        config.atomic_json(self.folder / "settings.json", legacy)
        client = TestClient(app)
        self.addCleanup(client.close)
        saved = client.put("/api/settings", headers=HEADERS, json={"api_key": SAVED_KEY, "model": "auto"})
        self.assertEqual(saved.status_code, 200, saved.text)
        self.assertTrue(saved.json()["api_key_persisted"])
        current = config.runtime_settings()
        self.assertEqual(current["api_key"], SAVED_KEY)
        self.assertEqual(current["defaults"], legacy["defaults"])
        self.assertEqual(current["whisper_compute_type"], legacy["whisper_compute_type"])
        # Editing these unrelated values still invokes their normal validation.
        with self.assertRaisesRegex(ValueError, "Unsupported Whisper"):
            config.save_runtime({"whisper_compute_type": "old-install-compute-value"})
        with self.assertRaises(ValueError):
            config.save_runtime({"whisper_compute_type": "int8", "defaults": legacy["defaults"]})
        with provider_http(lambda request: httpx.Response(200, json={"data": [{"id": "auto"}]})) as (requests, _):
            checked = client.post("/api/settings/models", headers=HEADERS)
        self.assertEqual(checked.status_code, 200, checked.text)
        self.assertEqual(requests[0].headers["Authorization"], "Bearer " + SAVED_KEY)

    def test_readback_mismatch_is_an_error_and_never_claims_saved(self):
        config.save_runtime({"api_key": SAVED_KEY})
        client = TestClient(app)
        self.addCleanup(client.close)
        with patch("config.atomic_json", return_value=None):
            result = client.put("/api/settings", headers=HEADERS, json={"api_key": "replacement-not-written"})
        self.assertEqual(result.status_code, 400)
        self.assertIn("not confirmed saved", result.json()["detail"])
        self.assertNotIn("replacement-not-written", result.text)
        self.assertEqual(config.runtime_settings()["api_key"], SAVED_KEY)

    def test_public_receipt_roundtrip_cannot_forge_the_saved_timestamp(self):
        saved = config.save_runtime({"api_key": SAVED_KEY})
        client = TestClient(app)
        self.addCleanup(client.close)
        snapshot = client.get("/api/settings").json()
        snapshot.update(api_key_configured=False, api_key_persisted=False, api_key_saved_at="1900-01-01T00:00:00Z")
        result = client.put("/api/settings", headers=HEADERS, json=snapshot)
        self.assertEqual(result.status_code, 200, result.text)
        self.assertTrue(result.json()["api_key_persisted"])
        self.assertEqual(result.json()["api_key_saved_at"], saved["api_key_saved_at"])
        self.assertNotIn("_api_key_saved_at", result.json())
        unknown = client.put("/api/settings", headers=HEADERS, json={"invented_setting": True})
        self.assertEqual(unknown.status_code, 400)
        self.assertIn("Unknown settings", unknown.text)

    def test_environment_key_is_not_claimed_as_saved_until_a_verified_write(self):
        with patch.dict(os.environ, {"LLM_API_KEY": SAVED_KEY}):
            initial = config.public_settings()
            self.assertTrue(initial["api_key_configured"])
            self.assertFalse(initial["api_key_persisted"])
            self.assertIsNone(initial["api_key_saved_at"])
            saved = config.save_runtime({"api_key": SAVED_KEY})
            self.assertTrue(saved["api_key_persisted"])
            cleared = config.save_runtime({"clear_api_key": True})
            self.assertFalse(cleared["api_key_persisted"])
            self.assertIsNone(cleared["api_key_saved_at"])

    def test_whitespace_only_key_keeps_existing_key_and_invalid_keys_never_replace_it(self):
        config.save_runtime({"api_key": SAVED_KEY})
        config.save_runtime({"api_key": " \r\n "})
        self.assertEqual(config.runtime_settings()["api_key"], SAVED_KEY)
        for value in ("internal\nwhitespace", "internal whitespace", "control\x00key", ["not a string"], "x" * 8193):
            with self.subTest(kind=type(value).__name__):
                with self.assertRaises(ValueError):
                    config.save_runtime({"api_key": value})
                self.assertEqual(config.runtime_settings()["api_key"], SAVED_KEY)

    def test_failed_disk_write_is_visible_and_preserves_the_previous_credential(self):
        config.save_runtime({"api_key": SAVED_KEY})
        with patch("config.atomic_json", side_effect=PermissionError("synthetic file failure")):
            with self.assertRaisesRegex(ValueError, "could not save settings"):
                config.save_runtime({"api_key": "replacement-key-not-written"})
        self.assertEqual(config.runtime_settings()["api_key"], SAVED_KEY)

    def test_api_save_and_new_client_refresh_never_return_the_credential(self):
        client = TestClient(app)
        self.addCleanup(client.close)
        result = client.put("/api/settings", headers=HEADERS, json={"api_key": "  " + SAVED_KEY + "  "})
        self.assertEqual(result.status_code, 200)
        self.assertTrue(result.json()["api_key_configured"])
        self.assertNotIn(SAVED_KEY, result.text)
        self.assertNotIn("api_key", result.json())
        refreshed = TestClient(app)
        self.addCleanup(refreshed.close)
        result = refreshed.get("/api/settings")
        self.assertEqual(result.status_code, 200)
        self.assertTrue(result.json()["api_key_configured"])
        self.assertNotIn(SAVED_KEY, result.text)
        self.assertEqual(config.runtime_settings()["api_key"], SAVED_KEY)

    def test_key_api_rejects_invalid_input_without_echoing_the_key(self):
        client = TestClient(app)
        self.addCleanup(client.close)
        result = client.put("/api/settings", headers=HEADERS, json={"api_key": "synthetic-secret\nbad"})
        self.assertEqual(result.status_code, 400)
        self.assertIn("invalid whitespace", result.json()["detail"])
        self.assertNotIn("synthetic-secret", result.text)


class ModelClientTests(unittest.TestCase):
    def test_selected_response_mode_changes_real_request_format(self):
        for mode, expected in (("auto", "json_schema"), ("json_schema", "json_schema"), ("json_object", "json_object"), ("prompt_json", None)):
            with self.subTest(mode=mode):
                with provider_http(lambda request: completion()) as (requests, options):
                    client = LLMClient(provider_config(response_mode=mode))
                    answer = client.generate("Return a JSON status.", {"task": "synthetic"}, ReadyReply, "test")
                self.assertEqual(answer.status, "ready")
                self.assertEqual(len(requests), 1)
                self.assertEqual(str(requests[0].url), "https://router.example/v1/chat/completions")
                self.assertEqual(requests[0].headers["Authorization"], "Bearer " + SAVED_KEY)
                body = json.loads(requests[0].content)
                self.assertEqual(body["model"], "auto")
                self.assertIs(body["stream"], False)
                self.assertEqual(body.get("response_format", {}).get("type"), expected)
                self.assertIn("Required output JSON Schema", body["messages"][0]["content"])
                self.assertFalse(options[0]["follow_redirects"])
                self.assertFalse(options[0]["trust_env"])

    def test_explicit_format_rejection_uses_at_most_three_modes(self):
        def handler(request):
            body = json.loads(request.content)
            mode = body.get("response_format", {}).get("type")
            if mode == "json_schema":
                return httpx.Response(422, json={"error": "json_schema response_format is unsupported"})
            if mode == "json_object":
                return httpx.Response(400, json={"error": "json_object response_format is unsupported"})
            return completion()

        with provider_http(handler) as (requests, _):
            client = LLMClient(provider_config(response_mode="auto"), total_budget=3)
            answer = client.generate("Return status JSON.", {}, ReadyReply, "test")
        self.assertEqual(answer.status, "ready")
        self.assertEqual([json.loads(r.content).get("response_format", {}).get("type") for r in requests], ["json_schema", "json_object", None])
        self.assertEqual(client.calls_used, 3)
        self.assertEqual(len(client.warnings), 1)

    def test_authentication_and_unrelated_bad_requests_are_not_format_retries(self):
        for status, detail in ((401, "response_format auth denied " + SAVED_KEY), (403, "json_schema forbidden"), (400, "unknown chain auto:missing")):
            with self.subTest(status=status):
                with provider_http(lambda request: httpx.Response(status, json={"error": detail})) as (requests, _):
                    client = LLMClient(provider_config(response_mode="auto"))
                    with self.assertRaises(LLMError) as error:
                        client.generate("Return JSON.", {}, ReadyReply, "test")
                self.assertEqual(len(requests), 1)
                self.assertNotIn(SAVED_KEY, str(error.exception))
                self.assertEqual(client.warnings, [])

    def test_valid_json_that_fails_schema_never_counts_as_success(self):
        with provider_http(lambda request: completion('{"status":"not-ready"}')) as (requests, _):
            result = LLMClient(provider_config(), total_budget=3).probe()
        self.assertFalse(result["ok"])
        self.assertEqual(result["calls_used"], 3)
        self.assertEqual(len(requests), 3)
        self.assertIn("schema", result["message"].lower())

    def test_truncated_generation_cannot_pass_even_if_content_looks_valid(self):
        with provider_http(lambda request: completion(finish_reason="length")) as (requests, _):
            result = LLMClient(provider_config(), total_budget=3).probe()
        self.assertFalse(result["ok"])
        self.assertEqual(len(requests), 3)

    def test_probe_uses_a_real_completion_and_validates_ready(self):
        with provider_http(lambda request: completion()) as (requests, _):
            result = LLMClient(provider_config(), total_budget=3).probe()
        self.assertTrue(result["ok"])
        self.assertEqual(result["calls_used"], 1)
        self.assertEqual(requests[0].method, "POST")
        self.assertEqual(requests[0].url.path, "/v1/chat/completions")
        self.assertNotIn(SAVED_KEY, json.dumps(result))

    def test_model_list_filters_unavailable_and_malformed_rows(self):
        response = {"data": [
            {"id": "auto"}, {"id": "ready-model", "execution_status": "ready", "private": SAVED_KEY},
            {"id": "needs-key", "execution_status": "needsKey"},
            {"id": "exhausted-model", "execution_status": "exhausted"},
            {"id": "ready-model"}, {"id": 123}, {"id": ["broken"]}, {"id": ""},
            {"id": "x" * 151}, "bad-row", None,
        ]}
        with provider_http(lambda request: httpx.Response(200, json=response)) as (requests, _):
            result = LLMClient(provider_config()).list_models()
        self.assertTrue(result["ok"])
        self.assertEqual(result["models"], ["auto", "ready-model"])
        self.assertTrue(result["selected_available"])
        self.assertEqual(result["selected_model"], "auto")
        self.assertEqual(requests[0].method, "GET")
        self.assertEqual(requests[0].url.path, "/v1/models")
        self.assertNotIn(SAVED_KEY, json.dumps(result))
        self.assertNotIn("private", json.dumps(result))

    def test_missing_selected_model_does_not_pass_health(self):
        with provider_http(lambda request: httpx.Response(200, json={"data": [{"id": "other"}]})):
            result = LLMClient(provider_config()).health()
        self.assertFalse(result["ok"])

    def test_invalid_model_list_shape_and_denial_remain_credential_safe(self):
        for response in (httpx.Response(200, json={"data": {"id": "auto"}}), httpx.Response(401, json={"error": SAVED_KEY}), httpx.Response(200, json=["auto"])):
            with self.subTest(status=response.status_code, body=response.text):
                with provider_http(lambda request: response):
                    result = LLMClient(provider_config()).list_models()
                self.assertFalse(result["ok"])
                self.assertEqual(result["models"], [])
                self.assertNotIn(SAVED_KEY, json.dumps(result))

    def test_ollama_list_keeps_model_name_and_latest_alias_compatibility(self):
        with provider_http(lambda request: httpx.Response(200, json={"models": [None, {"name": "tiny:latest"}, {"model": "other:1"}]})) as (requests, _):
            result = LLMClient(provider_config(provider="ollama", base_url="http://localhost:11434/api", model="tiny", api_key="")).list_models()
        self.assertTrue(result["ok"])
        self.assertTrue(result["selected_available"])
        self.assertEqual(requests[0].url.path, "/api/tags")


class SavedModelAPITests(unittest.TestCase):
    def setUp(self):
        # No lifespan: settings routes need neither a database nor background workers.
        self.client = TestClient(app)
        self.addCleanup(self.client.close)
        settings_patch = patch("main.runtime_settings", return_value=provider_config())
        settings_patch.start()
        self.addCleanup(settings_patch.stop)

    def test_model_network_actions_require_the_studio_header(self):
        with provider_http(lambda request: self.fail("Untrusted request reached model provider")) as (requests, _):
            for endpoint in ("/api/settings/models", "/api/settings/test-generation"):
                with self.subTest(endpoint=endpoint):
                    result = self.client.post(endpoint)
                    self.assertEqual(result.status_code, 403)
            self.assertEqual(len(requests), 0)

    def test_model_network_actions_reject_unrelated_origin(self):
        with provider_http(lambda request: self.fail("Cross-origin request reached provider")) as (requests, _):
            result = self.client.post("/api/settings/test-generation", headers={**HEADERS, "Origin": "https://unrelated.example"})
            self.assertEqual(result.status_code, 403)
            self.assertEqual(len(requests), 0)

    def test_model_discovery_uses_saved_credentials_and_destination(self):
        with provider_http(lambda request: httpx.Response(200, json={"data": [{"id": "auto"}]})) as (requests, _):
            result = self.client.post("/api/settings/models", headers=HEADERS, json={"base_url": "https://attacker.example/v1", "api_key": "request-key"})
        self.assertEqual(result.status_code, 200)
        self.assertTrue(result.json()["ok"])
        self.assertEqual(result.json()["models"], ["auto"])
        self.assertEqual(str(requests[0].url), "https://router.example/v1/models")
        self.assertEqual(requests[0].headers["Authorization"], "Bearer " + SAVED_KEY)
        self.assertNotIn(SAVED_KEY, result.text)

    def test_generation_uses_saved_settings_small_budget_and_synthetic_input(self):
        with provider_http(lambda request: completion()) as (requests, options):
            result = self.client.post("/api/settings/test-generation", headers=HEADERS, json={"api_key": "request-key", "model": "wrong-model", "transcript": "Private uploaded project content must stay absent"})
        self.assertEqual(result.status_code, 200)
        self.assertTrue(result.json()["ok"])
        self.assertEqual(len(requests), 1)
        body = json.loads(requests[0].content)
        self.assertEqual(body["model"], "auto")
        self.assertEqual(body["max_tokens"], 256)
        self.assertLessEqual(options[0]["timeout"].read, 45)
        self.assertEqual(requests[0].headers["Authorization"], "Bearer " + SAVED_KEY)
        self.assertNotIn("Private uploaded", requests[0].content.decode())
        self.assertNotIn(SAVED_KEY, result.text)

    def test_failed_probe_is_bounded_and_does_not_report_connected(self):
        with provider_http(lambda request: completion('{"status":"failed"}')) as (requests, _):
            result = self.client.post("/api/settings/test-generation", headers=HEADERS)
        self.assertEqual(result.status_code, 200)
        self.assertFalse(result.json()["ok"])
        self.assertEqual(result.json()["calls_used"], 3)
        self.assertEqual(len(requests), 3)

    def test_provider_error_body_is_not_echoed_to_the_api(self):
        with provider_http(lambda request: httpx.Response(401, json={"error": "Echoed credential " + SAVED_KEY})):
            result = self.client.post("/api/settings/test-generation", headers=HEADERS)
        self.assertEqual(result.status_code, 200)
        self.assertFalse(result.json()["ok"])
        self.assertNotIn(SAVED_KEY, result.text)
        self.assertNotIn("Echoed credential", result.text)


if __name__ == "__main__":
    unittest.main()
