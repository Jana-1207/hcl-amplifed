"""Verify the LLM configuration end to end.

    python -m app.ai.check

Model ids change between provider releases, and a wrong one fails silently -
the app just keeps using its deterministic path. This script makes the failure
loud: it resolves the configuration, lists the models the key can actually
reach, and runs both a text call and a real structured-extraction call.
"""

from __future__ import annotations

import sys
import time

from ..config import PROVIDERS, get_settings
from .llm import get_llm, reset_llm

OK = "[ ok ]"
BAD = "[fail]"
WARN = "[warn]"


def main() -> int:
    settings = get_settings()
    reset_llm()
    llm = get_llm()

    print("\nLearnPath - LLM configuration check")
    print("=" * 62)
    print(f"  provider   : {settings.provider_label} ({settings.resolved_provider or 'none'})")
    print(f"  model      : {settings.resolved_model or '(unresolved)'}")
    print(f"  endpoint   : {settings.resolved_base_url or '(unresolved)'}")
    print(f"  api key    : {'set' if settings.resolved_api_key else 'not set'}")
    print(f"  timeout    : {settings.llm_timeout_seconds}s, {settings.llm_max_retries} retries")
    print("=" * 62)

    if not llm.available:
        print(f"\n{WARN} LLM is disabled: {settings.llm_config_error}")
        print("\nThe application still runs - every feature has a deterministic")
        print("fallback. To enable the AI layer, set one of these in .env:\n")
        for name, meta in PROVIDERS.items():
            key = "GROQ_API_KEY" if name == "groq" else "GEMINI_API_KEY"
            print(f"  {meta['label']:<14} {key:<16} keys: {meta['console']}")
        return 0

    # 1. Which models can this key actually reach?
    available: list[str] = []
    try:
        available = llm.list_models()
        print(f"\n{OK} Reached {settings.provider_label}: {len(available)} models visible")
        if available:
            preview = ", ".join(available[:8])
            print(f"       {preview}{' ...' if len(available) > 8 else ''}")
    except Exception as exc:
        print(f"\n{WARN} Could not list models ({type(exc).__name__}: {exc})")
        print("       Continuing - some gateways do not expose /models.")

    if available and llm.model not in available:
        print(f"\n{WARN} Configured model {llm.model!r} is not in the visible list.")
        close = [m for m in available if m.startswith(llm.model.split("-")[0])]
        if close:
            print(f"       Did you mean one of: {', '.join(close[:6])}")
        print("       Set LLM_MODEL in .env to one of the ids above.")

    # 2. A real text round-trip.
    started = time.time()
    text, info = llm.complete_text(
        system="Reply with exactly: ok",
        messages=[{"role": "user", "content": "ping"}],
        cache_scope="check_text",
        max_tokens=16,
        use_cache=False,
    )
    if text is None:
        print(f"\n{BAD} Text call failed: {info.error}")
        print("       Check the key, the model id, and your network/proxy.")
        return 1
    print(f"\n{OK} Text call succeeded in {int((time.time() - started) * 1000)}ms -> {text[:60]!r}")

    # 3. A real structured-extraction round-trip through the production schema.
    from ..database import SessionLocal
    from ..engine.skill_graph import get_skill_graph
    from .extraction import extract_profile

    sentence = (
        "I want to become an AI engineer. I know Python well and basic machine "
        "learning but I haven't worked with deep learning, LLMs or deployment. "
        "I can spend 8 hours per week."
    )
    db = SessionLocal()
    try:
        graph = get_skill_graph(db)
        started = time.time()
        profile, info = extract_profile(db, graph, sentence)
    finally:
        db.close()

    if not info.used_llm:
        print(f"\n{BAD} Structured extraction fell back to the rule-based path: {info.error}")
        print("       The app still works, but the AI layer is not contributing.")
        return 1

    elapsed = int((time.time() - started) * 1000)
    print(f"{OK} Structured extraction succeeded in {elapsed}ms")
    print(f"       strategy    : {llm._strategy}")
    print(f"       goal        : {profile.target_role or '(none)'}")
    print(f"       level       : {profile.experience_level}")
    print(f"       hours/week  : {profile.weekly_hours}")
    print(f"       skills found: {len(profile.skills)}")
    for skill in profile.skills[:6]:
        state = "knows" if skill.stated else "gap  "
        print(f"         {state} {skill.name} ({skill.proficiency}%)")

    print(f"\n{OK} All checks passed - the AI layer is live.\n")
    return 0


if __name__ == "__main__":  # pragma: no cover - manual invocation
    import logging

    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    sys.exit(main())
