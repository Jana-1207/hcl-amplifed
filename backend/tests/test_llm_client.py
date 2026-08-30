"""Provider-integration tests for the Groq/Gemini client.

These exercise the real request-building and response-parsing code against a
mock OpenAI-compatible endpoint, which is the only way to validate the
integration without burning a live API key. They cover the cases that actually
bite in production: a provider that rejects strict JSON schema, fenced JSON,
rate limiting, truncation, timeouts and a mistyped model id.
"""

from __future__ import annotations

import json

import httpx
import pytest
from pydantic import BaseModel


class Extracted(BaseModel):
    name: str
    score: int


@pytest.fixture
def build_client(monkeypatch):
    """Return a factory producing an enabled LLMClient wired to a mock endpoint."""
    from app.ai import llm as llm_module
    from app.config import get_settings

    def factory(handler, **env):
        for key, value in {
            "GROQ_API_KEY": "test-key",
            "LLM_MODEL": "llama-3.3-70b-versatile",
            "LLM_MAX_RETRIES": "2",
            **env,
        }.items():
            monkeypatch.setenv(key, value)
        get_settings.cache_clear()

        client = llm_module.LLMClient()
        assert client.available, "client should be enabled with a key set"
        client._client = httpx.Client(
            base_url=client.base_url,
            transport=httpx.MockTransport(handler),
            headers={"Authorization": "Bearer test-key"},
        )
        return client

    yield factory
    get_settings.cache_clear()


def completion(content: str, finish_reason: str = "stop") -> httpx.Response:
    return httpx.Response(
        200,
        json={"choices": [{"message": {"content": content}, "finish_reason": finish_reason}]},
    )


# ---------------------------------------------------------------------------
# Configuration resolution
# ---------------------------------------------------------------------------


def test_provider_autodetects_from_whichever_key_is_set(monkeypatch):
    from app.config import PROVIDERS, get_settings

    # Blank rather than delete: an empty environment variable still overrides a
    # developer's real .env, which keeps this test hermetic on any machine.
    for key in ("LLM_API_KEY", "GROQ_API_KEY"):
        monkeypatch.setenv(key, "")
    monkeypatch.setenv("GEMINI_API_KEY", "gemini-abc")
    monkeypatch.setenv("LLM_MODEL", "")
    get_settings.cache_clear()

    settings = get_settings()
    assert settings.resolved_provider == "gemini"
    assert settings.resolved_api_key == "gemini-abc"
    assert settings.resolved_base_url == PROVIDERS["gemini"]["base_url"]
    assert settings.resolved_model == PROVIDERS["gemini"]["default_model"]
    assert settings.llm_enabled is True
    assert settings.llm_config_error is None
    get_settings.cache_clear()


def test_no_key_means_deterministic_with_a_useful_reason(monkeypatch):
    from app.config import get_settings

    for key in ("LLM_API_KEY", "GROQ_API_KEY", "GEMINI_API_KEY"):
        monkeypatch.setenv(key, "")
    get_settings.cache_clear()

    settings = get_settings()
    assert settings.llm_enabled is False
    assert "No API key set" in settings.llm_config_error
    get_settings.cache_clear()


# ---------------------------------------------------------------------------
# Structured output
# ---------------------------------------------------------------------------


def test_strict_schema_path_succeeds(build_client):
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["body"] = json.loads(request.content)
        seen["auth"] = request.headers["Authorization"]
        return completion('{"name": "Priya", "score": 70}')

    client = build_client(handler)
    parsed, info = client.parse_json(
        schema_model=Extracted, system="extract", user="Priya, 70", cache_scope="t"
    )

    assert parsed == Extracted(name="Priya", score=70)
    assert info.used_llm is True
    assert seen["auth"] == "Bearer test-key"
    fmt = seen["body"]["response_format"]
    assert fmt["type"] == "json_schema"
    # Strict mode requires every field required and no extra properties.
    assert fmt["json_schema"]["schema"]["additionalProperties"] is False
    assert sorted(fmt["json_schema"]["schema"]["required"]) == ["name", "score"]


def test_falls_back_when_provider_rejects_json_schema(build_client):
    """Groq and Gemini differ in JSON-Schema coverage; a 400 must not lose the call."""
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        calls.append(body.get("response_format", {}).get("type", "none"))
        if body.get("response_format", {}).get("type") == "json_schema":
            return httpx.Response(400, json={"error": {"message": "unsupported schema"}})
        return completion('{"name": "Sam", "score": 40}')

    client = build_client(handler)
    parsed, info = client.parse_json(
        schema_model=Extracted, system="extract", user="Sam", cache_scope="t"
    )

    assert parsed == Extracted(name="Sam", score=40)
    assert info.used_llm is True
    # A 400 is first blamed on the reasoning dial (cheaper to lose) and only
    # then on the schema, so json_schema is attempted twice before degrading.
    assert calls == ["json_schema", "json_schema", "json_object"]
    # The working strategy is remembered, so the next call skips the rejection.
    calls.clear()
    client.clear_cache()
    client.parse_json(schema_model=Extracted, system="extract", user="Sam2", cache_scope="t")
    assert calls == ["json_object"]


