"""Application configuration.

All settings are sourced from environment variables (optionally via a ``.env``
file at the repository root or inside ``backend/``).  No secret is ever hardcoded.

Provider strategy:
    **Groq** is the primary LLM provider.  If no Groq key is available the
    system falls back to **Google Gemini**.  Both speak the OpenAI
    chat-completions dialect so one client covers both.
"""

from __future__ import annotations

import logging
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = BACKEND_DIR.parent

# ═══════════════════════════════════════════════════════════════════════════
# CHANGE THESE TO SWITCH LLM PROVIDERS / MODELS
# ═══════════════════════════════════════════════════════════════════════════

PRIMARY_LLM = {
    "provider": "groq",                         # provider key (must match PROVIDERS below)
    "model": "qwen/qwen3.8-27b",                # model id to use (e.g. qwen/qwen3.8-27b, openai/gpt-oss-120b)
}

FALLBACK_LLM = {
    "provider": "gemini",                       # provider key (must match PROVIDERS below)
    "model": "gemini-3.5-flash-lite",           # model id to use
}

# ═══════════════════════════════════════════════════════════════════════════

# Both supported providers speak the OpenAI chat-completions dialect, so one
# client covers them; only the base URL, key and model differ.
PROVIDERS: dict[str, dict[str, str]] = {
    "groq": {
        "label": "Groq",
        "base_url": "https://api.groq.com/openai/v1",
        "default_model": PRIMARY_LLM["model"] if PRIMARY_LLM["provider"] == "groq" else FALLBACK_LLM.get("model", "llama-3.3-70b-versatile"),
        "console": "https://console.groq.com/keys",
    },
    "gemini": {
        "label": "Google Gemini",
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
        "default_model": PRIMARY_LLM["model"] if PRIMARY_LLM["provider"] == "gemini" else FALLBACK_LLM.get("model", "gemini-3.5-flash-lite"),
        "console": "https://aistudio.google.com/apikey",
    },
}


class Settings(BaseSettings):
    """Typed application settings."""

    model_config = SettingsConfigDict(
        env_file=(REPO_DIR / ".env", BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "LearnPath API"
    app_version: str = "1.0.0"

    # --- Persistence -------------------------------------------------------
    database_url: str = f"sqlite:///{(BACKEND_DIR / 'learnpath.db').as_posix()}"

    # --- LLM ---------------------------------------------------------------
    # API keys — the .env file carries only these.
    groq_api_key: str = ""
    gemini_api_key: str = ""
    # Generic key for any OpenAI-compatible gateway.
    llm_api_key: str = ""
    # Blank means "use the provider default"; override to pin an exact model.
    llm_model: str = ""
    llm_base_url: str = ""
    # Tuned for an interactive UI: past this point the deterministic answer,
    # served now, beats a marginally better one served later.
    llm_timeout_seconds: float = 20.0
    llm_max_tokens: int = 4000
    llm_max_retries: int = 2
    # Groq and Gemini models may reason before answering, and those hidden
    # tokens are charged against max_tokens. Without headroom a request for a
    # short answer returns nothing at all (finish_reason=length, no content).
    llm_thinking_headroom_tokens: int = 2048
    # After this many consecutive provider failures (quota, outage, timeout)
    # the client stops calling out for a cooldown and serves the deterministic
    # path immediately, instead of making every user wait for the same failure.
    llm_breaker_threshold: int = 2
    llm_breaker_cooldown_seconds: float = 60.0
    # "low" | "medium" | "high" | "off". Low keeps quality on these extraction
    # tasks while cutting latency and token spend several-fold.
    llm_reasoning_effort: str = "low"
    # Cache identical LLM prompts for this many seconds to avoid repeat spend.
    llm_cache_ttl_seconds: int = 900

    # --- Auth --------------------------------------------------------------
    # PBKDF2 rounds. Raise for production hardware; the test suite lowers it so
    # that signing up in a fixture does not dominate the run time.
    auth_pbkdf2_iterations: int = 240_000
    auth_session_days: int = 14

    # --- HTTP --------------------------------------------------------------
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    log_level: str = "INFO"

    # -- LLM resolution -----------------------------------------------------
    # Everything below answers one question: which provider, key, model and URL
    # should this process use? Resolved once here so the client stays dumb.
    # Priority: PRIMARY_LLM → FALLBACK_LLM (configured at the top of this file).

    def _key_for_provider(self, provider: str) -> str:
        """Return the API key value for a given provider name."""
        keys = {"groq": self.groq_api_key, "gemini": self.gemini_api_key}
        return keys.get(provider, "").strip()

    @property
    def resolved_provider(self) -> str:
        """PRIMARY_LLM if its key is set, else FALLBACK_LLM, else empty."""
        if self._key_for_provider(PRIMARY_LLM["provider"]):
            return PRIMARY_LLM["provider"]
        if self._key_for_provider(FALLBACK_LLM["provider"]):
            return FALLBACK_LLM["provider"]
        # A bare LLM_API_KEY defaults to the primary provider.
        return PRIMARY_LLM["provider"] if self.llm_api_key.strip() else ""

    @property
    def resolved_api_key(self) -> str:
        provider = self.resolved_provider
        # Try the generic key first, then the provider-specific key.
        generic = self.llm_api_key.strip()
        if generic:
            return generic
        return self._key_for_provider(provider)

    @property
    def resolved_model(self) -> str:
        if self.llm_model.strip():
            return self.llm_model.strip()
        return PROVIDERS.get(self.resolved_provider, {}).get("default_model", "")

    @property
    def resolved_base_url(self) -> str:
        if self.llm_base_url.strip():
            return self.llm_base_url.strip().rstrip("/")
        return PROVIDERS.get(self.resolved_provider, {}).get("base_url", "").rstrip("/")

    @property
    def provider_label(self) -> str:
        return PROVIDERS.get(self.resolved_provider, {}).get(
            "label", self.resolved_provider or "none"
        )

    @property
    def llm_enabled(self) -> bool:
        """True when a provider, key and endpoint are all resolvable."""
        return bool(self.resolved_provider and self.resolved_api_key and self.resolved_base_url)

    @property
    def llm_config_error(self) -> str | None:
        """Human-readable reason the LLM is off, or None when it is usable."""
        if not self.resolved_api_key:
            return (
                "No API key set. Add GROQ_API_KEY or GEMINI_API_KEY to .env "
                "(the app runs fully without one)."
            )
        provider = self.resolved_provider
        if provider not in PROVIDERS and not self.llm_base_url.strip():
            supported = ", ".join(sorted(PROVIDERS))
            return f"Unknown provider {provider!r}. Supported: {supported}."
        if not self.resolved_model:
            return "No model resolved. Set LLM_MODEL explicitly."
        return None

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")


@lru_cache
def get_settings() -> Settings:
    return Settings()


def configure_logging() -> None:
    settings = get_settings()
    logging.basicConfig(
        level=getattr(logging, settings.log_level.upper(), logging.INFO),
        format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
    )
    # The Anthropic SDK is chatty at DEBUG; keep it at WARNING unless asked.
    if settings.log_level.upper() != "DEBUG":
        logging.getLogger("httpx").setLevel(logging.WARNING)
        logging.getLogger("google").setLevel(logging.WARNING)
