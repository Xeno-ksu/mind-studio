"""Small synchronous LLM adapter used only inside worker processes.

Official API references:
https://docs.ollama.com/capabilities/structured-outputs
https://platform.openai.com/docs/api-reference/chat/create
"""

from __future__ import annotations

import json
import re
import time
from typing import Any, Callable, Literal, TypeVar

import httpx
from pydantic import BaseModel, ValidationError
from model_endpoint import validate_model_url, connection_error_hint

T = TypeVar("T", bound=BaseModel)


class LLMError(RuntimeError):
    """An actionable, credential-safe provider or response error."""


class CallBudgetExceeded(LLMError):
    """The shared job-level request allowance was exhausted."""


def _strict_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """OpenAI strict mode requires every object property to be required."""
    result = json.loads(json.dumps(schema))

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            node.pop("default", None)
            if node.get("type") == "object" or "properties" in node:
                node["additionalProperties"] = False
                node["required"] = list(node.get("properties", {}))
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(result)
    return result


def _json_object(text: str) -> dict[str, Any]:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.I)
        text = re.sub(r"\s*```$", "", text)
    result = json.loads(text)
    if not isinstance(result, dict):
        raise ValueError("Expected one JSON object.")
    return result


class LLMClient:
    """One reusable provider client; no agent framework or tool permissions.

    All network attempts count against ``total_budget``, including malformed
    output and compatibility retries. There are never more than three attempts
    for one generate call. ``on_call`` lets the coordinator persist the count.
    """

    def __init__(
        self,
        config: dict[str, Any],
        total_budget: int = 80,
        on_call: Callable[[str, int], None] | None = None,
        require_model: bool = True,
    ) -> None:
        self.config = dict(config)
        self.provider = self.config.get("provider", "ollama")
        if self.provider not in {"ollama", "openai_compatible"}:
            raise LLMError("Choose Ollama or an OpenAI-compatible provider in Settings.")
        default_url = "http://127.0.0.1:11434" if self.provider == "ollama" else "https://api.openai.com/v1"
        try:
            self.base_url = validate_model_url(self.config.get("base_url", default_url))
        except ValueError as exc:
            raise LLMError(str(exc)) from None
        self.model = str(self.config.get("model") or "").strip()
        if require_model and not self.model:
            raise LLMError("Choose a model name in Settings before running AI analysis.")
        self.api_key = str(self.config.get("api_key") or "")
        self.timeout = max(5.0, min(float(self.config.get("timeout", 180)), 600.0))
        self.max_tokens = max(256, min(int(self.config.get("max_tokens", 6000)), 16384))
        self.context_window = max(8192, min(int(self.config.get("context_window", 16384)), 65536))
        self.temperature = max(0.0, min(float(self.config.get("temperature", 0.15)), 1.0))
        self.total_budget = max(0, int(total_budget))
        self.calls_used = 0
        self.on_call = on_call
        self.warnings: list[str] = []
        response_mode = self.config.get("response_mode", "auto")
        if response_mode not in {"auto", "json_schema", "json_object", "prompt_json"}:
            raise LLMError("Choose a supported JSON response mode in Settings.")
        self._compatibility = "json_schema" if response_mode == "auto" else response_mode

    @property
    def call_count(self) -> int:
        return self.calls_used

    @property
    def calls(self) -> int:
        return self.calls_used

    def _redact(self, value: str) -> str:
        if self.api_key:
            value = value.replace(self.api_key, "[redacted]")
        value = re.sub(r"(?i)(bearer\s+)[^\s]+", r"\1[redacted]", value)
        value = re.sub(r"\bsk-[A-Za-z0-9_-]{8,}\b", "[redacted]", value)
        return value

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = "Bearer " + self.api_key
        return headers

    def _endpoint(self, path: str) -> str:
        base = self.base_url
        if self.provider == "ollama" and base.endswith("/api") and path.startswith("/api/"):
            base = base[:-4]
        return base + path

    def _consume(self, role: str, attempt: int) -> None:
        if self.calls_used >= self.total_budget:
            raise CallBudgetExceeded(
                f"AI request budget ({self.total_budget}) reached. Completed media is preserved. "
                "Resume the stage with a larger configured budget or use a shorter source."
            )
        self.calls_used += 1
        if self.on_call:
            self.on_call(role, attempt)

    def _request_body(self, system: str, payload: dict[str, Any], response_model: type[T]) -> tuple[str, dict[str, Any]]:
        schema = _strict_schema(response_model.model_json_schema())
        instructions = system + "\n\nRequired output JSON Schema:\n" + json.dumps(schema, ensure_ascii=False)
        messages = [
            {"role": "system", "content": instructions},
            {"role": "user", "content": json.dumps(payload, ensure_ascii=False, allow_nan=False)},
        ]
        if self.provider == "ollama":
            return self._endpoint("/api/chat"), {
                "model": self.model,
                "messages": messages,
                "stream": False,
                "format": schema,
                "options": {"temperature": self.temperature, "num_predict": self.max_tokens, "num_ctx": self.context_window},
                "keep_alive": "5m",
            }
        body: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
        }
        if self._compatibility == "json_schema":
            body["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": response_model.__name__, "strict": True, "schema": schema},
            }
        elif self._compatibility == "json_object":
            body["response_format"] = {"type": "json_object"}
        return self._endpoint("/chat/completions"), body

    def _compatibility_retry(self, response: httpx.Response) -> bool:
        if self.provider != "openai_compatible" or response.status_code not in {400, 422}:
            return False
        # Never surface provider error bodies: they can contain echoed inputs.
        body = response.text[:8000].lower()
        if not any(token in body for token in ("response_format", "json_schema", "json_object", "structured output")):
            return False
        if self._compatibility == "json_schema":
            self._compatibility = "json_object"
        elif self._compatibility == "json_object":
            self._compatibility = "prompt_json"
        else:
            return False
        warning = "Provider requires a simpler JSON response mode; every response is still schema-validated locally."
        if warning not in self.warnings:
            self.warnings.append(warning)
        return True

    def generate(self, system: str, payload: dict[str, Any], response_model: type[T], role: str) -> T:
        if not self.model:
            raise LLMError("Choose a model name in Settings before running AI analysis.")
        if not isinstance(payload, dict):
            raise TypeError("LLM payload must be a dictionary.")
        last_reason = "No valid structured response."
        retry_hint = ""
        for attempt in range(1, 4):
            self._consume(role, attempt)
            endpoint, body = self._request_body(system + retry_hint, payload, response_model)
            try:
                with httpx.Client(timeout=httpx.Timeout(self.timeout, connect=min(15, self.timeout)), follow_redirects=False, trust_env=False) as client:
                    response = client.post(endpoint, headers=self._headers(), json=body)
                if self._compatibility_retry(response):
                    last_reason = "Provider rejected a structured response mode."
                    continue
                if response.status_code >= 400:
                    status = response.status_code
                    if status in {401, 403}:
                        raise LLMError("Provider denied access. Check the backend API key and model permissions in Settings.")
                    if status == 404:
                        raise LLMError("Model or API endpoint was not found. Check the model name and base URL; OpenAI-compatible URLs normally end in /v1.")
                    last_reason = f"Provider returned HTTP {status}."
                    if status not in {408, 409, 425, 429, 500, 502, 503, 504}:
                        raise LLMError(last_reason + " Check this provider's chat-completions compatibility.")
                    if attempt < 3:
                        time.sleep(min(2.0, 0.4 * attempt))
                    continue
                response.raise_for_status()
                data = response.json()
                if self.provider == "ollama":
                    content = data.get("message", {}).get("content")
                    if data.get("done_reason") == "length":
                        raise ValueError("Model output reached its token limit.")
                else:
                    choice = data["choices"][0]
                    if choice.get("finish_reason") == "length":
                        raise ValueError("Model output reached its token limit.")
                    message = choice.get("message", {})
                    if message.get("refusal"):
                        raise LLMError("The model declined this editorial request. Review the source or choose another configured model.")
                    content = message.get("content")
                if not isinstance(content, str):
                    raise ValueError("Provider did not return text content.")
                return response_model.model_validate(_json_object(content))
            except LLMError:
                raise
            except (httpx.ConnectError, httpx.ConnectTimeout):
                last_reason = f"Cannot connect to the model server. Start your model service and check the configured API URL. {connection_error_hint()}"
            except httpx.TimeoutException:
                last_reason = f"The model request exceeded its {self.timeout:g}-second timeout. Try a smaller model or increase the timeout."
            except httpx.HTTPError:
                last_reason = "A provider network error interrupted the model request."
            except ValidationError as exc:
                fields = ", ".join(".".join(map(str, item["loc"])) for item in exc.errors(include_input=False)[:5])
                last_reason = "Model response failed schema validation" + (f" ({fields})." if fields else ".")
                retry_hint = "\nYour previous response did not match the schema. Re-read all constraints and return a complete valid JSON object."
            except (ValueError, KeyError, IndexError, TypeError):
                last_reason = "Model returned incomplete or malformed JSON. Try a model with stronger structured-output support or a larger output-token allowance."
                retry_hint = "\nReturn a complete valid JSON object, with no prose and no missing fields."
            if attempt < 3:
                time.sleep(min(1.0, 0.2 * attempt))
        raise LLMError(self._redact(f"{role.capitalize()} failed after 3 attempts. {last_reason}"))

    def list_models(self) -> dict[str, Any]:
        """Expose model IDs only, without provider metadata or echoed errors."""
        base = {"models": [], "selected_model": self.model, "selected_available": None}
        try:
            endpoint = self._endpoint("/api/tags") if self.provider == "ollama" else self._endpoint("/models")
            with httpx.Client(timeout=min(12, self.timeout), follow_redirects=False, trust_env=False) as client:
                response = client.get(endpoint, headers=self._headers())
            if response.status_code in {401, 403}:
                return {**base, "ok": False, "message": "Provider denied access. Check the API key and model permissions."}
            if response.status_code == 404 and self.provider == "openai_compatible":
                return {**base, "ok": False, "message": "This URL does not expose a model list. Check the /v1 base URL; some compatible providers only expose chat completions."}
            response.raise_for_status()
            data = response.json()
            if not isinstance(data, dict):
                raise ValueError("Invalid model list.")
            if self.provider == "ollama":
                entries = data.get("models", [])
                if not isinstance(entries, list):
                    raise ValueError("Invalid model list.")
                names = {value for item in entries[:2000] if isinstance(item, dict)
                         for value in (item.get("name"), item.get("model"))
                         if isinstance(value, str) and 0 < len(value) <= 150}
                present = self.model in names or (":" not in self.model and self.model + ":latest" in names)
            else:
                entries = data.get("data", [])
                if not isinstance(entries, list):
                    raise ValueError("Invalid model list.")
                # FreeLLMAPI lists unavailable catalog models too. Compatible
                # APIs without this optional status field still work normally.
                names = {item["id"] for item in entries[:2000]
                         if isinstance(item, dict) and isinstance(item.get("id"), str)
                         and 0 < len(item["id"]) <= 150
                         and item.get("execution_status", "ready") == "ready"}
                present = self.model in names
            return {**base, "ok": True, "models": sorted(names),
                    "selected_available": present if self.model else None,
                    "message": f"Loaded {len(names)} model IDs from the saved provider. Test saved generation to verify an actual JSON response."}
        except (httpx.HTTPError, ValueError, TypeError, KeyError):
            return {**base, "ok": False, "message": f"Cannot load the model list. Check the API base URL, service, network and key. {connection_error_hint()}"}

    def health(self) -> dict[str, Any]:
        listed = self.list_models()
        base = {"model": self.model, "provider": self.provider}
        if not listed["ok"]:
            return {**base, "ok": False, "message": listed["message"]}
        if listed["selected_available"] is False:
            message = (
                "Ollama is reachable, but the selected model is not installed. Pull it first."
                if self.provider == "ollama" else
                "Provider is reachable, but the selected model is absent or not ready in its catalog. Load models, or use Test saved generation to check a routing alias."
            )
            return {**base, "ok": False, "message": message}
        return {**base, "ok": True, "message": "Provider is reachable and the selected model is listed. Use Test saved generation to verify an actual JSON response."}

    def probe(self) -> dict[str, Any]:
        """Explicit synthetic completion; does not include project content."""
        class ProbeReply(BaseModel):
            status: Literal["ready"]

        base = {"model": self.model, "provider": self.provider}
        try:
            self.generate(
                'This is a connection test. Return only a JSON object with status equal to "ready".',
                {"task": "MindCut Studio connection test; no project content is included."},
                ProbeReply,
                "connection test",
            )
            return {**base, "ok": True, "message": "Generation verified: the model returned valid JSON matching the required schema.",
                    "calls_used": self.calls_used, "warnings": list(self.warnings)}
        except LLMError as exc:
            return {**base, "ok": False, "message": self._redact(str(exc)),
                    "calls_used": self.calls_used, "warnings": list(self.warnings)}