def test_fenced_and_prefixed_json_is_recovered(build_client):
    def handler(_request: httpx.Request) -> httpx.Response:
        return completion('Here you go:\n```json\n{"name": "Ada", "score": 91}\n```')

    client = build_client(handler)
    parsed, _ = client.parse_json(
        schema_model=Extracted, system="extract", user="Ada", cache_scope="t"
    )
    assert parsed == Extracted(name="Ada", score=91)


def test_truncated_output_does_not_produce_garbage(build_client):
    def handler(_request: httpx.Request) -> httpx.Response:
        return completion('{"name": "Ada", "sco', finish_reason="length")

    client = build_client(handler)
    parsed, info = client.parse_json(
        schema_model=Extracted, system="extract", user="Ada", cache_scope="t"
    )
    assert parsed is None
    assert info.used_llm is False
    assert info.error == "max_tokens_reached"


def test_schema_violation_falls_back_rather_than_returning_bad_data(build_client):
    def handler(_request: httpx.Request) -> httpx.Response:
        return completion('{"name": "Ada"}')  # missing `score`

    client = build_client(handler)
    parsed, info = client.parse_json(
        schema_model=Extracted, system="extract", user="Ada", cache_scope="t"
    )
    assert parsed is None
    assert info.used_llm is False
    assert info.error == "validation_error"


