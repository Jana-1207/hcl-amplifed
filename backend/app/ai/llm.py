"""LLM client for Groq (primary) and Google Gemini (fallback).

Both providers expose an OpenAI-compatible ``/chat/completions`` endpoint, so
one small HTTP client covers both and switching is a single environment
variable. That also avoids pulling in a vendor SDK whose surface changes
independently of this project.

Design rules for this layer:

1. **The app must work without an API key.** Every call site has a
   deterministic fallback; this module returns ``None`` rather than raising so
   callers can take that path.
2. **Structured output only.** Extraction calls declare a JSON schema and the
   result is validated with Pydantic before anything downstream sees it.
   Providers differ in how much JSON-Schema they accept, so the request is
   retried down a ladder of increasingly permissive strategies and the one that
   works is remembered for the rest of the process.
3. **Cache aggressively.** Identical prompts inside the TTL window are served
   from memory - onboarding and explanation prompts repeat constantly during a
   demo.
4. **Bounded latency.** A real per-request timeout plus bounded retries keep a
   slow or rate-limited provider from stalling the API; on exhaustion we fall
   back rather than making the user wait.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import threading
import time
from dataclasses import dataclass
from typing import Any, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from ..config import get_settings

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)

# Structured-output strategies, most precise first. Groq and Gemini both
# advertise json_schema support, but coverage of the spec varies by model, so
# we degrade rather than give up.
STRATEGY_SCHEMA = "json_schema"
STRATEGY_JSON_OBJECT = "json_object"
STRATEGY_PROMPT = "prompt_only"
STRATEGIES = (STRATEGY_SCHEMA, STRATEGY_JSON_OBJECT, STRATEGY_PROMPT)

RETRY_STATUSES = {408, 409, 425, 429, 500, 502, 503, 504}
# Status codes that mean "this request shape is wrong" - retrying it unchanged
# is pointless, but a simpler strategy may work.
STRATEGY_FALLBACK_STATUSES = {400, 404, 415, 422}

_JSON_FENCE = re.compile(r"```(?:json)?\s*(.+?)\s*```", re.DOTALL)


@dataclass
class LLMCallInfo:
    """Telemetry for one call, surfaced in API responses as `ai_source`."""

    used_llm: bool
    model: str | None = None
    latency_ms: int | None = None
    cached: bool = False
    error: str | None = None


class _TTLCache:
    def __init__(self, ttl_seconds: int, max_entries: int = 512) -> None:
        self.ttl = ttl_seconds
        self.max_entries = max_entries
        self._data: dict[str, tuple[float, Any]] = {}
        self._lock = threading.Lock()

    def get(self, key: str) -> Any | None:
        with self._lock:
            entry = self._data.get(key)
            if entry is None:
                return None
            expires_at, value = entry
            if time.time() > expires_at:
                self._data.pop(key, None)
                return None
            return value

    def set(self, key: str, value: Any) -> None:
        with self._lock:
            if len(self._data) >= self.max_entries:
                # Cheap eviction: drop the oldest quarter.
                for stale in sorted(self._data, key=lambda k: self._data[k][0])[
                    : self.max_entries // 4
                ]:
                    self._data.pop(stale, None)
            self._data[key] = (time.time() + self.ttl, value)

    def clear(self) -> None:
        with self._lock:
            self._data.clear()


def strict_json_schema(model: type[BaseModel]) -> dict:
    """Convert a Pydantic model into a strict JSON schema.

    Structured outputs require every property to be listed in `required` and
    `additionalProperties` to be false at every level.
    """
    schema = model.model_json_schema()

    def tighten(node: Any) -> None:
        if isinstance(node, dict):
            if node.get("type") == "object" and "properties" in node:
                node["additionalProperties"] = False
                node["required"] = list(node["properties"].keys())
            node.pop("default", None)
            for value in node.values():
                tighten(value)
        elif isinstance(node, list):
            for item in node:
                tighten(item)

    tighten(schema)
    return schema


def extract_json(text: str) -> Any:
    """Pull a JSON object out of a model response.

    Handles bare JSON, fenced code blocks, and leading prose - all of which
    show up when a provider ignores the response-format hint.
    """
    candidate = text.strip()
    if not candidate:
        raise json.JSONDecodeError("empty response", "", 0)
    try:
        return json.loads(candidate)
    except json.JSONDecodeError:
        pass

    fenced = _JSON_FENCE.search(candidate)
    if fenced:
        return json.loads(fenced.group(1))

    # Last resort: the outermost {...} span.
    start, end = candidate.find("{"), candidate.rfind("}")
    if start != -1 and end > start:
        return json.loads(candidate[start : end + 1])
    raise json.JSONDecodeError("no JSON object found", candidate, 0)


class LLMClient:
    """Thin, defensive OpenAI-compatible client for Groq or Gemini."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self.provider = self.settings.resolved_provider
        self.provider_label = self.settings.provider_label
        self.model = self.settings.resolved_model
        self.base_url = self.settings.resolved_base_url
        self._api_key = self.settings.resolved_api_key
        self._cache = _TTLCache(self.settings.llm_cache_ttl_seconds)
        self._init_error = self.settings.llm_config_error
        self._client: httpx.Client | None = None
        self._lock = threading.Lock()
        # Remembered per process once a structured-output strategy succeeds.
        self._strategy: str | None = None
        # Some models reject an explicit reasoning dial; drop it permanently
        # the first time one does, rather than failing every later call.
        self._send_reasoning = self.settings.llm_reasoning_effort.lower() != "off"
        # Set by verify(); None means "not probed yet".
        self._verified: bool | None = None
        self._verify_error: str | None = None
        # Circuit breaker state.
        self._failures = 0
        self._open_until = 0.0

        if self.settings.llm_enabled:
            self._client = httpx.Client(
                base_url=self.base_url,
                timeout=httpx.Timeout(self.settings.llm_timeout_seconds),
                headers={
                    "Authorization": f"Bearer {self._api_key}",
                    "Content-Type": "application/json",
                },
            )
            logger.info(
                "LLM enabled: %s (model=%s)", self.provider_label, self.model
            )
        else:
            logger.info("LLM disabled (%s) - running deterministically", self._init_error)

    # -- state -------------------------------------------------------------

    @property
    def available(self) -> bool:
        return self._client is not None

    def status(self) -> dict:
        return {
            "enabled": self.available,
            "provider": self.provider or None,
            "provider_label": self.provider_label if self.available else None,
            "model": self.model if self.available else None,
            "mode": "llm" if self.available else "deterministic",
            "verified": self._verified,
            "paused": self._breaker_open(),
            "error": self._verify_error or self._init_error,
        }

    def verify(self) -> tuple[bool, str | None]:
        """Do one real round-trip so we know the key and model actually work.

        A configured key is not the same as a working one - a typo in the model
        id would otherwise let the UI claim "AI-assisted" while every call
        silently falls back.
        """
        if not self.available:
            return False, self._init_error
        text, info = self.complete_text(
            system="Reply with the single word: ok",
            messages=[{"role": "user", "content": "ping"}],
            cache_scope="verify",
            max_tokens=16,
        )
        self._verified = text is not None
        self._verify_error = None if self._verified else (info.error or "unknown error")
        return self._verified, self._verify_error

    def list_models(self) -> list[str]:
        """Model ids the configured key can actually use (for the setup check)."""
        if self._client is None:
            return []
        response = self._client.get("/models")
        response.raise_for_status()
        payload = response.json()
        rows = payload.get("data", payload.get("models", []))
        names = []
        for row in rows:
            name = row.get("id") or row.get("name") or ""
            names.append(name.strip())
        return sorted(n for n in names if n)

    # -- internals ---------------------------------------------------------

    @staticmethod
    def _key(*parts: str) -> str:
        digest = hashlib.sha256("||".join(parts).encode("utf-8")).hexdigest()
        return digest[:32]

    # -- circuit breaker ---------------------------------------------------
    # A rate-limited or down provider should cost the next user nothing. Once
    # failures cluster, calls short-circuit to the deterministic path until the
    # cooldown expires, rather than every request paying the full retry budget.

    def _breaker_open(self) -> bool:
        return time.time() < self._open_until

    def _record_failure(self, reason: str) -> None:
        with self._lock:
            self._failures += 1
            if self._failures >= self.settings.llm_breaker_threshold:
                self._open_until = time.time() + self.settings.llm_breaker_cooldown_seconds
                logger.warning(
                    "Pausing LLM calls for %.0fs after %d consecutive failures (%s); "
                    "serving the deterministic path meanwhile",
                    self.settings.llm_breaker_cooldown_seconds,
                    self._failures,
                    reason,
                )

    def _record_success(self) -> None:
        if self._failures or self._open_until:
            with self._lock:
                self._failures = 0
                self._open_until = 0.0

    def _fail(self, reason: str) -> LLMCallInfo:
        """Record a provider failure and build the matching call info."""
        self._record_failure(reason)
        return LLMCallInfo(used_llm=False, error=reason)

    def _token_budget(self, visible_tokens: int) -> int:
        """Convert "tokens of answer I want" into a max_tokens value.

        Reasoning tokens are invisible but are billed against max_tokens, so a
        literal budget silently yields an empty response. Callers state the
        output they need and the headroom is added here.
        """
        return visible_tokens + self.settings.llm_thinking_headroom_tokens

    def _apply_reasoning(self, body: dict, effort: str) -> None:
        """Attach the reasoning dial when the model accepts one.

        On both providers a lower setting is a large latency and cost win on
        these extraction-shaped tasks.
        """
        if not self._send_reasoning:
            return
        configured = self.settings.llm_reasoning_effort.lower()
        level = effort if effort in {"low", "medium", "high"} else configured
        if level in {"low", "medium", "high"}:
            body["reasoning_effort"] = level

    def _post(self, body: dict, deadline: float | None = None) -> httpx.Response:
        """POST /chat/completions with bounded retries on transient failures.

        `deadline` is a wall-clock ceiling covering every attempt. Without it a
        rate-limited provider could stack full-length timeouts and turn one user
        request into a minute of waiting.
        """
        assert self._client is not None
        attempts = max(1, self.settings.llm_max_retries + 1)
        last_error: Exception | None = None

        for attempt in range(attempts):
            if deadline is not None and time.time() > deadline:
                raise httpx.ReadTimeout("LLM budget exhausted", request=None)  # type: ignore[arg-type]
            try:
                response = self._client.post("/chat/completions", json=body)
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                last_error = exc
                if attempt == attempts - 1:
                    raise
                time.sleep(0.6 * (2**attempt))
                continue

            # A blown quota will not clear in a couple of seconds; retrying it
            # only makes the user wait longer for the same failure.
            if response.status_code == 429 and "quota" in response.text.lower():
                logger.warning("%s quota exhausted", self.provider_label)
                return response

            if response.status_code in RETRY_STATUSES and attempt < attempts - 1:
                delay = 0.6 * (2**attempt)
                retry_after = response.headers.get("retry-after")
                if retry_after:
                    try:
                        delay = min(float(retry_after), 10.0)
                    except ValueError:
                        pass
                if deadline is not None and time.time() + delay > deadline:
                    logger.info("Skipping retry - it would exceed the request budget")
                    return response
                logger.info(
                    "LLM %s from %s, retrying in %.1fs",
                    response.status_code,
                    self.provider_label,
                    delay,
                )
                time.sleep(delay)
                continue
            return response

        raise last_error or RuntimeError("LLM request failed")

    @staticmethod
    def _content(payload: dict) -> tuple[str | None, str | None]:
        """Return (text, error) from an OpenAI-shaped response body."""
        choices = payload.get("choices") or []
        if not choices:
            error = payload.get("error", {})
            return None, str(error.get("message", "no choices returned"))[:200]
        choice = choices[0]
        if choice.get("finish_reason") == "length":
            # Truncated output is almost always invalid JSON downstream.
            return None, "max_tokens_reached"
        content = (choice.get("message") or {}).get("content")
        if isinstance(content, list):
            # Some gateways return content parts rather than a plain string.
            content = "".join(
                part.get("text", "") for part in content if isinstance(part, dict)
            )
        if not content or not str(content).strip():
            return None, "empty_response"
        return str(content), None

    def _build_body(
        self,
        *,
        strategy: str,
        system: str,
        user: str,
        schema_model: type[T],
        max_tokens: int,
        effort: str = "low",
    ) -> dict:
        schema = strict_json_schema(schema_model)
        instructions = system
        body: dict[str, Any] = {
            "model": self.model,
            "max_tokens": self._token_budget(max_tokens),
            "temperature": 0,
        }
        self._apply_reasoning(body, effort)

        if strategy == STRATEGY_SCHEMA:
            body["response_format"] = {
                "type": "json_schema",
                "json_schema": {
                    "name": schema_model.__name__,
                    "schema": schema,
                    "strict": True,
                },
            }
        elif strategy == STRATEGY_JSON_OBJECT:
            body["response_format"] = {"type": "json_object"}
            instructions = (
                f"{system}\n\nRespond with a single JSON object matching this schema "
                f"exactly. Output JSON only, no prose:\n{json.dumps(schema)}"
            )
        else:
            instructions = (
                f"{system}\n\nRespond with a single JSON object matching this schema "
                f"exactly. Output raw JSON only - no prose, no markdown fences:\n"
                f"{json.dumps(schema)}"
            )

        body["messages"] = [
            {"role": "system", "content": instructions},
            {"role": "user", "content": user},
        ]
        return body

    # -- public API --------------------------------------------------------

    def parse_json(
        self,
        *,
        schema_model: type[T],
        system: str,
        user: str,
        cache_scope: str,
        max_tokens: int | None = None,
        effort: str = "low",
    ) -> tuple[T | None, LLMCallInfo]:
        """Ask for a JSON object matching `schema_model`.

        Returns (parsed_model_or_None, call_info). A None result always means
        "use the deterministic path" - never an exception for the caller.
        """
        if not self.available:
            return None, LLMCallInfo(used_llm=False, error=self._init_error)

        key = self._key(cache_scope, self.model, system, user, schema_model.__name__)
        cached = self._cache.get(key)
        if cached is not None:
            return cached, LLMCallInfo(used_llm=True, model=self.model, cached=True)

        if self._breaker_open():
            return None, LLMCallInfo(used_llm=False, error="circuit_open")

        budget = max_tokens or self.settings.llm_max_tokens
        # Start from the best strategy known to work for this process.
        start = STRATEGIES.index(self._strategy) if self._strategy else 0
        started = time.time()
        # The ladder must not stack retries indefinitely; one budget covers
        # every attempt so a slow provider still fails fast. Kept close to the
        # single-request timeout - a user waiting on onboarding would rather
        # have the deterministic draft than a second full attempt.
        deadline = started + self.settings.llm_timeout_seconds * 1.5
        last_error = "unknown"
        stretched = False

        for strategy in STRATEGIES[start:]:
            if time.time() > deadline:
                logger.warning("LLM deadline exceeded (%s)", cache_scope)
                return None, self._fail("deadline_exceeded")
            body = self._build_body(
                strategy=strategy,
                system=system,
                user=user,
                schema_model=schema_model,
                max_tokens=budget,
                effort=effort,
            )
            try:
                response = self._post(body, deadline=deadline)
            except Exception as exc:  # network, timeout, transport
                logger.warning("LLM call failed (%s): %s", cache_scope, exc)
                return None, self._fail(type(exc).__name__)

            # A rejected request may be the reasoning dial rather than the
            # schema, so retire that first before degrading output quality.
            if (
                response.status_code in STRATEGY_FALLBACK_STATUSES
                and "reasoning_effort" in body
            ):
                logger.info(
                    "%s rejected reasoning_effort (%s); retrying without it",
                    self.provider_label,
                    response.status_code,
                )
                with self._lock:
                    self._send_reasoning = False
                body.pop("reasoning_effort", None)
                try:
                    response = self._post(body, deadline=deadline)
                except Exception as exc:
                    logger.warning("LLM call failed (%s): %s", cache_scope, exc)
                    return None, self._fail(type(exc).__name__)

            if response.status_code in STRATEGY_FALLBACK_STATUSES:
                last_error = f"http_{response.status_code}"
                logger.info(
                    "%s rejected %s structured output (%s); trying a simpler format",
                    self.provider_label,
                    strategy,
                    response.status_code,
                )
                continue
            if response.status_code >= 400:
                logger.warning(
                    "LLM call failed (%s): HTTP %s %s",
                    cache_scope,
                    response.status_code,
                    response.text[:200],
                )
                return None, self._fail(f"http_{response.status_code}")

            text, error = self._content(response.json())

            # Truncation is recoverable: reasoning consumed the budget, so give
            # it more room once before giving up on this strategy.
            if text is None and error == "max_tokens_reached" and not stretched:
                stretched = True
                body["max_tokens"] = int(body["max_tokens"] * 2)
                logger.info(
                    "Response truncated by reasoning tokens; retrying with max_tokens=%s",
                    body["max_tokens"],
                )
                try:
                    response = self._post(body, deadline=deadline)
                except Exception as exc:
                    logger.warning("LLM call failed (%s): %s", cache_scope, exc)
                    return None, self._fail(type(exc).__name__)
                if response.status_code < 400:
                    text, error = self._content(response.json())

            if text is None:
                last_error = error or "empty_response"
                logger.warning("LLM returned no usable content (%s): %s", cache_scope, last_error)
                continue

            try:
                parsed = schema_model.model_validate(extract_json(text))
            except ValidationError as exc:
                last_error = "validation_error"
                logger.warning(
                    "LLM output failed validation (%s): %s", schema_model.__name__, exc
                )
                continue
            except json.JSONDecodeError:
                last_error = "invalid_json"
                logger.warning("LLM returned invalid JSON (%s)", cache_scope)
                continue

            with self._lock:
                self._strategy = strategy
            self._record_success()
            latency = int((time.time() - started) * 1000)
            self._cache.set(key, parsed)
            return parsed, LLMCallInfo(
                used_llm=True, model=self.model, latency_ms=latency
            )

        return None, LLMCallInfo(used_llm=False, error=last_error)

    def complete_text(
        self,
        *,
        system: str,
        messages: list[dict],
        cache_scope: str,
        max_tokens: int = 1024,
        effort: str = "low",
        use_cache: bool = True,
    ) -> tuple[str | None, LLMCallInfo]:
        """Free-form text generation (assistant replies, prose explanations)."""
        if not self.available:
            return None, LLMCallInfo(used_llm=False, error=self._init_error)

        key = self._key(cache_scope, self.model, system, json.dumps(messages, sort_keys=True))
        if use_cache:
            cached = self._cache.get(key)
            if cached is not None:
                return cached, LLMCallInfo(used_llm=True, model=self.model, cached=True)

        if self._breaker_open():
            return None, LLMCallInfo(used_llm=False, error="circuit_open")

        body: dict[str, Any] = {
            "model": self.model,
            "max_tokens": self._token_budget(max_tokens),
            "temperature": 0.3,
            "messages": [{"role": "system", "content": system}]
            + [
                {"role": m.get("role", "user"), "content": m.get("content", "")}
                for m in messages
            ],
        }
        self._apply_reasoning(body, effort)

        started = time.time()
        deadline = started + self.settings.llm_timeout_seconds
        try:
            response = self._post(body, deadline=deadline)
        except Exception as exc:
            logger.warning("LLM text call failed (%s): %s", cache_scope, exc)
            return None, self._fail(type(exc).__name__)

        if (
            response.status_code in STRATEGY_FALLBACK_STATUSES
            and "reasoning_effort" in body
        ):
            logger.info(
                "%s rejected reasoning_effort (%s); retrying without it",
                self.provider_label,
                response.status_code,
            )
            with self._lock:
                self._send_reasoning = False
            body.pop("reasoning_effort", None)
            try:
                response = self._post(body)
            except Exception as exc:
                logger.warning("LLM text call failed (%s): %s", cache_scope, exc)
                return None, LLMCallInfo(used_llm=False, error=type(exc).__name__)

        if response.status_code >= 400:
            detail = response.text[:200]
            logger.warning(
                "LLM text call failed (%s): HTTP %s %s",
                cache_scope,
                response.status_code,
                detail,
            )
            return None, self._fail(f"http_{response.status_code}: {detail}")

        text, error = self._content(response.json())
        if text is None:
            return None, LLMCallInfo(used_llm=False, error=error)

        self._record_success()
        latency = int((time.time() - started) * 1000)
        text = text.strip()
        if use_cache:
            self._cache.set(key, text)
        return text, LLMCallInfo(used_llm=True, model=self.model, latency_ms=latency)

    def clear_cache(self) -> None:
        self._cache.clear()

    def close(self) -> None:
        if self._client is not None:
            self._client.close()


_client: LLMClient | None = None
_client_lock = threading.Lock()


def get_llm() -> LLMClient:
    global _client
    if _client is None:
        with _client_lock:
            if _client is None:
                _client = LLMClient()
    return _client


def reset_llm() -> None:
    """Drop the cached client (used by the setup check and by tests)."""
    global _client
    with _client_lock:
        if _client is not None:
            _client.close()
        _client = None