def test_results_are_cached_within_the_ttl(build_client):
    calls = []

    def handler(_request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return completion('{"name": "Ada", "score": 91}')

    client = build_client(handler)
    for _ in range(3):
        parsed, info = client.parse_json(
            schema_model=Extracted, system="extract", user="same", cache_scope="t"
        )
        assert parsed is not None
    assert len(calls) == 1, "identical prompts must not be re-sent"
    assert info.cached is True


# ---------------------------------------------------------------------------
# Resilience
# ---------------------------------------------------------------------------


def test_rate_limit_is_retried(build_client):
    calls = []

    def handler(_request: httpx.Request) -> httpx.Response:
        calls.append(1)
        if len(calls) == 1:
            return httpx.Response(429, headers={"retry-after": "0"}, json={"error": "slow down"})
        return completion('{"name": "Ada", "score": 91}')

    client = build_client(handler)
    parsed, _ = client.parse_json(
        schema_model=Extracted, system="extract", user="Ada", cache_scope="t"
    )
    assert parsed == Extracted(name="Ada", score=91)
    assert len(calls) == 2


def test_timeout_falls_back_instead_of_hanging(build_client):
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("too slow", request=request)

    client = build_client(handler, LLM_MAX_RETRIES="0")
    parsed, info = client.parse_json(
        schema_model=Extracted, system="extract", user="Ada", cache_scope="t"
    )
    assert parsed is None
    assert info.used_llm is False
    assert info.error == "ReadTimeout"


def test_bad_model_id_surfaces_instead_of_failing_silently(build_client):
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(404, json={"error": {"message": "model not found"}})

    client = build_client(handler, LLM_MODEL="llama-does-not-exist")
    ok, error = client.verify()
    assert ok is False
    assert "404" in (error or "")
    # The status the UI reads must reflect the failure, not just the config.
    status = client.status()
    assert status["enabled"] is True
    assert status["verified"] is False
    assert status["provider"] == "groq"


def test_verify_succeeds_against_a_working_endpoint(build_client):
    client = build_client(lambda _r: completion("ok"))
    ok, error = client.verify()
    assert ok is True
    assert error is None
    assert client.status()["verified"] is True


def test_both_providers_get_the_reasoning_dial(build_client):
    """Measured on live Groq: reasoning_effort=low cut latency 2.3x."""
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen.update(json.loads(request.content))
        return completion("hello")

    for key_name, key_val, model in (
        ("GROQ_API_KEY", "gsk-test", "llama-3.3-70b-versatile"),
        ("GEMINI_API_KEY", "gem-test", "gemini-3.5-flash-lite"),
    ):
        seen.clear()
        client = build_client(
            handler, **{key_name: key_val}, LLM_MODEL=model
        )
        client.complete_text(
            system="s", messages=[{"role": "user", "content": "hi"}], cache_scope=key_name
        )
        assert seen.get("reasoning_effort") == "low", key_name


def test_reasoning_dial_is_dropped_when_a_model_rejects_it(build_client):
    """Some models 400 on the reasoning dial."""
    bodies = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        bodies.append(body)
        if "reasoning_effort" in body:
            return httpx.Response(400, json={"error": {"message": "invalid argument"}})
        return completion("hello")

    client = build_client(handler)
    text, _ = client.complete_text(
        system="s", messages=[{"role": "user", "content": "hi"}], cache_scope="a"
    )
    assert text == "hello"
    assert "reasoning_effort" in bodies[0] and "reasoning_effort" not in bodies[1]
    # Retired for the rest of the process rather than re-failing every call.
    assert client._send_reasoning is False


def test_max_tokens_includes_headroom_for_reasoning_tokens(build_client):
    """A literal budget returns an empty response on thinking models."""
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen.update(json.loads(request.content))
        return completion("ok")

    client = build_client(handler)
    client.complete_text(
        system="s", messages=[{"role": "user", "content": "hi"}], cache_scope="a", max_tokens=16
    )
    headroom = client.settings.llm_thinking_headroom_tokens
    assert headroom > 0
    assert seen["max_tokens"] == 16 + headroom


def test_truncated_response_is_retried_with_a_bigger_budget(build_client):
    """Reasoning ate the budget - grow it once before falling back."""
    budgets = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        budgets.append(body["max_tokens"])
        if len(budgets) == 1:
            return completion('{"name": "Ada", "sco', finish_reason="length")
        return completion('{"name": "Ada", "score": 91}')

    client = build_client(handler)
    parsed, info = client.parse_json(
        schema_model=Extracted, system="extract", user="Ada", cache_scope="t"
    )
    assert parsed == Extracted(name="Ada", score=91)
    assert info.used_llm is True
    assert budgets[1] == budgets[0] * 2


# ---------------------------------------------------------------------------
# Job-description vocabulary handling
# ---------------------------------------------------------------------------


def test_unmatched_terms_exclude_things_the_catalog_covers():
    """A model calling "AWS" unmatched must not reach the UI as uncovered."""
    from app.ai.jd_parser import JobSkill, _genuinely_uncovered
    from app.database import SessionLocal
    from app.engine.skill_graph import get_skill_graph

    db = SessionLocal()
    try:
        graph = get_skill_graph(db)
    finally:
        db.close()

    matched = [
        JobSkill(name="Cloud Deployment", importance=0.9, evidence=""),
        JobSkill(name="Fine-tuning & PEFT", importance=0.5, evidence=""),
        JobSkill(name="Retrieval-Augmented Generation", importance=0.9, evidence=""),
    ]
    result = _genuinely_uncovered(
        graph, matched, ["AWS", "LoRA", "reranking", "Kubernetes", "Terraform", ""]
    )
    # AWS is a Cloud Deployment alias, LoRA a Fine-tuning alias, reranking a RAG topic.
    assert result == ["Kubernetes", "Terraform"]


# ---------------------------------------------------------------------------
# Circuit breaker - a rate-limited provider must not slow every later request
# ---------------------------------------------------------------------------


def test_repeated_failures_short_circuit_to_the_deterministic_path(build_client):
    calls = []

    def handler(_request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return httpx.Response(500, json={"error": {"message": "upstream down"}})

    client = build_client(handler, LLM_MAX_RETRIES="0", LLM_BREAKER_THRESHOLD="2")

    for index in range(2):
        parsed, info = client.parse_json(
            schema_model=Extracted, system="s", user=f"u{index}", cache_scope="t"
        )
        assert parsed is None
        assert info.error == "http_500"

    before = len(calls)
    parsed, info = client.parse_json(
        schema_model=Extracted, system="s", user="u3", cache_scope="t"
    )
    assert parsed is None
    assert info.error == "circuit_open"
    assert len(calls) == before, "breaker must stop calls reaching the provider"
    assert client.status()["paused"] is True


def test_breaker_closes_after_the_cooldown(build_client):
    state = {"fail": True}

    def handler(_request: httpx.Request) -> httpx.Response:
        if state["fail"]:
            return httpx.Response(503, json={"error": "down"})
        return completion('{"name": "Ada", "score": 91}')

    client = build_client(
        handler, LLM_MAX_RETRIES="0", LLM_BREAKER_THRESHOLD="1", LLM_BREAKER_COOLDOWN_SECONDS="0"
    )
    client.parse_json(schema_model=Extracted, system="s", user="u1", cache_scope="t")

    state["fail"] = False
    parsed, info = client.parse_json(
        schema_model=Extracted, system="s", user="u2", cache_scope="t"
    )
    assert parsed == Extracted(name="Ada", score=91)
    assert client.status()["paused"] is False


def test_exhausted_quota_is_not_retried(build_client):
    """A daily quota will not clear in seconds - fail fast instead."""
    calls = []

    def handler(_request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return httpx.Response(
            429, json={"error": {"message": "You exceeded your current quota"}}
        )

    client = build_client(handler, LLM_MAX_RETRIES="3")
    parsed, info = client.parse_json(
        schema_model=Extracted, system="s", user="u", cache_scope="t"
    )
    assert parsed is None
    assert info.error == "http_429"
    assert len(calls) == 1, "quota errors must not consume the retry budget"


def test_a_success_resets_the_failure_count(build_client):
    state = {"fail": True}

    def handler(_request: httpx.Request) -> httpx.Response:
        if state["fail"]:
            return httpx.Response(503, json={"error": "down"})
        return completion('{"name": "Ada", "score": 91}')

    client = build_client(handler, LLM_MAX_RETRIES="0", LLM_BREAKER_THRESHOLD="3")
    client.parse_json(schema_model=Extracted, system="s", user="u1", cache_scope="t")
    assert client._failures == 1

    state["fail"] = False
    client.parse_json(schema_model=Extracted, system="s", user="u2", cache_scope="t")
    assert client._failures == 0
